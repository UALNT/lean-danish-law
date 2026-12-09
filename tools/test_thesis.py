#!/usr/bin/env python3
"""Tax Policy Thesis Tester CLI ("I'd like to change the law").

Combines:
  1. Compiled Lean 4 pure-kernel constraint evaluation (`danish-law --test-thesis <file>`)
  2. Live Danish statutory amendment & cross-reference blast radius across all 1,545
     in-force Danish primary statutes in `data/corpus_statutes.jsonl`.
"""

from __future__ import annotations

import argparse
import collections
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
EXE_PATH = ROOT / ".lake" / "build" / "bin" / "danish-law"
CORPUS_JSONL = ROOT / "data" / "corpus_statutes.jsonl"


def compute_blast_radius(target_doc_ids: List[str]) -> Dict[str, Any]:
    """Scan `data/corpus_statutes.jsonl` to find every in-force Danish statute that
    cross-references the primary Danish tax statutes needing amendment."""
    target_set = set(target_doc_ids)
    meta_by_id: Dict[str, Dict[str, Any]] = {}
    inbound_refs: Dict[str, collections.Counter] = {d: collections.Counter() for d in target_doc_ids}
    titles: Dict[str, str] = {}

    if not CORPUS_JSONL.exists():
        return {"targets": [], "totalDownstreamStatutes": 0}

    with CORPUS_JSONL.open("r", encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            act = json.loads(s)
            did = act["docId"]
            titles[did] = act["popularTitle"] or act["title"]
            if did in target_set:
                meta_by_id[did] = {
                    "docId": did,
                    "title": titles[did],
                    "eli": act["eli"],
                    "accessionNumber": act["accessionNumber"],
                    "paragraffer": len(act["paragraffer"]),
                    "pendingAmendments": len(act["amendments"]),
                }
            for p in act["paragraffer"]:
                for stk in p["stykker"]:
                    for r in stk["refs"]:
                        if r["scope"] == "crossAct" and r["targetDocId"] in target_set and did != r["targetDocId"]:
                            inbound_refs[r["targetDocId"]][did] += 1

    all_downstream = set()
    targets_out = []
    for did in target_doc_ids:
        info = meta_by_id.get(did, {"docId": did, "title": did, "eli": "", "paragraffer": 0, "pendingAmendments": 0})
        citing = inbound_refs[did]
        all_downstream.update(citing.keys())
        top_citers = [
            {"docId": cid, "title": titles.get(cid, cid), "citationCount": cnt}
            for cid, cnt in citing.most_common(5)
        ]
        targets_out.append({
            **info,
            "citedByStatutesCount": len(citing),
            "totalInboundCitations": sum(citing.values()),
            "topCitingStatutes": top_citers,
        })

    return {
        "targets": targets_out,
        "totalDownstreamStatutes": len(all_downstream),
    }


def evaluate_thesis(thesis: Dict[str, Any]) -> Dict[str, Any]:
    if not EXE_PATH.exists():
        raise FileNotFoundError(f"Lean binary not built at {EXE_PATH} — run `lake build` first.")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(thesis, tmp, ensure_ascii=False)
        tmp_path = Path(tmp.name)
    try:
        proc = subprocess.run(
            [str(EXE_PATH), "--test-thesis", str(tmp_path)],
            capture_output=True,
            text=True,
            check=True,
        )
        lean_res = json.loads(proc.stdout)
    finally:
        tmp_path.unlink(missing_ok=True)

    blast = compute_blast_radius(lean_res["primaryDanishStatutesToAmend"])
    return {"leanEvaluation": lean_res, "danishStatutoryBlastRadius": blast}


def print_report(result: Dict[str, Any]) -> None:
    ev = result["leanEvaluation"]
    blast = result["danishStatutoryBlastRadius"]
    print(f"=== THESIS: {ev['title']} ===")
    print(f"VERDICT   : {ev['verdict']}")
    print()
    if not ev["conflicts"]:
        print("Legal blockers / warnings: NONE detected in encoded constitutional & EU rules.")
    else:
        print(f"Legal blockers / warnings ({len(ev['conflicts'])}):")
        for c in ev["conflicts"]:
            print(f"  [{c['severity'].upper()}] {c['code']} — {c['citation']}")
            print(f"      Issue     : {c['summary']}")
            print(f"      Mitigation: {c['mitigation']}")
    print()
    print(
        f"Danish Statutory Blast Radius: {len(blast['targets'])} primary tax statute(s) to amend, "
        f"cross-referenced by {blast['totalDownstreamStatutes']} other in-force Danish Acts:"
    )
    for t in blast["targets"]:
        print(
            f"  - {t['title']} ({t['docId']}, {t['paragraffer']} §§, {t['pendingAmendments']} pending post-LBK amends) "
            f"— cited {t['totalInboundCitations']}× by {t['citedByStatutesCount']} other Acts"
        )
        for citer in t["topCitingStatutes"][:3]:
            print(f"      ↳ {citer['title']} ({citer['docId']}, {citer['citationCount']} refs)")
    print()


SAMPLE_THESES: List[Dict[str, Any]] = [
    {
        "title": "Cut corporate tax to 10% for green-tech firms in Nordjylland (uncapped, unnotified)",
        "instrument": "actOfFolketing",
        "taxKind": "corporateIncome",
        "targetRateBps": 1000,
        "recipient": "undertakings",
        "targeting": [{"sectorOrIndustry": {"name": "green-tech"}}, {"geographicRegion": {"region": "Nordjylland"}}],
        "maxBenefitPerUndertakingEur3Yr": None,
        "coveredByGBER": False,
        "notifiedToEUCommission": False,
        "appliesToLargeMNEsOver750mEur": True,
        "vatAnnexIIICategory": False,
        "meetsEUEnergyMinima": True,
    },
    {
        "title": "Same 10% green-tech cut redesigned: SME-only (excludes €750M+ MNEs) & capped at €300k/3yr de minimis",
        "instrument": "actOfFolketing",
        "taxKind": "corporateIncome",
        "targetRateBps": 1000,
        "recipient": "undertakings",
        "targeting": [{"sectorOrIndustry": {"name": "green-tech"}}, "companySizeOrAge"],
        "maxBenefitPerUndertakingEur3Yr": 300000,
        "coveredByGBER": False,
        "notifiedToEUCommission": False,
        "appliesToLargeMNEsOver750mEur": False,
        "vatAnnexIIICategory": False,
        "meetsEUEnergyMinima": True,
    },
    {
        "title": "Lower personal income tax to 15% for Danish citizens under age 25 via ministerial executive order",
        "instrument": "executiveOrder",
        "taxKind": "personalIncome",
        "targetRateBps": 1500,
        "recipient": "individuals",
        "targeting": ["ageGroup", "danishCitizenshipOnly"],
        "maxBenefitPerUndertakingEur3Yr": None,
        "coveredByGBER": False,
        "notifiedToEUCommission": False,
        "appliesToLargeMNEsOver750mEur": False,
        "vatAnnexIIICategory": False,
        "meetsEUEnergyMinima": True,
    },
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Test a Danish tax policy thesis against Lean 4 + live 1,545-act corpus")
    parser.add_argument("--file", type=Path, help="Path to a TaxPolicyThesis JSON file")
    parser.add_argument("--demo", action="store_true", help="Run 3 built-in demonstration tax theses")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    if args.file:
        theses = [json.loads(args.file.read_text(encoding="utf-8"))]
    else:
        theses = SAMPLE_THESES

    results = [evaluate_thesis(t) for t in theses]
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            print_report(r)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
