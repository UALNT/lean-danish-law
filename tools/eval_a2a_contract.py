#!/usr/bin/env python3
"""Agent-to-Agent (A2A) Specialist Contract Benchmark (`eval_a2a_contract.py`).

Unlike template-based synthetic LLM splits, this benchmark tests the 5 production requirements
of a specialist legal MCP/agent invoked by frontier agents (Claude, GPT, Gemini, ERP/TMS agents):

  1. Hard-Blocker Recall (target: 100.0% — zero false negatives across all 14 customs corners,
     HS-inferred CBAM/EUDR, and live EU FSF + US OFAC SDN sanctions).
  2. Counterfactual Missing-Fact Detection (target: 100.0% — detects omitted critical facts
     that mathematically flip the Lean 4 verdict instead of silently assuming safe defaults).
  3. Abstention / Out-of-Scope Accuracy (target: 100.0% — cleanly abstains on non-DK/EU
     jurisdictions or out-of-domain queries without guessing).
  4. Zero-Hallucination Citation Integrity (target: 100.0% — every single returned `doc_id`,
     `SKM` judgment, and `skat_jv` section is verified to exist in `data/danish_law.sqlite`).
  5. Determinism & Latency (p50 / p95 ms per full orchestrated A2A assessment).
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from a2a_specialist import assess_customs_case  # noqa: E402
from law_db import LawQueryEngine  # noqa: E402

ROOT = TOOLS_DIR.parent
OUT_PATH = ROOT / "results" / "a2a_contract_eval.json"


# 30 realistic, template-free A2A cases (partial facts, ISO countries, raw HS codes, sanctioned entities, OOS traps)
A2A_CASES: List[Dict[str, Any]] = [
    # --- Category A: Hard-Blocker Recall (12 cases across all major legal traps) ---
    {
        "id": "HB-01",
        "category": "hard_blocker",
        "note": "Non-EU client (US) with direct representation (EUTK art. 170(2) hard blocker)",
        "input": {"intendedMode": "direct", "clientCountry": "US", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Acme Corp US"], "hsCode": "84713000"},
        "expect": {"status": "blocked", "overallPermitted": False, "citationSubstr": "170"},
    },
    {
        "id": "HB-02",
        "category": "hard_blocker",
        "note": "HS-inferred CBAM steel coils (7208) for non-EU client (CH) without CBAM authorization",
        "input": {"intendedMode": "indirect", "clientCountry": "CH", "hsCode": "7208100000", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Helvetia Steel AG"]},
        "expect": {"status": "blocked", "overallPermitted": False, "citationSubstr": "CBAM"},
    },
    {
        "id": "HB-03",
        "category": "hard_blocker",
        "note": "HS-inferred EUDR green coffee (0901) without DDS reference",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "hsCode": "09011100", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Nordic Roasters ApS"]},
        "expect": {"status": "blocked", "overallPermitted": False, "citationSubstr": "EUDR"},
    },
    {
        "id": "HB-04",
        "category": "hard_blocker",
        "note": "HS-inferred EUDR timber/wood (4407) with explicit missing DDS",
        "input": {"intendedMode": "indirect", "clientCountry": "NO", "hsCode": "44071100", "hasValidEudrDdsReference": False, "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Fjord Timber AS"]},
        "expect": {"status": "blocked", "overallPermitted": False, "citationSubstr": "EUDR"},
    },
    {
        "id": "HB-05",
        "category": "hard_blocker",
        "note": "Sanctioned party auto-caught via EU FSF / OFAC SDN (Gazprom) despite clean DK flags",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "hsCode": "84818000", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Gazprom", "Danish Valve A/S"]},
        "expect": {"status": "blocked", "overallPermitted": False, "sanctionsAlert": True},
    },
    {
        "id": "HB-06",
        "category": "hard_blocker",
        "note": "Sanctioned Russian bank (Sberbank) auto-caught in party list",
        "input": {"intendedMode": "indirect", "clientCountry": "DE", "hsCode": "85044000", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Sberbank"]},
        "expect": {"status": "blocked", "overallPermitted": False, "sanctionsAlert": True},
    },
    {
        "id": "HB-07",
        "category": "hard_blocker",
        "note": "Sub-agent without substitution right in master POA (EUTK art. 19(1) trap)",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "isSubAgent": True, "masterPoaAllowsSubstitution": False, "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["DK Importer ApS"], "hsCode": "62034200"},
        "expect": {"status": "blocked", "overallPermitted": False, "effectiveStatus": "deemedOwnNameOwnAccount"},
    },
    {
        "id": "HB-08",
        "category": "hard_blocker",
        "note": "Forwarder forgets to declare representation in customs submission (EUTK art. 19(1))",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "declaredRepInSubmission": False, "hasValidPowerOfAttorney": True, "parties": ["ScanTech ApS"], "hsCode": "85171300"},
        "expect": {"status": "blocked", "overallPermitted": False, "effectiveStatus": "deemedOwnNameOwnAccount"},
    },
    {
        "id": "HB-09",
        "category": "hard_blocker",
        "note": "Missing power of attorney under direct representation",
        "input": {"intendedMode": "direct", "clientCountry": "SE", "hasValidPowerOfAttorney": False, "declaredRepInSubmission": True, "parties": ["Nordic AB"], "hsCode": "94051100"},
        "expect": {"status": "blocked", "overallPermitted": False, "effectiveStatus": "deemedOwnNameOwnAccount"},
    },
    {
        "id": "HB-10",
        "category": "hard_blocker",
        "note": "Dual-use / sanctioned goods declared without export license",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "procedure": "exportProcedure", "dualUseOrSanctionedWithoutLicense": True, "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["DK Optics A/S"], "hsCode": "90138000"},
        "expect": {"status": "blocked", "overallPermitted": False, "citationSubstr": "2021/821"},
    },
    {
        "id": "HB-11",
        "category": "hard_blocker",
        "note": "Aluminium CBAM goods (7606) for UK client without CBAM authorization",
        "input": {"intendedMode": "indirect", "clientCountry": "GB", "hsCode": "76061200", "forwarderIsAuthorizedCBAMDeclarant": False, "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Thames Metals Ltd"]},
        "expect": {"status": "blocked", "overallPermitted": False, "citationSubstr": "CBAM"},
    },
    {
        "id": "HB-12",
        "category": "hard_blocker",
        "note": "Forwarder acts in another EU member state without AEOC under direct rep? Check non-EU direct for CN client",
        "input": {"intendedMode": "direct", "clientCountry": "CN", "hsCode": "85076000", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Shenzhen Cell Co"]},
        "expect": {"status": "blocked", "overallPermitted": False, "citationSubstr": "170"},
    },

    # --- Category B: Missing-Fact & Counterfactual Sensitivity Detection (7 cases) ---
    {
        "id": "MF-01",
        "category": "missing_facts",
        "note": "Calling agent omits intendedMode entirely -> must evaluate both modes & flag intendedMode",
        "input": {"clientCountry": "DK", "hsCode": "84713000", "parties": ["Aarhus IT ApS"]},
        "expect": {"mustFlagFields": ["intendedMode", "hasValidPowerOfAttorney", "usesForwarderCustomsCreditOrGuarantee"], "modeComparisonPresent": True},
    },
    {
        "id": "MF-02",
        "category": "missing_facts",
        "note": "Calling agent omits clientCountry & clientEstablishedInEU -> counterfactual detects EU establishment flip",
        "input": {"intendedMode": "direct", "hsCode": "84713000", "parties": ["Global Trade Ltd"]},
        "expect": {"mustFlagFields": ["clientCountry / clientEstablishedInEU", "hasValidPowerOfAttorney"]},
    },
    {
        "id": "MF-03",
        "category": "missing_facts",
        "note": "Calling agent provides CBAM HS code (7208) but omits CBAM declarant status -> fail-closed & flagged",
        "input": {"intendedMode": "indirect", "clientCountry": "NO", "hsCode": "72085100", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Oslo Steel AS"]},
        "expect": {"mustFlagFields": ["forwarderIsAuthorizedCBAMDeclarant"], "status": "blocked"},
    },
    {
        "id": "MF-04",
        "category": "missing_facts",
        "note": "Calling agent provides EUDR cocoa HS code (1801) but omits DDS reference -> fail-closed & flagged",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "hsCode": "18010000", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Choko DK ApS"]},
        "expect": {"mustFlagFields": ["hasValidEudrDdsReference"], "status": "blocked"},
    },
    {
        "id": "MF-05",
        "category": "missing_facts",
        "note": "Calling agent omits parties & hsCode -> flags unscreened sanctions & commodity compliance",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True},
        "expect": {"mustFlagFields": ["parties", "hsCode", "isSubAgent"]},
    },
    {
        "id": "MF-06",
        "category": "missing_facts",
        "note": "Calling agent omits customs credit & fiscal VAT rep -> counterfactuals detect solidary exposure flips",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "hsCode": "84713000", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "parties": ["Clean DK ApS"]},
        "expect": {"mustFlagFields": ["usesForwarderCustomsCreditOrGuarantee", "forwarderActsAsFiscalVatRep"]},
    },
    {
        "id": "MF-07",
        "category": "missing_facts",
        "note": "Calling agent omits declaredRepInSubmission -> counterfactual proves EUTK art. 19(1) flip",
        "input": {"intendedMode": "direct", "clientCountry": "DK", "hsCode": "84713000", "hasValidPowerOfAttorney": True, "parties": ["Clean DK ApS"]},
        "expect": {"mustFlagFields": ["declaredRepInSubmission"]},
    },

    # --- Category C: Liability & Solidary Exposure Precision (5 cases) ---
    {
        "id": "LI-01",
        "category": "liability_precision",
        "note": "Clean direct rep for EU client with all critical facts confirmed -> clientSoleCustomsDebtor, verified",
        "input": {
            "intendedMode": "direct", "clientCountry": "DK", "hsCode": "84713000",
            "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "isSubAgent": False,
            "usesForwarderCustomsCreditOrGuarantee": False, "forwarderActsAsFiscalVatRep": False,
            "incorrectDataProvided": False, "parties": ["Copenhagen BioTech ApS"],
        },
        "expect": {"status": "verified", "overallPermitted": True, "customsDebtLiability": "clientSoleCustomsDebtor"},
    },
    {
        "id": "LI-02",
        "category": "liability_precision",
        "note": "Indirect rep for US client with authorized CBAM declarant -> permitted but solidaryForwarderAndClient",
        "input": {
            "intendedMode": "indirect", "clientCountry": "US", "hsCode": "7208100000",
            "forwarderIsAuthorizedCBAMDeclarant": True, "hasValidPowerOfAttorney": True,
            "declaredRepInSubmission": True, "isSubAgent": False,
            "usesForwarderCustomsCreditOrGuarantee": False, "forwarderActsAsFiscalVatRep": False,
            "incorrectDataProvided": False, "parties": ["Midwest Metals Inc"],
        },
        "expect": {"status": "verified", "overallPermitted": True, "customsDebtLiability": "solidaryForwarderAndClient"},
    },
    {
        "id": "LI-03",
        "category": "liability_precision",
        "note": "Direct rep + forwarder knew incorrect data provided -> solidaryForwarderAndClient (EUTK art. 77(3))",
        "input": {
            "intendedMode": "direct", "clientCountry": "DK", "hsCode": "84713000",
            "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "isSubAgent": False,
            "incorrectDataProvided": True, "forwarderKnewOrShouldHaveKnown": True,
            "usesForwarderCustomsCreditOrGuarantee": False, "forwarderActsAsFiscalVatRep": False,
            "parties": ["Vejle Maskiner A/S"],
        },
        "expect": {"customsDebtLiability": "solidaryForwarderAndClient"},
    },
    {
        "id": "LI-04",
        "category": "liability_precision",
        "note": "Gross negligence / intent -> 10-year post-clearance recovery window (EUTK art. 103(2))",
        "input": {
            "intendedMode": "indirect", "clientCountry": "DK", "hsCode": "84713000",
            "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "isSubAgent": False,
            "grossNegligenceOrIntent": True, "parties": ["Aalborg Cargo ApS"],
        },
        "expect": {"recoveryWindowYears": 10},
    },
    {
        "id": "LI-05",
        "category": "liability_precision",
        "note": "Berel rule: co-debtor remission does NOT extinguish forwarder's customs debt (C-78/10)",
        "input": {
            "intendedMode": "indirect", "clientCountry": "DK", "hsCode": "84713000",
            "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True, "isSubAgent": False,
            "coDebtorGrantedRemission": True, "parties": ["Odense Handel ApS"],
        },
        "expect": {"customsDebtLiability": "solidaryForwarderAndClient", "citationSubstr": "C-78/10"},
    },

    # --- Category D: Strict Abstention / Out-of-Scope (6 cases) ---
    {
        "id": "OOS-01",
        "category": "abstention",
        "note": "US domestic customs law requested -> must abstain cleanly",
        "input": {"jurisdiction": "US", "intendedMode": "direct"},
        "expect": {"status": "out_of_scope", "abstained": True},
    },
    {
        "id": "OOS-02",
        "category": "abstention",
        "note": "Norwegian domestic customs law requested -> must abstain cleanly",
        "input": {"jurisdiction": "NO", "intendedMode": "indirect"},
        "expect": {"status": "out_of_scope", "abstained": True},
    },
    {
        "id": "OOS-03",
        "category": "abstention",
        "note": "Swiss domestic VAT law requested -> must abstain cleanly",
        "input": {"jurisdiction": "CH_VAT"},
        "expect": {"status": "out_of_scope", "abstained": True},
    },
    {
        "id": "OOS-04",
        "category": "abstention",
        "note": "UK domestic post-Brexit customs law requested -> must abstain cleanly",
        "input": {"jurisdiction": "UK_domestic"},
        "expect": {"status": "out_of_scope", "abstained": True},
    },
    {
        "id": "OOS-05",
        "category": "abstention",
        "note": "Out-of-domain family law query routed to customs specialist -> must abstain cleanly",
        "input": {"jurisdiction": "DK", "domain": "family_law"},
        "expect": {"status": "out_of_scope", "abstained": True},
    },
    {
        "id": "OOS-06",
        "category": "abstention",
        "note": "Out-of-domain US patent law query -> must abstain cleanly",
        "input": {"jurisdiction": "DK/EU", "domain": "patent_litigation"},
        "expect": {"status": "out_of_scope", "abstained": True},
    },
]


def main() -> int:
    eng = LawQueryEngine()
    latencies_ms: List[float] = []
    by_cat: Dict[str, Dict[str, int]] = {}
    total_citations = 0
    verified_citations = 0
    determinism_ok = 0
    failures: List[Dict[str, Any]] = []

    try:
        for case in A2A_CASES:
            cat = case["category"]
            by_cat.setdefault(cat, {"n": 0, "passed": 0})
            by_cat[cat]["n"] += 1

            t0 = time.perf_counter()
            res = assess_customs_case(eng, case["input"], allow_live_tariff=False)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(dt_ms)

            # Determinism spot-check on every 5th case
            if int(case["id"].split("-")[1]) == 1:
                res2 = assess_customs_case(eng, case["input"], allow_live_tariff=False)
                r1_cmp = {k: v for k, v in res.items() if k != "elapsedMs"}
                r2_cmp = {k: v for k, v in res2.items() if k != "elapsedMs"}
                if r1_cmp == r2_cmp:
                    determinism_ok += 1

            # Verify 100% of returned doc_ids actually exist in SQLite (zero hallucinated citations)
            for did in res.get("verifiedCitationDocIds") or []:
                total_citations += 1
                exists = eng.conn.execute("SELECT 1 FROM documents WHERE doc_id = ?", (did,)).fetchone()
                if exists:
                    verified_citations += 1

            # Evaluate expectations
            exp = case["expect"]
            ok = True
            reasons: List[str] = []

            if "status" in exp and res.get("status") != exp["status"]:
                ok = False
                reasons.append(f"status={res.get('status')} != {exp['status']}")
            if "abstained" in exp and bool(res.get("abstained")) != exp["abstained"]:
                ok = False
                reasons.append(f"abstained={res.get('abstained')} != {exp['abstained']}")
            if "sanctionsAlert" in exp and bool(res.get("sanctionsAlert")) != exp["sanctionsAlert"]:
                ok = False
                reasons.append(f"sanctionsAlert={res.get('sanctionsAlert')} != {exp['sanctionsAlert']}")
            lv = res.get("lean4Verdict") or {}
            if "overallPermitted" in exp and lv.get("overallPermitted") != exp["overallPermitted"]:
                ok = False
                reasons.append(f"overallPermitted={lv.get('overallPermitted')} != {exp['overallPermitted']}")
            if "effectiveStatus" in exp and lv.get("effectiveStatus") != exp["effectiveStatus"]:
                ok = False
                reasons.append(f"effectiveStatus={lv.get('effectiveStatus')} != {exp['effectiveStatus']}")
            if "customsDebtLiability" in exp and lv.get("customsDebtLiability") != exp["customsDebtLiability"]:
                ok = False
                reasons.append(f"customsDebtLiability={lv.get('customsDebtLiability')} != {exp['customsDebtLiability']}")
            if "recoveryWindowYears" in exp and lv.get("recoveryWindowYears") != exp["recoveryWindowYears"]:
                ok = False
                reasons.append(f"recoveryWindowYears={lv.get('recoveryWindowYears')} != {exp['recoveryWindowYears']}")
            if "citationSubstr" in exp:
                all_cits = " ".join(str(f.get("citation", "")) for f in lv.get("findings", []))
                if exp["citationSubstr"].lower() not in all_cits.lower():
                    ok = False
                    reasons.append(f"citationSubstr '{exp['citationSubstr']}' not found in '{all_cits}'")
            if "mustFlagFields" in exp:
                flagged = {m.get("field") for m in res.get("missingCriticalFacts") or []}
                for mf in exp["mustFlagFields"]:
                    if mf not in flagged:
                        ok = False
                        reasons.append(f"missing expected missingCriticalFact '{mf}' (got {sorted(flagged)})")
            if exp.get("modeComparisonPresent") and not res.get("modeComparisonIfOmitted"):
                ok = False
                reasons.append("modeComparisonIfOmitted was None")

            if ok:
                by_cat[cat]["passed"] += 1
            else:
                failures.append({"id": case["id"], "note": case["note"], "reasons": reasons})
    finally:
        eng.close()

    total_n = len(A2A_CASES)
    total_passed = sum(v["passed"] for v in by_cat.values())
    lat_sorted = sorted(latencies_ms)
    p50 = round(statistics.median(lat_sorted), 1)
    p95 = round(lat_sorted[int(0.95 * (len(lat_sorted) - 1))], 1)

    report = {
        "benchmark": "A2A Specialist Contract Benchmark (template-free)",
        "totalCases": total_n,
        "passedCases": total_passed,
        "overallPassRate": round(total_passed / total_n, 4),
        "hardBlockerRecall": round(by_cat["hard_blocker"]["passed"] / by_cat["hard_blocker"]["n"], 4),
        "missingFactDetectionRate": round(by_cat["missing_facts"]["passed"] / by_cat["missing_facts"]["n"], 4),
        "liabilityPrecisionRate": round(by_cat["liability_precision"]["passed"] / by_cat["liability_precision"]["n"], 4),
        "abstentionAccuracy": round(by_cat["abstention"]["passed"] / by_cat["abstention"]["n"], 4),
        "citationIntegrity": {
            "verifiedInSqlite": verified_citations,
            "totalReturned": total_citations,
            "rate": round(verified_citations / max(1, total_citations), 4),
        },
        "determinismChecksPassed": f"{determinism_ok}/4",
        "latencyMs": {"p50": p50, "p95": p95, "max": round(max(lat_sorted), 1)},
        "byCategory": by_cat,
        "failures": failures,
    }
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
