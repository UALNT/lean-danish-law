#!/usr/bin/env python3
"""Parser for Retsinformation.dk pre-2007 `documentHtml` (Phase 3).

Recovers structured `Kapitel`, `Paragraf`, `Stk`, `Underpunkt`, *hjemmelslov*,
and cross-references from the official pre-2007 HTML returned by Retsinformation's
document API (`data/html_pre2007/<slug>.html`).

Handles all pre-2007 Retsinformation HTML dialects:
  1. SGML-derived structured HTML (`DIV CLASS=KAPITEL`, `DIV CLASS=PARAGRAPH`, `P CLASS=PARAB`, `P CLASS=STK`, `P CLASS=PUNKT`) — e.g. *Grundloven* 1953, *Statsskatteloven* 1922.
  2. Transitional 1998-2006 Word/HTML (`DIV CLASS=PARAGRAF`, `P class="Paragraftekst"`, `P class="Tekst"`).
  3. Flat 1865-1990s `<P>` HTML (`<P><B>§ 1.</B> ...`, `<P>§ 1. ...`).
"""

from __future__ import annotations

import html as html_lib
import re
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

from lex_dania import (
    Kapitel,
    Paragraf,
    Stk,
    Underpunkt,
    clean_ws,
    extract_hjemmelslov_from_text,
    extract_references,
    is_repealed_text,
    normalize_kapitel_id,
    normalize_label,
    normalize_paragraf_id,
)

# Stop markers after the main statutory text
_END_MARKERS_RE = re.compile(
    r'(?:<div\s+class=["\']?bjelke["\']?\s*>\s*(?:Officielle\s+noter|Bilag|Oversigt|Andre\s+dokumenter)'
    r'|<div\s+[^>]*class=["\']?(?:GIVET|UNDERSKRIFT|BILAG|NOTER)["\']?'
    r'|<div\s+[^>]*id=["\']?(?:NOTER|BILAG|GIVET|UNDERSKRIFT)["\']?)',
    re.IGNORECASE,
)

_START_MARKER_RE = re.compile(
    r'<div\s+class=["\']?bjelke["\']?\s*>\s*Den\s+fulde\s+tekst\s*</div>',
    re.IGNORECASE,
)

_INDHOLD_RE = re.compile(r'<div\s+[^>]*id=["\']?INDHOLD["\']?[^>]*>', re.IGNORECASE)

# Strip inline footnote superscripts and editorial `(* 1)` markers
_SUP_FOOTNOTE_RE = re.compile(r'<a\b[^>]*href=["\']#?FN[^"\']*["\'][^>]*>.*?</a>', re.IGNORECASE | re.S)
_SUP_RE = re.compile(r'<sup\b[^>]*>.*?</sup>', re.IGNORECASE | re.S)
_INLINE_NOTE_RE = re.compile(r'\(\*\s*\d+\)')

# Headings / paragraph regexes
_KAP_HEAD_RE = re.compile(
    r'^(?:(Kapitel\s+(?:[IVXLCDM]+|\d+\s*[a-z]?))\.?|(?:(\d+)\.?\s*([a-z])?\.?\s*kapitel))(?:\s*[:.\-–]?\s*(.*))?$',
    re.IGNORECASE,
)

_PAR_LEAD_RE = re.compile(
    r'^(§§?\s*\d+(?:\s*[a-z](?![a-zæøå]))?(?:\s*-\s*\d+(?:\s*[a-z](?![a-zæøå]))?)?\.?)(?:\s+(.*))?$',
    re.IGNORECASE,
)

_STK_LEAD_RE = re.compile(r'^Stk\.?\s*(\d+)(?:\s*-\s*(\d+))?\.?\s*(.*)$', re.IGNORECASE)
# Inline subsection split when Retsinformation's pre-2007 HTML merged `Stk. 2. <Sentence>` into one <P>
# (e.g. Grundloven § 75!). Requires period after the Stk number + capital letter so citations like
# `Stk. 2 finder anvendelse` are NEVER split.
_INLINE_STK_SPLIT_RE = re.compile(r'(?<=[.!?])\s+(?=Stk\.\s*\d+\.\s+[A-ZÆØÅ])')
_UNDERPUNKT_NUM_RE = re.compile(r'^(\d+)\)\s*(.*)$')
_UNDERPUNKT_LITRA_RE = re.compile(r'^([a-zæøå])\)\s*(.*)$', re.IGNORECASE)


