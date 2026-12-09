#!/usr/bin/env python3
"""Phase 4 Parser: Parse EU Publications Office Cellar XHTML (Official Journal & Consolidated Treaties)
into Lean 4 `Act` JSONL (`data/corpus_eu.jsonl`) under the `celex:` namespace (`celex:32016R0679`, etc.).
"""

from __future__ import annotations

import json
import re
import time
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from generate import act_to_lean_json
from lex_dania import (
    Act,
    Kapitel,
    Paragraf,
    Reference,
    Stk,
    Underpunkt,
    clean_ws,
    detect_eu_celex_in_context,
    get_eu_celex_set,
    normalize_kapitel_id,
    set_eu_celex_index,
)

ROOT = Path(__file__).resolve().parent.parent
EU_XML_DIR = ROOT / "data" / "xml_eu"
EU_INDEX_PATH = ROOT / "data" / "eu_index.json"
EU_JSONL_PATH = ROOT / "data" / "corpus_eu.jsonl"

_ART_HEAD_RE = re.compile(r"^(?:Artikel|Article)\s+(\d+(?:\s*[a-z](?![a-zæøå]))?)\b", re.IGNORECASE)
_KAP_HEAD_RE = re.compile(r"^(?:KAPITEL|CHAPTER)\s+([IVXLCDM]+|\d+[a-z]?)\b", re.IGNORECASE)
_STK_NUM_RE = re.compile(r"^(\d+)\.\s+(.*)$")
_LITRA_RE = re.compile(r"^([a-z])\)$", re.IGNORECASE)
_NUM_PT_RE = re.compile(r"^(\d+|[ivx]+)\)$", re.IGNORECASE)
_INLINE_LITRA_RE = re.compile(r"^([a-z])\)\s+(.*)$", re.IGNORECASE)
_INLINE_NUM_RE = re.compile(r"^(\d+)\)\s+(.*)$")

# Internal & cross-EU article citation extractor (negative lookahead prevents eating Danish preposition `i`!)
_EU_INTERNAL_ART_RE = re.compile(
    r"\b(?:artikel|art\.)\s*(\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)"
    r"(?:\s*,\s*stk\.\s*(\d+))?"
    r"(?:\s*,\s*(?:litra\s*([a-z])(?![a-zæøå])|nr\.\s*(\d+)))?",
    re.IGNORECASE,
)


def _celex_meta(celex: str) -> Tuple[str, int, str]:
    """Return `(doc_type, year, number)` from CELEX string."""
    if celex.startswith("1"):
        m = re.match(r"^1(\d{4})([A-Z]+)", celex)
        yr = int(m.group(1)) if m else 2016
        return ("EU-traktat", yr, celex)
    m = re.match(r"^3(\d{4})([RLD])(\d+)", celex)
    if m:
        yr = int(m.group(1))
        kind = {"R": "EU-forordning", "L": "EU-direktiv", "D": "EU-afgørelse"}.get(m.group(2), "EU-retsakt")
        num = str(int(m.group(3)))
        return (kind, yr, num)
    return ("EU-retsakt", 0, celex)


