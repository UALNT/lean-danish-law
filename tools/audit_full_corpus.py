#!/usr/bin/env python3
"""Stage 4: Full-Corpus Cross-Reference Closure & Unified Lean 4 Audit.

Re-parses all Danish Primary Statutes (1,545) and Executive Orders (8,601) against the
FULL 2,874-act EU Cellar index (`data/eu_full_index.json`) without mutating CI's tracked
`data/corpus_statutes.jsonl` or `data/corpus_eu.jsonl`, then runs the compiled Lean 4
executable `.lake/build/bin/danish-law --audit-json` across the entire combined Danish +
Full-EU corpus and writes `reports/audit_full_corpus.md` & `reports/audit_full_corpus.json`.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from generate import act_to_lean_json
from lex_dania import build_alias_table, parse_lexdania_xml, set_eu_celex_index

ROOT = Path(__file__).resolve().parent.parent
LEAN_EXE = ROOT / ".lake" / "build" / "bin" / "danish-law"
EU_FULL_INDEX = ROOT / "data" / "eu_full_index.json"
EU_FULL_JSONL = ROOT / "data" / "corpus_eu_full.jsonl"
STAT_FULL_JSONL = ROOT / "data" / "corpus_statutes_full_eu.jsonl"
BEK_FULL_JSONL = ROOT / "data" / "corpus_beks_full_eu.jsonl"

_W_ALIASES: Dict[str, str] = {}


def _init_worker(aliases: Dict[str, str]) -> None:
    global _W_ALIASES
    _W_ALIASES = aliases
    if EU_FULL_INDEX.exists():
        set_eu_celex_index(EU_FULL_INDEX)


def _parse_one(task: Tuple[str, Dict[str, Any]]) -> Optional[str]:
    xml_path_str, entry = task
    xml_path = Path(xml_path_str)
    if not xml_path.exists():
        return None
    try:
        act = parse_lexdania_xml(
            xml_path=xml_path,
            slug=entry["slug"],
            module_name=entry.get("module", entry["slug"]),
            eli=entry["eli"],
            aliases=_W_ALIASES,
        )
        return json.dumps(act_to_lean_json(act), ensure_ascii=False, separators=(",", ":"))
    except Exception:
        return None


def main() -> int:
    t0 = time.time()
    if not EU_FULL_INDEX.exists() or not EU_FULL_JSONL.exists():
        print("Missing data/eu_full_index.json or data/corpus_eu_full.jsonl — run Stage 2 + parse_eu_law.py first.")
        return 1
    if not LEAN_EXE.exists():
        print(f"Missing {LEAN_EXE} — run `lake build` first.")
        return 1

    stat_idx = json.loads((ROOT / "data" / "statutes_index.json").read_text(encoding="utf-8"))
    bek_idx = json.loads((ROOT / "data" / "bekendtgorelser_index.json").read_text(encoding="utf-8"))
    aliases, _ = build_alias_table(stat_idx)
    workers = min(8, os.cpu_count() or 4)

    print(f"[stage4] re-parsing {len(stat_idx):,} statutes against all 2,874 EU acts ({workers} workers) ...", flush=True)
    stat_tasks = [(str(ROOT / "data" / "xml_statutes" / f"{e['slug']}.xml"), e) for e in stat_idx]
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(aliases,)) as pool:
        lines = [ln for ln in pool.map(_parse_one, stat_tasks, chunksize=32) if ln]
    STAT_FULL_JSONL.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"  wrote {STAT_FULL_JSONL.name} ({len(lines):,} acts, {time.time() - t0:.1f}s)", flush=True)

    print(f"[stage4] re-parsing {len(bek_idx):,} BEKs against all 2,874 EU acts ({workers} workers) ...", flush=True)
    bek_tasks = [(str(ROOT / "data" / "xml_bekendtgorelser" / f"{e['slug']}.xml"), e) for e in bek_idx]
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(aliases,)) as pool:
        bek_lines = [ln for ln in pool.map(_parse_one, bek_tasks, chunksize=64) if ln]
    BEK_FULL_JSONL.write_text("\n".join(bek_lines) + "\n", encoding="utf-8")
    print(f"  wrote {BEK_FULL_JSONL.name} ({len(bek_lines):,} acts, {time.time() - t0:.1f}s)", flush=True)

    print("[stage4] running compiled Lean 4 IO engine across ALL Danish Statutes + BEKs + 2,874 EU Acts ...", flush=True)
    t_lean = time.time()
    proc = subprocess.run(
        [str(LEAN_EXE), "--audit-json", str(STAT_FULL_JSONL), str(BEK_FULL_JSONL), str(EU_FULL_JSONL)],
        capture_output=True,
        text=True,
        check=True,
    )
    lean_dt = time.time() - t_lean
    report = json.loads(proc.stdout)
    s = report["summary"]
    per_act = report["perAct"]

    eu_acts = [a for a in per_act if a["docId"].startswith("celex:")]
    dk_acts = [a for a in per_act if not a["docId"].startswith("celex:")]
    # Count EU cross-links cleanly from JSONL
    eu_cross_from_dk = 0
    for path in (STAT_FULL_JSONL, BEK_FULL_JSONL):
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                obj = json.loads(line)
                for p in obj.get("paragraffer", []):
                    for st in p.get("stykker", []):
                        for r in st.get("refs", []):
                            if (r.get("targetDocId") or "").startswith("celex:"):
                                eu_cross_from_dk += 1

    out_summary = {
        "leanSeconds": round(lean_dt, 2),
        "summary": s,
        "danishInstruments": len(dk_acts),
        "euInstruments": len(eu_acts),
        "dkToEuCrossLinks": eu_cross_from_dk,
    }
    (ROOT / "reports" / "audit_full_corpus.json").write_text(
        json.dumps(out_summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    md = f"""# Full-Corpus Lean 4 Audit (Danish Statutes + BEKs + All 2,874 Cited EU Instruments)

