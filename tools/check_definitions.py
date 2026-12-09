#!/usr/bin/env python3
"""Phase 5 (F2 — Danish Defined-Term Extractor & Act-Family Consistency Checker).

Analogous to `lean-canadian-law`'s Unit F2 (`tools/family-defs.py`), adapted natively to
Danish legislative drafting (where LexDania XML has no `<DefinitionRef>` tags):
  1. Extracts formal statutory definitions from all 10,146 Danish primary statutes & BEKs:
     - Enumeration clauses: `I denne lov/bekendtgørelse forstås ved: 1) <Term>: <Def>`
     - Inline definitions: `Ved <term> forstås i denne lov/bekendtgørelse ...`
  2. Builds Act Families via `hjemmelslovDocId` (enabling statute + all delegated BEKs).
  3. Reports:
     - Total formal definitions extracted across Denmark's statute book & BEKs
     - Same-instrument duplicate definitions
     - BEK-vs-Hjemmelslov definition shadowing (a BEK redefining a term already defined in its enabling statute!)
     - Most widely redefined legal terms across Danish statutes (e.g. *virksomhed*, *forbruger*, *koncern*)
  4. Exports `results/f2-definitions.csv`, `results/f2-bek-shadowing.csv`, `results/f2-summary.json`,
     and `results/f2-definitions-report.md`.
"""

from __future__ import annotations

import collections
import concurrent.futures
import csv
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lex_dania import (
    EXCLUDED_PARAGRAF_CONTAINERS,
    clean_ws,
    extract_text_without_footnotes,
    normalize_paragraf_id,
    slug_to_doc_id,
)

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"

# Pattern 1: Intro header of a formal definition list (`I denne lov forstås ved:`, `I denne bekendtgørelse forstås ved:`)
_DEF_LIST_INTRO_RE = re.compile(
    r"\b(?:i\s+denne\s+(?:lov|bekendtgørelse|anordning)|i\s+kapitel\s+\d+|ved\s+anvendelsen\s+af\s+denne\s+(?:lov|bekendtgørelse))\s+forstås\s+ved\s*:",
    re.IGNORECASE,
)

# Pattern 2: Inline `Ved <term> forstås ...` (in a single Stk)
_INLINE_VED_RE = re.compile(
    r"\bVed\s+[»\"']?([A-Za-zÆØÅæøå][A-Za-zÆØÅæøå0-9\-\s/]{1,55}?)[«\"']?\s+"
    r"(?:i\s+denne\s+(?:lov|bekendtgørelse|paragraf|bestemmelse)\s+)?forstås\s+(?:i\s+denne\s+(?:lov|bekendtgørelse)\s+)?([^.]{8,220}\.?)",
    re.IGNORECASE,
)

# Inside an `<Indentatio>` list item of a definition list: `Term: Definition text`
_LIST_ITEM_DEF_RE = re.compile(
    r"^[»\"']?([A-Za-zÆØÅæøå][A-Za-zÆØÅæøå0-9\-\s/()]{1,65}?)[«\"']?\s*:\s*(.{6,260})$"
)

_STOP_TERMS = frozenset({
    "lovens", "denne lov", "stk", "nr", "litra", "bestemmelsen", "paragraf",
    "anvendelsen", "anvendelse", "beregningen", "opgørelsen", "vurderingen",
    "afgørelsen", "fastsættelsen", "udbetaling", "indberetning", "tilbagebetaling",
})


def _norm_term(raw: str) -> str:
    t = clean_ws(raw).strip("»«\"'.,;: ")
    # Balance parentheses (strip unclosed trailing `(mhf`)
    if "(" in t and ")" not in t:
        t = t.split("(", 1)[0].strip()
    t = t.strip("() ")
    t = re.sub(r"\s+", " ", t).lower()
    return t


def _valid_term(term: str) -> bool:
    if len(term) < 3 or len(term) > 65:
        return False
    if term in _STOP_TERMS:
        return False
    if any(ch in term for ch in ("§", ";", "\n")):
        return False
    if len(term.split()) > 7:
        return False
    if term.startswith(("at ", "om ", "en ", "et ", "den ", "det ", "de ", "der ", "som ", "hvis ", "når ", "efter ", "for ", "fra ", "til ")):
        return False
    return True