class _CellarHtmlParser(HTMLParser):
    """Streaming parser for EU Cellar Official Journal & Consolidated Treaty XHTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: List[str] = []
        self.events: List[Tuple[str, str, str]] = []  # (kind, cls, text)
        self._in_p = False
        self._p_cls = ""
        self._buf: List[str] = []
        self._in_title_tag = False
        self._title_buf: List[str] = []
        self._skip_depth = 0
        self._stop = False
        self._tr_stack: List[List[str]] = []
        self._td_stack: List[List[str]] = []
        # Consolidated EU XHTML (`0YYYY...`) state: `<span class="no-parag">1.</span>`, `<div class="grid-list-column-1/2">`
        self._in_span_noparag = False
        self._noparag_buf: List[str] = []
        self._pending_stk_prefix: str = ""
        self._in_inline_div = False
        self._inline_div_buf: List[str] = []
        self._in_grid_col1 = False
        self._grid_col1_buf: List[str] = []
        self._pending_grid_label: str = ""
        self._in_grid_col2 = False
        self._grid_col2_buf: List[str] = []
        self._grid_col2_depth = 0

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if self._stop:
            return
        t = tag.lower()
        amap = {k.lower(): (v or "") for k, v in attrs}
        cls = amap.get("class", "").strip().lower()
        elem_id = amap.get("id", "").strip().lower()

        if t in ("script", "style", "head"):
            if t != "head":
                self._skip_depth += 1
            return
        if t == "title":
            self._in_title_tag = True
            return

        # Stop cleanly at annexes / final protocols / correlation tables
        if elem_id.startswith("anx_") or elem_id.startswith("annex"):
            self._stop = True
            return

        if t == "table" and "table" in cls.split():
            # Skip data/correlation tables (like TFEU correlation table), but NOT layout tables for a)/b) lists!
            self._skip_depth += 1
            return

        if self._skip_depth > 0:
            return

        cls_tokens = set(cls.split())
        if t == "span" and "no-parag" in cls_tokens:
            self._in_span_noparag = True
            self._noparag_buf = []
            return
        if t == "div":
            if "grid-list-column-1" in cls_tokens:
                self._in_grid_col1 = True
                self._grid_col1_buf = []
                return
            if "grid-list-column-2" in cls_tokens:
                self._in_grid_col2 = True
                self._grid_col2_buf = []
                self._grid_col2_depth = 1
                return
            if self._in_grid_col2:
                self._grid_col2_depth += 1
            if "inline-element" in cls_tokens and not self._in_grid_col2:
                self._in_inline_div = True
                self._inline_div_buf = []
                return

        if t == "tr":
            self._tr_stack.append([])
        elif t in ("td", "th") and self._tr_stack:
            self._td_stack.append([])
        elif t == "p":
            self._in_p = True
            self._p_cls = cls
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title_tag = False
            tt = clean_ws("".join(self._title_buf))
            if tt:
                self.title_parts.append(tt)
            self._title_buf = []
            return
        if self._stop:
            return
        if t in ("script", "style"):
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if t == "table":
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return

        if t == "span" and self._in_span_noparag:
            self._in_span_noparag = False
            self._pending_stk_prefix = clean_ws("".join(self._noparag_buf))
            self._noparag_buf = []
            return

        if t == "div":
            if self._in_grid_col1:
                self._in_grid_col1 = False
                self._pending_grid_label = clean_ws("".join(self._grid_col1_buf))
                self._grid_col1_buf = []
                return
            if self._in_grid_col2:
                self._grid_col2_depth -= 1
                if self._grid_col2_depth == 0:
                    self._in_grid_col2 = False
                    body = clean_ws(" ".join(self._grid_col2_buf))
                    lbl = self._pending_grid_label
                    self._pending_grid_label = ""
                    self._grid_col2_buf = []
                    if lbl and body and (_LITRA_RE.match(lbl) or _NUM_PT_RE.match(lbl)):
                        self.events.append(("item", lbl, body))
                    elif body:
                        self.events.append(("p", "norm", body))
                return
            if self._in_inline_div:
                self._in_inline_div = False
                body = clean_ws(" ".join(self._inline_div_buf))
                self._inline_div_buf = []
                if self._pending_stk_prefix and body:
                    body = f"{self._pending_stk_prefix} {body}"
                    self._pending_stk_prefix = ""
                if body:
                    self.events.append(("p", "norm", body))
                return

        if t == "p" and self._in_p:
            txt = clean_ws("".join(self._buf))
            self._in_p = False
            if txt:
                if self._in_grid_col2:
                    self._grid_col2_buf.append(txt)
                elif self._in_inline_div:
                    self._inline_div_buf.append(txt)
                elif self._td_stack:
                    self._td_stack[-1].append(txt)
                else:
                    # Stop at top-level BILAG / ANNEX heading
                    if (
                        self._p_cls in ("oj-doc-ti", "doc-ti", "title-annex-1")
                        or (self._p_cls == "" and len(txt) <= 40)
                    ) and re.match(r"^(?:BILAG|ANNEX|PROTOKOL|SAMMENLIGNINGSTABEL)\b", txt, re.I):
                        if any(ev[0] == "art" for ev in self.events):
                            self._stop = True
                            return
                    if self._p_cls in ("oj-ti-art", "ti-art", "title-article-norm") or (
                        self._p_cls == "" and len(txt) <= 22 and re.match(r"^(?:Artikel|Article)\s+\d+(?:\s*[a-z])?\.?$", txt, re.I)
                    ):
                        self.events.append(("art", self._p_cls, txt))
                    elif self._p_cls in ("oj-ti-section-1", "ti-section-1", "title-division-1") or (
                        self._p_cls == "" and len(txt) <= 28 and re.match(r"^(?:KAPITEL|CHAPTER)\s+(?:[IVXLCDM]+|\d+[a-z]?)\.?$", txt, re.I)
                    ):
                        self.events.append(("sec", self._p_cls, txt))
                    elif self._p_cls in ("oj-doc-ti", "doc-ti", "title-doc-first"):
                        self.events.append(("docti", self._p_cls, txt))
                    elif self._p_cls in ("oj-sti-art", "sti-art", "stitle-article-norm", "oj-ti-section-2", "ti-section-2", "title-division-2"):
                        self.events.append(("sub", self._p_cls, txt))
                    else:
                        if self._pending_stk_prefix:
                            txt = f"{self._pending_stk_prefix} {txt}"
                            self._pending_stk_prefix = ""
                        self.events.append(("p", self._p_cls, txt))
            self._buf = []
        elif t in ("td", "th") and self._td_stack:
            cell_txt = clean_ws(" ".join(self._td_stack.pop()))
            if self._tr_stack:
                self._tr_stack[-1].append(cell_txt)
        elif t == "tr" and self._tr_stack:
            cells = [c for c in self._tr_stack.pop() if c]
            if len(cells) == 2 and (_LITRA_RE.match(cells[0]) or _NUM_PT_RE.match(cells[0])):
                self.events.append(("item", cells[0], cells[1]))
            elif cells:
                joined = clean_ws(" ".join(cells))
                if joined:
                    self.events.append(("p", "td", joined))

    def handle_data(self, data: str) -> None:
        if self._in_title_tag:
            self._title_buf.append(data)
            return
        if self._stop or self._skip_depth > 0:
            return
        if self._in_span_noparag:
            self._noparag_buf.append(data)
        elif self._in_grid_col1:
            self._grid_col1_buf.append(data)
        elif self._in_p:
            self._buf.append(data)
        elif self._in_grid_col2:
            self._grid_col2_buf.append(data)
        elif self._in_inline_div:
            self._inline_div_buf.append(data)
        elif self._td_stack:
            self._td_stack[-1].append(data)


def _extract_eu_internal_refs(text: str, doc_id: str, cur_art: str) -> List[Reference]:
    """Extract internal AND cross-instrument EU article references cleanly."""
    refs: List[Reference] = []
    eu_celex_set = get_eu_celex_set()
    for m in _EU_INTERNAL_ART_RE.finditer(text):
        before = text[max(0, m.start() - 100) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 120)]
        after_low = after.lower()

        celex = detect_eu_celex_in_context(before, after)
        if celex == "__SELF__":
            scope = "internal"
            target_doc = doc_id
        elif celex:
            target_doc = f"celex:{celex}"
            if target_doc == doc_id:
                scope = "internal"
            elif celex in eu_celex_set:
                scope = "crossAct"
            else:
                scope = "externalExplicit"
        elif re.match(r"^\s*(?:,\s*)?i\s+(?:forordning|direktiv|teuf|teu|traktat|afgørelse|beslutning|chartret|bilag)", after_low):
            scope = "externalExplicit"
            target_doc = "celex:external"
        else:
            scope = "internal"
            target_doc = doc_id

        art_id = re.sub(r"\s+", "", m.group(1)).lower()
        stk_num = int(m.group(2)) if m.group(2) else None
        litra = m.group(3).lower() if m.group(3) else None
        nr = m.group(4) if m.group(4) else None
        if litra and stk_num is not None:
            tkind, num_val = "litra", litra
        elif nr and stk_num is not None:
            tkind, num_val = "nummer", nr
        elif stk_num is not None:
            tkind, num_val = "stk", None
        else:
            tkind, num_val = "paragraf", None
        refs.append(
            Reference(
                raw=m.group(0),
                scope=scope,
                target_doc_id=target_doc,
                target_kind=tkind,
                paragraf=art_id,
                stk=stk_num,
                nummer=num_val,
            )
        )
    return refs


def parse_eu_xhtml(entry: Dict) -> Act:
    celex = entry["celex"]
    doc_id = f"celex:{celex}"
    xhtml_path = EU_XML_DIR / entry["filename"]
    raw = xhtml_path.read_text(encoding="utf-8", errors="replace")

    p = _CellarHtmlParser()
    p.feed(raw)
    p.close()

    doc_type, year, number = _celex_meta(celex)
    doctis = [txt for kind, _, txt in p.events if kind == "docti"]
    title = clean_ws(" — ".join(doctis[:2])) if doctis else (entry.get("popularTitle") or celex)
    popular = entry.get("popularTitle") or title[:120]

    kapitler: List[Kapitel] = []
    paragraffer: List[Paragraf] = []
    seen_art_ids: set[str] = set()
    dup_ids: List[str] = []

    current_kap: Optional[Kapitel] = None
    current_par: Optional[Paragraf] = None

    def finalize_par() -> None:
        nonlocal current_par
        if current_par is None:
            return
        for s in current_par.stykker:
            if s.underpunkter:
                s.text = clean_ws(s.text + " " + " ".join(f"{u.label}) {u.text}" for u in s.underpunkter))
            if s.text:
                s.refs = _extract_eu_internal_refs(s.text, doc_id, current_par.id)
        paragraffer.append(current_par)
        if current_kap is not None:
            current_kap.paragraf_ids.append(current_par.id)
        current_par = None

    for kind, arg, txt in p.events:
        if kind == "sec":
            m_k = _KAP_HEAD_RE.match(txt)
            if m_k:
                finalize_par()
                kid = normalize_kapitel_id(f"Kapitel {m_k.group(1)}")
                current_kap = Kapitel(id=kid, display=txt, title="", afsnit="", paragraf_ids=[])
                kapitler.append(current_kap)
            continue

        if kind == "sub":
            if current_par is None and current_kap is not None and not current_kap.title:
                current_kap.title = txt
            continue

        if kind == "art":
            m_a = _ART_HEAD_RE.match(txt)
            if not m_a:
                continue
            art_id = re.sub(r"\s+", "", m_a.group(1)).lower()
            # In consolidated TFEU/TEU, skip duplicate articles from Protocols after the main Treaty!
            if art_id in seen_art_ids:
                if celex.startswith("1"):
                    # Stop at first protocol re-starting Artikel 1
                    break
                if art_id not in dup_ids:
                    dup_ids.append(art_id)
            else:
                seen_art_ids.add(art_id)
            finalize_par()
            kap_id = current_kap.id if current_kap is not None else ""
            current_par = Paragraf(
                id=art_id,
                display=txt,
                kapitel_id=kap_id,
                repealed=False,
                stykker=[],
            )
            continue

        if current_par is None:
            continue

        if kind == "item":
            lbl = arg.rstrip(").").strip().lower()
            ukind = "litra" if lbl.isalpha() and len(lbl) == 1 else "nummer"
            if not current_par.stykker:
                current_par.stykker.append(Stk(num=1, text="", repealed=False, underpunkter=[], refs=[]))
            current_par.stykker[-1].underpunkter.append(
                Underpunkt(kind=ukind, label=lbl, text=txt, repealed=False)
            )
            continue

        if kind == "p":
            m_stk = _STK_NUM_RE.match(txt)
            if m_stk:
                snum = int(m_stk.group(1))
                body = clean_ws(m_stk.group(2))
                # Guard against Danish ordinal dates like `1. januar 2024` (Opus R3 #28)
                is_date = bool(re.match(r"^(?:januar|februar|marts|april|maj|juni|juli|august|september|oktober|november|december)\b", body, re.I))
                if 1 <= snum <= 60 and not is_date:
                    current_par.stykker.append(Stk(num=snum, text=body, repealed=False, underpunkter=[], refs=[]))
                    continue
            m_il = _INLINE_LITRA_RE.match(txt)
            m_in = _INLINE_NUM_RE.match(txt) if not m_il else None
            if (m_il or m_in) and current_par.stykker:
                if m_il:
                    current_par.stykker[-1].underpunkter.append(
                        Underpunkt(kind="litra", label=m_il.group(1).lower(), text=m_il.group(2), repealed=False)
                    )
                else:
                    current_par.stykker[-1].underpunkter.append(
                        Underpunkt(kind="nummer", label=m_in.group(1), text=m_in.group(2), repealed=False)
                    )
                continue
            next_num = (current_par.stykker[-1].num + 1) if current_par.stykker else 1
            current_par.stykker.append(Stk(num=next_num, text=txt, repealed=False, underpunkter=[], refs=[]))

    finalize_par()

    if paragraffer and not kapitler:
        kapitler.append(Kapitel(id="", display="", title="", afsnit="", paragraf_ids=[x.id for x in paragraffer]))

    return Act(
        doc_id=doc_id,
        slug=f"celex_{celex.replace('/', '_')}",
        module_name=f"Celex_{celex.replace('/', '_')}",
        title=title[:240],
        popular_title=popular[:140],
        doc_type=doc_type,
        accession_number=entry.get("fetchedCelex") or celex,
        eli=f"https://publications.europa.eu/resource/celex/{entry.get('fetchedCelex') or celex}",
        year=year,
        number=number,
        dies_signi="",
        ministry="European Union",
        status=entry.get("status", "Valid"),
        has_body=len(paragraffer) > 0,
        ikraft_count=0,
        hjemmelslov_doc_id=None,
        duplicate_paragraf_ids=dup_ids,
        amendments=[],
        kapitler=kapitler,
        paragraffer=paragraffer,
    )


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Parse EU Cellar XHTML into Lean 4 Act JSONL.")
    ap.add_argument("--index", type=Path, default=EU_INDEX_PATH, help="EU index JSON path")
    ap.add_argument("--out", type=Path, default=EU_JSONL_PATH, help="Output JSONL path")
    args = ap.parse_args()

    idx_path = args.index if args.index.is_absolute() else (ROOT / args.index)
    out_path = args.out if args.out.is_absolute() else (ROOT / args.out)
    if not idx_path.exists():
        print(f"Missing {idx_path} — run tools/fetch_eu_law.py first.")
        return 1
    set_eu_celex_index(idx_path)
    entries = json.loads(idx_path.read_text(encoding="utf-8"))
    t0 = time.time()
    acts: List[Act] = []
    for i, e in enumerate(entries, 1):
        acts.append(parse_eu_xhtml(e))
        if i % 500 == 0:
            print(f"  [eu] parsed {i:,}/{len(entries):,} ({time.time() - t0:.1f}s)...", flush=True)

    with out_path.open("w", encoding="utf-8") as fh:
        for a in acts:
            fh.write(json.dumps(act_to_lean_json(a), ensure_ascii=False, separators=(",", ":")) + "\n")

    with_body = sum(1 for a in acts if a.has_body)
    tot_arts = sum(len(a.paragraffer) for a in acts)
    tot_stks = sum(len(p.stykker) for a in acts for p in a.paragraffer)
    tot_refs = sum(len(s.refs) for a in acts for p in a.paragraffer for s in p.stykker)
    print(
        f"[eu] parsed {len(acts)} EU instruments ({with_body} with structured articles: "
        f"{tot_arts:,} articles, {tot_stks:,} stk., {tot_refs:,} internal refs) in {time.time() - t0:.2f}s"
    )
    rel_out = out_path.relative_to(ROOT) if out_path.is_relative_to(ROOT) else out_path
    print(f"[eu] wrote {rel_out} ({out_path.stat().st_size / 1e6:.2f} MB)")
    for a in acts[:8]:
        print(f"  {a.doc_id:18s} arts={len(a.paragraffer):3d} stks={sum(len(p.stykker) for p in a.paragraffer):4d}  {a.popular_title[:60]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
