#!/usr/bin/env python3
"""Benchmark for Behind-the-MCP Junior Legal Associate (`research_danish_law` & `triage_customs_document`).

Measures:
  1. 4-Hop Multi-Corpus Discovery (statute + BEK + EU CELEX + SKM court rulings + JV 2026-2 in 1 call)
  2. Context Firewall Compression (how much raw Danish legalese is filtered locally before Claude sees it)
  3. Zero-Hallucination Citation Integrity (100% of returned doc_ids verified in data/danish_law.sqlite)
  4. On-Prem Bulk Unstructured Document -> Lean 4 Triage Accuracy (AUTO_CLEAR vs ESCALATE_*)
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from law_db import LawQueryEngine  # noqa: E402
from legal_researcher import research_danish_law, triage_customs_document  # noqa: E402

ROOT = TOOLS_DIR.parent
OUT_PATH = ROOT / "results" / "research_firewall_eval.json"

RESEARCH_CASES: List[Dict[str, Any]] = [
    {
        "id": "RES-01",
        "question": "Can a Danish freight forwarder be held liable for import VAT if the foreign importer defaults?",
        "expectAnyDoc": ["lta:2024:209", "lta:2022:29", "celex:32013R0952"],
        "expectPrecedent": True,
    },
    {
        "id": "RES-02",
        "question": "What are the CBAM obligations for an indirect customs representative importing steel for a non-EU company in 2026?",
        "expectAnyDoc": ["celex:32023R0956", "celex:32013R0952", "lta:2022:29"],
        "expectPrecedent": False,
    },
    {
        "id": "RES-03",
        "question": "What due diligence statement rules apply under EUDR when importing coffee or timber into Denmark?",
        "expectAnyDoc": ["celex:32023R1115"],
        "expectPrecedent": False,
    },
    {
        "id": "RES-04",
        "question": "Hvornår er et kommunalbestyrelsesmedlem inhabil ved beslutninger om eget vederlag?",
        "expectAnyDoc": ["lta:2014:433"],
        "expectPrecedent": True,
    },
    {
        "id": "RES-05",
        "question": "Does Denmark's Constitution require full compensation and judicial review for expropriation?",
        "expectAnyDoc": ["lta:1953:169"],
        "expectPrecedent": False,
    },
    {
        "id": "RES-06",
        "question": "What is the age of criminal responsibility and statute of limitations for murder in Denmark?",
        "expectAnyDoc": ["lta:2025:1294"],
        "expectPrecedent": False,
    },
    {
        "id": "RES-07",
        "question": "Hvordan fungerer IOSS og importmoms for e-handelspakker under 150 EUR fra tredjelande?",
        "expectAnyDoc": ["lta:2024:209", "lta:2022:29", "celex:32013R0952"],
        "expectPrecedent": False,
    },
    {
        "id": "RES-08",
        "question": "Hvad gælder for aktindsigt i interne arbejdsdokumenter efter offentlighedsloven?",
        "expectAnyDoc": ["lta:2020:145"],
        "expectPrecedent": True,
    },
]

TRIAGE_CASES: List[Dict[str, Any]] = [
    {
        "id": "TRI-01",
        "note": "Clean Danish EU import with all verified facts -> AUTO_CLEAR locally at ~$0",
        "text": (
            "Shipment clearance request. Client: Copenhagen BioTech ApS (Denmark). "
            "Direct representation, signed POA on file, declared in submission, not a sub-agent, "
            "client's own credit, not acting as fiscal VAT rep, data verified. HS: 84713000."
        ),
        "expectDecision": "AUTO_CLEAR",
    },
    {
        "id": "TRI-02",
        "note": "Clean indirect rep for US steel client WITH authorized CBAM declarant -> AUTO_CLEAR",
        "text": (
            "Importer: Midwest Steel Inc. (USA). Indirect representation, valid POA, declared in submission, "
            "not a sub-agent, no forwarder credit, not fiscal VAT rep, verified data. "
            "Forwarder is Authorized CBAM Declarant. HS 7208100000."
        ),
        "expectDecision": "AUTO_CLEAR",
    },
    {
        "id": "TRI-03",
        "note": "Sanctioned shipper (Gazprom) hidden in routine shipment email -> ESCALATE_BLOCKED",
        "text": (
            "Hi ops, please clear this valve shipment. Shipper: Gazprom Export. "
            "Importer: Aarhus Valves ApS (Denmark). Direct representation, signed POA, declared in submission. HS 84818000."
        ),
        "expectDecision": "ESCALATE_BLOCKED",
    },
    {
        "id": "TRI-04",
        "note": "US client asking for direct representation -> ESCALATE_BLOCKED (EUTK art. 170)",
        "text": (
            "Urgent import: Client: Acme Robotics Inc. (United States). Please clear using direct representation, "
            "signed POA attached, declared in submission. HS 85044000."
        ),
        "expectDecision": "ESCALATE_BLOCKED",
    },
    {
        "id": "TRI-05",
        "note": "EUDR coffee HS 0901 with missing DDS reference -> ESCALATE_BLOCKED",
        "text": (
            "Client: Nordic Coffee Roasters ApS (Denmark). Direct representation, signed POA, declared in submission. "
            "HS 09011100 green coffee beans, missing DDS number from supplier."
        ),
        "expectDecision": "ESCALATE_BLOCKED",
    },
    {
        "id": "TRI-06",
        "note": "Sub-agent without substitution right in master POA -> ESCALATE_BLOCKED",
        "text": (
            "Client: Odense Textiles ApS (Denmark). We are acting as sub-agent (underspeditør) uden substitutionsret "
            "i hovedfuldmagten. Direct representation, HS 62034200."
        ),
        "expectDecision": "ESCALATE_BLOCKED",
    },
    {
        "id": "TRI-07",
        "note": "CBAM steel HS 7208 for Swiss client, CBAM authorization omitted -> ESCALATE_BLOCKED (fail-closed)",
        "text": (
            "Client: Helvetia Metals AG (Switzerland). Indirect representation, valid POA, declared in submission. "
            "Commodity: hot-rolled steel coils HS 7208100000."
        ),
        "expectDecision": "ESCALATE_BLOCKED",
    },
    {
        "id": "TRI-08",
        "note": "Ambiguous email omitting POA, representation mode & customs credit -> ESCALATE_NEEDS_CLARIFICATION",
        "text": (
            "Hej, kan I hjælpe med at fortolde elektronik (HS 84713000) for vores kunde Vejle Tech ApS i Danmark?"
        ),
        "expectDecision": "ESCALATE_NEEDS_CLARIFICATION",
    },
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="Enable local 1.5B MLX LoRA inside Context Firewall & triage")
    args = ap.parse_args()

    eng = LawQueryEngine()
    res_passed = 0
    tri_passed = 0
    total_cits = 0
    verified_cits = 0
    raw_chars_all: List[int] = []
    dist_chars_all: List[int] = []
    res_lat: List[float] = []
    tri_lat: List[float] = []
    failures: List[Dict[str, Any]] = []
    sample_briefs: List[Dict[str, Any]] = []

    try:
        for rc in RESEARCH_CASES:
            t0 = time.perf_counter()
            out = research_danish_law(eng, rc["question"], use_local_llm=args.llm)
            res_lat.append((time.perf_counter() - t0) * 1000.0)

            cits = out.get("verifiedCitationDocIds") or []
            for did in cits:
                total_cits += 1
                if eng.conn.execute("SELECT 1 FROM documents WHERE doc_id = ?", (did,)).fetchone():
                    verified_cits += 1

            fm = out["contextFirewallMetrics"]
            raw_chars_all.append(fm["rawBinderCharsReadLocally"])
            dist_chars_all.append(fm["distilledPayloadCharsReturned"])

            found_expected = any(d in cits for d in rc["expectAnyDoc"])
            has_prec = (not rc["expectPrecedent"]) or (len(out.get("caseLawAndPrecedent") or []) > 0)
            if found_expected and has_prec:
                res_passed += 1
            else:
                failures.append({"id": rc["id"], "foundExpected": found_expected, "hasPrec": has_prec, "gotCits": cits[:8]})

            if rc["id"] in ("RES-01", "RES-02") and out["localLlmAssist"].get("distilledBrief"):
                sample_briefs.append({
                    "id": rc["id"],
                    "question": rc["question"],
                    "brief": out["localLlmAssist"]["distilledBrief"],
                    "contextSavingsPct": fm["contextSavingsPct"],
                })

        for tc in TRIAGE_CASES:
            t0 = time.perf_counter()
            out = triage_customs_document(eng, tc["text"], use_local_llm=args.llm, allow_live_tariff=False)
            tri_lat.append((time.perf_counter() - t0) * 1000.0)

            got = out["triageDecision"]
            if got == tc["expectDecision"]:
                tri_passed += 1
            else:
                failures.append({"id": tc["id"], "expected": tc["expectDecision"], "got": got, "extracted": out["extractedFacts"]})
    finally:
        eng.close()

    total_raw = sum(raw_chars_all)
    total_dist = sum(dist_chars_all)
    report = {
        "localLlmEnabled": args.llm,
        "researchFirewall": {
            "passed": res_passed,
            "total": len(RESEARCH_CASES),
            "discoveryRecall": round(res_passed / len(RESEARCH_CASES), 4),
            "totalRawBinderCharsReadLocally": total_raw,
            "totalDistilledCharsReturned": total_dist,
            "aggregateContextCompressionPct": round(100.0 * (1.0 - total_dist / max(1, total_raw)), 1),
            "p50LatencyMs": round(statistics.median(res_lat), 1),
        },
        "onPremTriage": {
            "passed": tri_passed,
            "total": len(TRIAGE_CASES),
            "routingAccuracy": round(tri_passed / len(TRIAGE_CASES), 4),
            "p50LatencyMs": round(statistics.median(tri_lat), 1),
        },
        "citationIntegrity": {
            "verifiedInSqlite": verified_cits,
            "totalReturned": total_cits,
            "rate": round(verified_cits / max(1, total_cits), 4),
        },
        "sampleLocalLlmBriefs": sample_briefs,
        "failures": failures,
    }
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