def _extract_defs_from_xml(task: Tuple[str, str, str, str]) -> List[Dict[str, str]]:
    """Worker: extract formal definitions from one LexDania XML file."""
    xml_path_str, doc_id, title, kind = task
    xml_path = Path(xml_path_str)
    if not xml_path.exists():
        return []
    try:
        root = ET.parse(xml_path).getroot()
    except Exception:
        return []
    indhold = root.find("DokumentIndhold")
    if indhold is None:
        return []

    out: List[Dict[str, str]] = []
    seen_local: set[Tuple[str, str]] = set()

    def iter_pars(node: ET.Element) -> List[ET.Element]:
        res: List[ET.Element] = []
        if node.tag in EXCLUDED_PARAGRAF_CONTAINERS:
            return res
        if node.tag == "Paragraf":
            return [node]
        for ch in node:
            res.extend(iter_pars(ch))
        return res

    containers = indhold.findall("Bog") or [indhold]
    for bog in containers:
        for par in iter_pars(bog):
            raw_pid = par.attrib.get("localId") or par.findtext("Explicatus") or ""
            pid = normalize_paragraf_id(raw_pid)
            for s_idx, stk in enumerate(par.findall("Stk"), start=1):
                expl = stk.findtext("Explicatus") or ""
                m_s = re.search(r"(\d+)", expl)
                snum = str(int(m_s.group(1))) if m_s else str(s_idx)

                # Get intro text (excluding Indentatio children)
                intro_parts: List[str] = []
                for ch in stk:
                    if ch.tag in ("Explicatus", "Indentatio", "Footnote", "Nota"):
                        continue
                    if ch.tag == "Exitus":
                        # Check Linea directly inside Exitus (before Indentatio)
                        for sub in ch:
                            if sub.tag == "Linea":
                                intro_parts.append(extract_text_without_footnotes(sub))
                    else:
                        intro_parts.append(extract_text_without_footnotes(ch))
                intro_txt = clean_ws(" ".join(intro_parts))

                # 1. Definition list (`I denne lov forstås ved:` + `<Indentatio>`)
                if _DEF_LIST_INTRO_RE.search(intro_txt):
                    for ind in stk.iter("Indentatio"):
                        utxt = extract_text_without_footnotes(ind)
                        m_item = _LIST_ITEM_DEF_RE.match(utxt)
                        if m_item:
                            term = _norm_term(m_item.group(1))
                            defn = clean_ws(m_item.group(2))[:220]
                            if _valid_term(term) and (pid, term) not in seen_local:
                                seen_local.add((pid, term))
                                out.append({
                                    "doc_id": doc_id,
                                    "title": title[:80],
                                    "kind": kind,
                                    "paragraf": pid,
                                    "stk": snum,
                                    "pattern": "list_def",
                                    "term": term,
                                    "definition": defn,
                                })

                # 2. Inline `Ved <term> forstås ...`
                full_stk = extract_text_without_footnotes(stk)
                if "forstås" in full_stk.lower():
                    for m_in in _INLINE_VED_RE.finditer(full_stk):
                        term = _norm_term(m_in.group(1))
                        defn = clean_ws(m_in.group(2))[:220]
                        if _valid_term(term) and (pid, term) not in seen_local:
                            seen_local.add((pid, term))
                            out.append({
                                "doc_id": doc_id,
                                "title": title[:80],
                                "kind": kind,
                                "paragraf": pid,
                                "stk": snum,
                                "pattern": "inline_ved",
                                "term": term,
                                "definition": defn,
                            })
    return out