Verified by the compiled Lean 4 executable (`.lake/build/bin/danish-law`) in **{lean_dt:.2f}s**.

| Metric | Value |
| --- | ---: |
| **Total Instruments Verified in Lean 4** | **{s['totalActs']:,}** ({len(dk_acts):,} Danish + {len(eu_acts):,} EU Cellar) |
| Instruments with Full Structured Body | {s['actsWithBody']:,} ({s['metaOnlyActs']:,} meta-only) |
| Chapters (`Kapitler`) | {s['totalKapitler']:,} |
| Paragraphs / EU Articles (`§§` / `Art.`) | {s['totalParagraffer']:,} |
| Subsections (`Stk.`) | {s['totalStykker']:,} |
| Post-LBK Amendments | {s['totalAmendments']:,} |
| **Total Extracted Cross-References** | **{s['totalExtractedRefs']:,}** |
| **Valid References (Lean-verified)** | **{s['validRefs']:,}** (incl. {s['crossActRefs']:,} cross-act) |
| Danish → EU Cross-Act Citations (`celex:`) | **{eu_cross_from_dk:,}** |
| Repealed-Target Citations (`targetRepealed`) | {s['targetRepealedRefs']:,} |
| Missing / Dangling Citations (`missing`) | {s['missingRefs']:,} |
| Unresolved Alias (transparent error bucket) | {s['unresolvedAliasRefs']:,} |
| Unresolved Anaphoric (transparent error bucket) | {s['anaphoricRefs']:,} |
| External Explicit (uncaptured treaties / repealed / numbered acts) | {s['externalExplicitRefs']:,} |
| External Out-of-Corpus | {s['externalOutOfCorpusRefs']:,} |
| Historical / Territorial (Faroese/Greenlandic) | {s['historicalOrTerritorialRefs']:,} |
"""
    (ROOT / "reports" / "audit_full_corpus.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
