#!/usr/bin/env python3
"""Phase 2 generator: parse ALL in-force Danish executive orders (BEKH) & royal decrees (ANDH)
using primary-statute aliases for hjemmelslov resolution, write streaming JSONL
(`data/corpus_bekendtgorelser.jsonl`), and run the compiled Lean 4 IO engine across the
combined Phase 1 + Phase 2 Danish legal corpus (~10,145 instruments).
"""

from __future__ import annotations

import collections
import concurrent.futures
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from generate import act_to_lean_json
from lex_dania import build_alias_table, parse_lexdania_xml

ROOT = Path(__file__).resolve().parent.parent

# Worker globals (populated once per process via initializer)
_ALIASES: Dict[str, str] = {}
_XML_DIR: Path = ROOT / "data" / "xml_bekendtgorelser"


def _init_worker(aliases: Dict[str, str], xml_dir_str: str) -> None:
    global _ALIASES, _XML_DIR
    _ALIASES = aliases
    _XML_DIR = Path(xml_dir_str)


def _parse_one_entry(entry: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Return `(json_line, hjemmelslov_doc_id, error_slug, error_msg)`."""
    slug = entry["slug"]
    xml_path = _XML_DIR / f"{slug}.xml"
    if not xml_path.exists():
        return (None, None, slug, "missing XML file")
    try:
        act = parse_lexdania_xml(
            xml_path=xml_path,
            slug=slug,
            module_name=entry["module"],
            eli=entry["eli"],
            aliases=_ALIASES,
        )
        # Prefix BEK/AND docIds cleanly if they came from /eli/lta/ (keep canonical ELI docId
        # `lta:YYYY:NNN`, avoiding collisions with LOVH/LBKH because Lovtidende A numbers are unique per year!)
        line = json.dumps(act_to_lean_json(act), ensure_ascii=False, separators=(",", ":"))
        return (line, act.hjemmelslov_doc_id, None, None)
    except Exception as exc:
        return (None, None, slug, str(exc))


def render_phase2_markdown(
    lean_report: Dict[str, Any],
    bek_count: int,
    hjemmelslov_counts: collections.Counter,
    statute_titles: Dict[str, str],
) -> str:
    s = lean_report["summary"]
    per_act = lean_report["perAct"]
    resolved_hjemmel = sum(hjemmelslov_counts.values())
    lines: List[str] = [
        "# Danish Law — Phase 1 + Phase 2 Combined Legal Corpus Audit (Lean 4 IO Engine)",
        "",
        "Generated directly by `lake exe danish-law --audit-json data/corpus_statutes.jsonl data/corpus_bekendtgorelser.jsonl`.",
        "",
        "## Combined Corpus Totals (Primary Statutes `LOVH`/`LBKH` + Executive Orders `BEKH`/`ANDH`)",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
        f"| Total in-force Danish legal instruments | **{s['totalActs']:,}** |",
        f"| Full structured LexDania XML instruments | **{s['actsWithBody']:,}** |",
        f"| Pre-2007 metadata-only XML instruments *(Phase 3 HTML target)* | **{s['metaOnlyActs']:,}** |",
        f"| Chapters (*Kapitler*) | **{s['totalKapitler']:,}** |",
        f"| Paragraphs (*§§*) | **{s['totalParagraffer']:,}** |",
        f"| Subsections (*Stk.*) | **{s['totalStykker']:,}** |",
        f"| Pending post-LBK/BEK amending acts (`<Meta><Change>`) | **{s['totalAmendments']:,}** |",
        f"| BEKs/ANDs with resolved enabling statute (*hjemmelslov*) | **{resolved_hjemmel:,} / {bek_count:,}** ({100.0 * resolved_hjemmel / max(1, bek_count):.1f}%) |",
        f"| **Total extracted references** | **{s['totalExtractedRefs']:,}** |",
        f"| **Valid references** | **{s['validRefs']:,}** |",
        f"| — of which cross-instrument citations (incl. BEK → *hjemmelslov*) | **{s['crossActRefs']:,}** |",
        f"| Repealed-target references (`(Ophævet)`) | **{s['targetRepealedRefs']:,}** |",
        f"| Missing / dangling references | **{s['missingRefs']:,}** |",
        f"| Unresolved alias references (explicit error bucket) | **{s['unresolvedAliasRefs']:,}** |",
        f"| Unresolved anaphoric references (explicit error bucket) | **{s['anaphoricRefs']:,}** |",
        f"| Explicit external references (EU, `lov nr.`, repealed acts) | **{s['externalExplicitRefs']:,}** |",
        f"| Out-of-corpus / pre-2007 meta-only target references | **{s['externalOutOfCorpusRefs']:,}** |",
        f"| Historical / territorial override references | **{s['historicalOrTerritorialRefs']:,}** |",
        "",
        "## Top 20 Most-Delegated Danish Enabling Statutes (*Hjemmelslove* by BEK Count)",
        "",
        "| Enabling Statute (*Hjemmelslov*) | DocId | Executive Orders (*BEK/AND*) |",
        "| --- | --- | ---: |",
    ]
    for did, cnt in hjemmelslov_counts.most_common(20):
        title = statute_titles.get(did, did)[:65]
        lines.append(f"| {title} | `{did}` | {cnt:,} |")

    lines.extend([
        "",
        "## Instruments with Most Repealed-Target Citations (Top 15)",
        "",
        "| Instrument | DocId | §§ | Valid | Cross-Act | Repealed Target | Missing | Unres. Alias |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for a in sorted(per_act, key=lambda x: x["targetRepealedRefs"], reverse=True)[:15]:
        lines.append(
            f"| {a['popularTitle'][:55]} | `{a['docId']}` | {a['paragraffer']} | "
            f"{a['validRefs']} | {a['crossActRefs']} | **{a['targetRepealedRefs']}** | "
            f"{a['missingRefs']} | {a['unresolvedAliasRefs']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    statutes_idx_path = ROOT / "data" / "statutes_index.json"
    bek_idx_path = ROOT / "data" / "bekendtgorelser_index.json"
    statutes_jsonl = ROOT / "data" / "corpus_statutes.jsonl"
    bek_jsonl = ROOT / "data" / "corpus_bekendtgorelser.jsonl"
    bek_xml_dir = ROOT / "data" / "xml_bekendtgorelser"

    if not bek_idx_path.exists():
        print("Missing data/bekendtgorelser_index.json — run fetch_statutes.py --doc-types 60 100 first.", file=sys.stderr)
        return 1

    statutes_idx = json.loads(statutes_idx_path.read_text(encoding="utf-8"))
    bek_idx = json.loads(bek_idx_path.read_text(encoding="utf-8"))

    # Keep alias table strictly anchored to primary statutes (LOVH + LBKH) so 8,471 colliding
    # `bekendtgørelse om ...` titles never corrupt primary-statute cross-act links (Opus N4).
    aliases, _ = build_alias_table(statutes_idx)
    statute_titles = {
        e["slug"].replace("_", ":", 2): (e.get("popularTitle") or e.get("title") or e["slug"])
        for e in statutes_idx
    }

    t0 = time.time()
    workers = min(8, os.cpu_count() or 4)
    print(f"[phase2] parsing {len(bek_idx):,} BEKH+ANDH XMLs with {workers} worker processes ...", flush=True)

    lines_out: List[str] = []
    hjemmelslov_counts: collections.Counter = collections.Counter()
    errors: List[Tuple[str, str]] = []

    with concurrent.futures.ProcessPoolExecutor(
        max_workers=workers,
        initializer=_init_worker,
        initargs=(aliases, str(bek_xml_dir)),
    ) as pool:
        for idx, (line, hjemmel, err_slug, err_msg) in enumerate(pool.map(_parse_one_entry, bek_idx, chunksize=32), start=1):
            if err_slug is not None:
                errors.append((err_slug, err_msg or "unknown"))
            elif line is not None:
                lines_out.append(line)
                if hjemmel:
                    hjemmelslov_counts[hjemmel] += 1
            if idx % 1000 == 0 or idx == len(bek_idx):
                print(
                    f"[phase2] parsed {idx:,}/{len(bek_idx):,} "
                    f"(ok={len(lines_out):,} hjemmelslov_resolved={sum(hjemmelslov_counts.values()):,} errors={len(errors)}) "
                    f"in {time.time() - t0:.1f}s",
                    flush=True,
                )

    if errors:
        print(f"[ERROR] {len(errors)} BEK/AND parse failures (first 10): {errors[:10]}", file=sys.stderr)
        return 1

    with bek_jsonl.open("w", encoding="utf-8") as fh:
        for ln in lines_out:
            fh.write(ln + "\n")
    print(f"[phase2] wrote {bek_jsonl.relative_to(ROOT)} ({bek_jsonl.stat().st_size / 1e6:.2f} MB)", flush=True)

    exe_path = ROOT / ".lake" / "build" / "bin" / "danish-law"
    if not exe_path.exists():
        print(f"[ERROR] Lean binary missing at {exe_path} — run `lake build` first.", file=sys.stderr)
        return 1

    t1 = time.time()
    eu_jsonl = ROOT / "data" / "corpus_eu.jsonl"
    audit_files = [str(statutes_jsonl), str(bek_jsonl)]
    if eu_jsonl.exists():
        audit_files.append(str(eu_jsonl))
    print(f"[phase2] running compiled Lean 4 IO engine across {len(audit_files)} JSONL corpora ...", flush=True)
    proc = subprocess.run(
        [str(exe_path), "--audit-json", *audit_files],
        capture_output=True,
        text=True,
        check=True,
    )
    lean_report = json.loads(proc.stdout)
    print(f"[phase2] Lean 4 IO audit finished in {time.time() - t1:.2f}s!", flush=True)
    print(f"[phase2] summary: {lean_report['summary']}", flush=True)

    reports_dir = ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "audit_phase2.md").write_text(
        render_phase2_markdown(lean_report, len(lines_out), hjemmelslov_counts, statute_titles),
        encoding="utf-8",
    )
    (reports_dir / "audit_phase2_summary.json").write_text(
        json.dumps(
            {
                "summary": lean_report["summary"],
                "bekCount": len(lines_out),
                "hjemmelslovResolvedCount": sum(hjemmelslov_counts.values()),
                "topHjemmelslove": [
                    {"docId": did, "title": statute_titles.get(did, did), "bekCount": cnt}
                    for did, cnt in hjemmelslov_counts.most_common(30)
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print("[phase2] wrote reports/audit_phase2.md and reports/audit_phase2_summary.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