def main() -> int:
    t0 = time.time()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    stat_idx = json.loads((ROOT / "data" / "statutes_index.json").read_text(encoding="utf-8"))
    bek_idx_p = ROOT / "data" / "bekendtgorelser_index.json"
    bek_idx = json.loads(bek_idx_p.read_text(encoding="utf-8")) if bek_idx_p.exists() else []

    # Load hjemmelslov map from corpus_bekendtgorelser.jsonl
    bek_to_hjemmel: Dict[str, str] = {}
    statute_titles: Dict[str, str] = {}
    for e in stat_idx:
        did = slug_to_doc_id(e["slug"])
        statute_titles[did] = e.get("popularTitle") or e.get("title") or did
    bek_jsonl = ROOT / "data" / "corpus_bekendtgorelser.jsonl"
    if bek_jsonl.exists():
        with bek_jsonl.open("r", encoding="utf-8") as fh:
            for line in fh:
                d = json.loads(line)
                if d.get("hjemmelslovDocId"):
                    bek_to_hjemmel[d["docId"]] = d["hjemmelslovDocId"]

    tasks: List[Tuple[str, str, str, str]] = []
    for e in stat_idx:
        did = slug_to_doc_id(e["slug"])
        tasks.append((str(ROOT / "data" / "xml_statutes" / f"{e['slug']}.xml"), did, e.get("popularTitle") or e.get("title") or did, "statute"))
    for e in bek_idx:
        did = slug_to_doc_id(e["slug"])
        tasks.append((str(ROOT / "data" / "xml_bekendtgorelser" / f"{e['slug']}.xml"), did, e.get("popularTitle") or e.get("title") or did, "bek"))

    workers = min(8, os.cpu_count() or 4)
    print(f"[f2] scanning {len(tasks):,} Danish XML instruments for statutory definitions ({workers} workers) ...", flush=True)

    all_defs: List[Dict[str, str]] = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(_extract_defs_from_xml, tasks, chunksize=64):
            if res:
                all_defs.extend(res)

    # Index definitions by docId -> term -> list[row]
    by_doc_term: Dict[str, Dict[str, List[Dict[str, str]]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    statute_term_docs: Dict[str, set[str]] = collections.defaultdict(set)
    for row in all_defs:
        by_doc_term[row["doc_id"]][row["term"]].append(row)
        if row["kind"] == "statute":
            statute_term_docs[row["term"]].add(row["doc_id"])

    # 1. Same-instrument duplicate definitions
    same_doc_dups: List[Dict[str, str]] = []
    for did, tmap in by_doc_term.items():
        for term, rlist in tmap.items():
            if len(rlist) > 1:
                same_doc_dups.append({
                    "doc_id": did,
                    "title": rlist[0]["title"],
                    "kind": rlist[0]["kind"],
                    "term": term,
                    "paragraffer": ", ".join(f"§ {x['paragraf']} stk.{x['stk']}" for x in rlist[:5]),
                    "count": str(len(rlist)),
                })

    # 2. BEK shadowing / redefining a term already formally defined in its enabling Hjemmelslov!
    bek_shadowing: List[Dict[str, str]] = []
    for bek_id, hj_id in bek_to_hjemmel.items():
        bek_terms = by_doc_term.get(bek_id)
        hj_terms = by_doc_term.get(hj_id)
        if not bek_terms or not hj_terms:
            continue
        for term, b_rows in bek_terms.items():
            if term in hj_terms:
                h_row = hj_terms[term][0]
                b_row = b_rows[0]
                exact_same = (b_row["definition"].lower() == h_row["definition"].lower())
                bek_shadowing.append({
                    "term": term,
                    "bek_doc_id": bek_id,
                    "bek_title": b_row["title"],
                    "bek_loc": f"§ {b_row['paragraf']} stk.{b_row['stk']}",
                    "hjemmelslov_doc_id": hj_id,
                    "hjemmelslov_title": statute_titles.get(hj_id, hj_id)[:80],
                    "hjemmelslov_loc": f"§ {h_row['paragraf']} stk.{h_row['stk']}",
                    "verbatim_match": "yes" if exact_same else "divergent",
                    "bek_definition": b_row["definition"][:160],
                    "hjemmelslov_definition": h_row["definition"][:160],
                })

    # Write CSV outputs
    def write_csv(path: Path, rows: List[Dict[str, str]], fields: List[str]) -> None:
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    write_csv(
        RESULTS_DIR / "f2-definitions.csv",
        all_defs,
        ["doc_id", "title", "kind", "paragraf", "stk", "pattern", "term", "definition"],
    )
    write_csv(
        RESULTS_DIR / "f2-bek-shadowing.csv",
        bek_shadowing,
        [
            "term", "bek_doc_id", "bek_title", "bek_loc",
            "hjemmelslov_doc_id", "hjemmelslov_title", "hjemmelslov_loc",
            "verbatim_match", "bek_definition", "hjemmelslov_definition",
        ],
    )

    n_stat_defs = sum(1 for r in all_defs if r["kind"] == "statute")
    n_bek_defs = sum(1 for r in all_defs if r["kind"] == "bek")
    unique_terms = len({r["term"] for r in all_defs})
    divergent_shadow = sum(1 for r in bek_shadowing if r["verbatim_match"] == "divergent")
    top_multi_statute = sorted(
        [(t, len(ds)) for t, ds in statute_term_docs.items() if len(ds) >= 3],
        key=lambda x: (-x[1], x[0]),
    )[:25]

    summary = {
        "totalDefinitions": len(all_defs),
        "statuteDefinitions": n_stat_defs,
        "bekDefinitions": n_bek_defs,
        "uniqueDefinedTerms": unique_terms,
        "instrumentsWithDefinitions": len(by_doc_term),
        "sameInstrumentRedefinitions": len(same_doc_dups),
        "bekShadowingHjemmelslovTotal": len(bek_shadowing),
        "bekShadowingDivergent": divergent_shadow,
        "bekShadowingVerbatim": len(bek_shadowing) - divergent_shadow,
        "topMultiStatuteTerms": [{"term": t, "statuteCount": c} for t, c in top_multi_statute],
    }
    (RESULTS_DIR / "f2-summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    md_lines = [
        "# Phase 5 (F2) — Danish Defined-Term & Act-Family Consistency Report",
        "",
        "Executable definition-consistency audit across all post-2007 structured LexDania XML Danish statutes and executive orders (`7,480` XML instruments with `<DokumentIndhold>`; pre-2007 HTML-only instruments are excluded from F2 scanning and stated explicitly here per adversarial audit R3 #23).",
        "",
        "## Totals",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
        f"| Total formal statutory definitions extracted | **{len(all_defs):,}** |",
        f"| — in primary statutes (`LOVH`/`LBKH`) | **{n_stat_defs:,}** |",
        f"| — in executive orders (`BEKH`/`ANDH`) | **{n_bek_defs:,}** |",
        f"| Unique defined terms | **{unique_terms:,}** |",
        f"| Instruments containing formal definitions | **{len(by_doc_term):,}** |",
        f"| Same-instrument duplicate definitions | **{len(same_doc_dups):,}** |",
        f"| BEK definitions shadowing their enabling *hjemmelslov* | **{len(bek_shadowing):,}** ({divergent_shadow:,} divergent text, {len(bek_shadowing) - divergent_shadow:,} verbatim) |",
        "",
        "## Most Frequently Redefined Legal Terms Across Primary Statutes (Top 20)",
        "",
        "| Term | Distinct Primary Statutes Defining It |",
        "| --- | ---: |",
    ]
    for t, c in top_multi_statute[:20]:
        md_lines.append(f"| `{t}` | {c} |")
    md_lines.extend([
        "",
        "## Sample Divergent BEK-vs-*Hjemmelslov* Definition Shadows (First 15)",
        "",
        "| Term | BEK | Enabling *Hjemmelslov* |",
        "| --- | --- | --- |",
    ])
    for r in [x for x in bek_shadowing if x["verbatim_match"] == "divergent"][:15]:
        md_lines.append(
            f"| `{r['term']}` | `{r['bek_doc_id']}` ({r['bek_loc']}) | `{r['hjemmelslov_doc_id']}` {r['hjemmelslov_title'][:40]} ({r['hjemmelslov_loc']}) |"
        )
    md_lines.append("")
    (RESULTS_DIR / "f2-definitions-report.md").write_text("\n".join(md_lines), encoding="utf-8")

    print(
        f"[f2] extracted {len(all_defs):,} formal definitions ({unique_terms:,} unique terms across {len(by_doc_term):,} instruments; "
        f"{len(bek_shadowing):,} BEK-vs-hjemmelslov shadows, {divergent_shadow:,} divergent) in {time.time() - t0:.2f}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