def slice_main_body(raw_html: str) -> str:
    """Return ONLY the main statutory body HTML, excluding TOC, footnotes, signatures, and annexes."""
    s = raw_html
    m_start = _START_MARKER_RE.search(s)
    if m_start:
        s = s[m_start.end():]
    m_ind = _INDHOLD_RE.search(s)
    if m_ind:
        s = s[m_ind.end():]
    m_end = _END_MARKERS_RE.search(s)
    if m_end:
        s = s[:m_end.start()]
    s = _SUP_FOOTNOTE_RE.sub("", s)
    s = _SUP_RE.sub("", s)
    return s


class _BlockExtractor(HTMLParser):
    """Stream structural events from pre-2007 Retsinformation HTML."""

    BLOCK_TAGS = frozenset({"p", "li", "h1", "h2", "h3", "h4", "h5", "dt", "dd"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.events: List[Tuple[str, str, str, str]] = []
        self._in_block = False
        self._block_tag = ""
        self._block_cls = ""
        self._buf: List[str] = []
        self._skip_depth = 0
        self._div_stack: List[str] = []

    def _flush_block(self) -> None:
        if self._in_block:
            txt = clean_ws(_INLINE_NOTE_RE.sub("", "".join(self._buf)))
            if txt:
                self.events.append(("block", self._block_tag, self._block_cls, txt))
            self._in_block = False
            self._block_tag = ""
            self._block_cls = ""
            self._buf = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        cls = attr_map.get("class", "").strip()
        cls_up = cls.upper()
        elem_id = attr_map.get("id", "").strip()

        if t in ("script", "style", "table"):
            self._flush_block()
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return

        if t == "div":
            self._flush_block()
            self._div_stack.append(cls_up)
            if cls_up == "KAPITEL":
                self.events.append(("kapitel_div", elem_id, cls_up, ""))
            elif cls_up in ("PARAGRAPH", "PARAGRAF"):
                self.events.append(("paragraf_div", elem_id, cls_up, ""))
            return

        if t == "br" and self._in_block:
            self._buf.append(" ")
            return

        if t in self.BLOCK_TAGS:
            self._flush_block()
            self._in_block = True
            self._block_tag = t
            self._block_cls = cls_up
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "table"):
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        if t in self.BLOCK_TAGS:
            self._flush_block()
        elif t == "div":
            self._flush_block()
            if self._div_stack:
                popped = self._div_stack.pop()
                if popped in ("PARAGRAPH", "PARAGRAF"):
                    self.events.append(("paragraf_end", "", popped, ""))

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_block:
            self._buf.append(data)

    def close(self) -> None:
        self._flush_block()
        super().close()


def _parse_par_id_from_attr(attr_id: str) -> Optional[str]:
    """Convert HTML `ID="P42"` or `ID="P15a"` or `ID="P1-3"` -> `"42"`, `"15a"`, `"1-3"`."""
    if not attr_id:
        return None
    m = re.match(r"^P(\d+[a-z]?(?:-\d+[a-z]?)?)$", attr_id.strip(), re.IGNORECASE)
    if m:
        return m.group(1).lower()
    return None


def parse_pre2007_html(
    raw_html: str,
    doc_id: str,
    aliases: Dict[str, str],
    is_bek: bool = False,
) -> Tuple[List[Kapitel], List[Paragraf], Optional[str], List[str], bool]:
    """Parse pre-2007 Retsinformation `documentHtml` into `(kapitler, paragraffer, hjemmelslov, dup_ids, has_body)`."""
    body_html = slice_main_body(raw_html)
    if not body_html or len(body_html.strip()) < 20:
        return ([], [], None, [], False)

    parser = _BlockExtractor()
    parser.feed(body_html)
    parser.close()

    events = parser.events
    if not events:
        return ([], [], None, [], False)

    # First collect indledning text (blocks before first chapter/paragraf) for BEK hjemmelslov
    indledning_parts: List[str] = []
    for ev_kind, arg1, cls, txt in events:
        if ev_kind in ("kapitel_div", "paragraf_div"):
            break
        if ev_kind == "block":
            if _PAR_LEAD_RE.match(txt) or _KAP_HEAD_RE.match(txt):
                break
            if cls not in ("TITLE", "TITEL", "TITEL-KOMMENTAR"):
                indledning_parts.append(txt)
    indledning_text = clean_ws(" ".join(indledning_parts))
    hjemmelslov_doc_id = (
        extract_hjemmelslov_from_text(indledning_text, aliases) if is_bek and indledning_text else None
    )

    kapitler: List[Kapitel] = []
    paragraffer: List[Paragraf] = []
    seen_par_ids: set[str] = set()
    duplicate_par_ids: List[str] = []

    current_kap: Optional[Kapitel] = None
    current_par: Optional[Paragraf] = None
    # Pending structured paragraf div (id from DIV attr, waiting for first block)
    in_par_div = False
    pending_par_div_id: Optional[str] = None
    pending_kap_id: str = ""
    awaiting_kap_title = False

    def finalize_par() -> None:
        nonlocal current_par
        if current_par is None:
            return
        # Join accumulated underpunkt text once in O(N) instead of O(N^2) per list item,
        # then extract references on every stk and compute repealed flag
        for s in current_par.stykker:
            if s.underpunkter:
                s.text = clean_ws(
                    s.text + " " + " ".join(f"{u.label}) {u.text}" for u in s.underpunkter)
                )
            if not s.refs and s.text:
                s.refs = extract_references(
                    s.text,
                    doc_id,
                    current_par.id,
                    aliases,
                    is_bek=is_bek,
                    hjemmelslov_doc_id=hjemmelslov_doc_id,
                )
        if current_par.stykker and all(s.repealed for s in current_par.stykker):
            current_par.repealed = True
        paragraffer.append(current_par)
        if current_kap is not None:
            current_kap.paragraf_ids.append(current_par.id)
        current_par = None

    def start_kap(display: str, title: str = "", attr_id: str = "") -> None:
        nonlocal current_kap, awaiting_kap_title
        finalize_par()
        kid = normalize_kapitel_id(display) if display else ""
        if not kid and attr_id:
            m_k = re.match(r"^K(\d+[a-z]?)$", attr_id, re.IGNORECASE)
            if m_k:
                kid = m_k.group(1).lower()
        current_kap = Kapitel(
            id=kid,
            display=display or (f"Kapitel {kid}" if kid else ""),
            title=title,
            afsnit="",
            paragraf_ids=[],
        )
        kapitler.append(current_kap)
        awaiting_kap_title = (title == "")

    def start_par(pid: str, display: str) -> None:
        nonlocal current_par, awaiting_kap_title
        finalize_par()
        awaiting_kap_title = False
        if pid in seen_par_ids:
            if pid not in duplicate_par_ids:
                duplicate_par_ids.append(pid)
        else:
            seen_par_ids.add(pid)
        kap_id = current_kap.id if current_kap is not None else ""
        current_par = Paragraf(
            id=pid,
            display=display,
            kapitel_id=kap_id,
            repealed=False,
            stykker=[],
        )

    def add_stk_or_underpunkt(tag: str, cls: str, txt: str, force_first: bool = False) -> None:
        if current_par is None:
            return
        # Handle merged inline `... . Stk. 2. <Capital>...` inside a single pre-2007 <P> (e.g. Grundloven § 75)
        chunks = _INLINE_STK_SPLIT_RE.split(txt)
        if len(chunks) > 1:
            for idx_c, chunk in enumerate(chunks):
                chunk = clean_ws(chunk)
                if chunk:
                    add_stk_or_underpunkt(tag, cls, chunk, force_first=(force_first and idx_c == 0))
            return

        # Check explicit `Stk. N.` or `Stk. N-M.`
        m_stk = _STK_LEAD_RE.match(txt)
        if m_stk:
            lo = int(m_stk.group(1))
            hi = int(m_stk.group(2)) if m_stk.group(2) else lo
            body = clean_ws(m_stk.group(3)) or txt
            rep = is_repealed_text(body) or is_repealed_text(txt)
            if lo <= hi and (hi - lo) <= 30:
                for offset, n in enumerate(range(lo, hi + 1)):
                    current_par.stykker.append(
                        Stk(num=n, text=body if offset == 0 else txt, repealed=rep, underpunkter=[], refs=[])
                    )
                return

        # Check underpunkt (`LI`, `PUNKT`, or leading `1)` / `a)`)
        is_list_item = tag == "li" or cls in ("PUNKT", "LIST", "LITRA")
        m_num = _UNDERPUNKT_NUM_RE.match(txt)
        m_lit = _UNDERPUNKT_LITRA_RE.match(txt) if not m_num else None
        if (is_list_item or m_num or m_lit) and current_par.stykker and not force_first:
            target_stk = current_par.stykker[-1]
            if m_num:
                kind, lbl, utxt = "nummer", normalize_label(m_num.group(1)), clean_ws(m_num.group(2)) or txt
            elif m_lit:
                kind, lbl, utxt = "litra", normalize_label(m_lit.group(1)).lower(), clean_ws(m_lit.group(2)) or txt
            else:
                kind, lbl, utxt = "nummer", str(len(target_stk.underpunkter) + 1), txt
            target_stk.underpunkter.append(
                Underpunkt(kind=kind, label=lbl, text=utxt, repealed=is_repealed_text(utxt))
            )
            return

        # Otherwise start a new Stk
        next_num = (current_par.stykker[-1].num + 1) if current_par.stykker else 1
        current_par.stykker.append(
            Stk(num=next_num, text=txt, repealed=is_repealed_text(txt), underpunkter=[], refs=[])
        )

    for ev_kind, arg1, cls, txt in events:
        if ev_kind == "kapitel_div":
            # Wait for KTITLE1 block, or create placeholder if no heading follows
            finalize_par()
            awaiting_kap_title = True
            # We'll create the Kapitel when we see the heading, or store attr_id
            pending_kap_id = arg1
            continue

        if ev_kind == "paragraf_div":
            finalize_par()
            in_par_div = True
            pending_par_div_id = _parse_par_id_from_attr(arg1)
            continue

        if ev_kind == "paragraf_end":
            finalize_par()
            in_par_div = False
            pending_par_div_id = None
            continue

        # ev_kind == "block"
        tag = arg1
        if cls in ("TITLE", "TITEL", "SUB-TITLE", "TITEL-KOMMENTAR", "HYMNE", "INDLEDNING", "INDLEDNING2"):
            continue

        # Chapter heading? (Opus R3 #22: in flat HTML, reject prose like `Kapitel 3 finder anvendelse...`!)
        is_explicit_kap_cls = cls in ("KTITLE1", "KAPITEL", "KAPITELOVERSKRIFT")
        m_k = _KAP_HEAD_RE.match(txt) if (is_explicit_kap_cls or (not in_par_div and len(txt) < 120)) else None
        if is_explicit_kap_cls or (
            m_k is not None
            and not re.search(
                r"\b(?:finder|gælder|omfatter|træder|ophæves|ændres|skal|kan|må|er\s+gældende|vedrører)\b",
                m_k.group(4) or "",
                re.IGNORECASE,
            )
        ):
            if m_k:
                disp = m_k.group(1) or f"Kapitel {m_k.group(2)}{m_k.group(3) or ''}"
                ktitle = clean_ws(m_k.group(4) or "")
                start_kap(disp, ktitle, attr_id=pending_kap_id)
            else:
                start_kap(txt, "", attr_id=pending_kap_id)
            pending_kap_id = ""
            continue

        if cls in ("KTITLE2", "KAPITELTITEL") or (
            awaiting_kap_title and current_kap is not None and not _PAR_LEAD_RE.match(txt) and len(txt) < 200 and not in_par_div
        ):
            if current_kap is not None and not current_kap.title:
                current_kap.title = txt
            awaiting_kap_title = False
            continue

        # Inside a structured PARAGRAPH/PARAGRAF div
        if in_par_div:
            if current_par is None:
                m_p = _PAR_LEAD_RE.match(txt)
                if m_p:
                    disp = clean_ws(m_p.group(1))
                    pid = normalize_paragraf_id(disp) or pending_par_div_id or ""
                    rest = clean_ws(m_p.group(2) or "")
                    start_par(pid, disp)
                    if rest:
                        add_stk_or_underpunkt(tag, cls, rest, force_first=True)
                elif pending_par_div_id:
                    start_par(pending_par_div_id, f"§ {pending_par_div_id}.")
                    add_stk_or_underpunkt(tag, cls, txt, force_first=True)
                continue
            else:
                add_stk_or_underpunkt(tag, cls, txt)
                continue

        # Flat HTML (no DIV CLASS=PARAGRAPH): detect `§ N.` at start of block
        m_p = _PAR_LEAD_RE.match(txt)
        if m_p and tag != "li":
            disp = clean_ws(m_p.group(1))
            pid = normalize_paragraf_id(disp)
            rest = clean_ws(m_p.group(2) or "")
            if pid:
                start_par(pid, disp)
                if rest:
                    add_stk_or_underpunkt(tag, cls, rest, force_first=True)
                continue

        if current_par is not None:
            add_stk_or_underpunkt(tag, cls, txt)

    finalize_par()

    # If we had paragraffer without explicit chapters, add an implicit unnamed Kapitel (matching LexDania XML)
    if paragraffer and not kapitler:
        kapitler.append(
            Kapitel(id="", display="", title="", afsnit="", paragraf_ids=[p.id for p in paragraffer])
        )

    has_body = len(paragraffer) > 0
    return (kapitler, paragraffer, hjemmelslov_doc_id, duplicate_par_ids, has_body)
