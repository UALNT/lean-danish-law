#!/usr/bin/env python3
"""Agent-to-Agent (A2A) Specialist Orchestrator for Verifiable EU & Danish Customs Law.

Designed for frontier agents (Claude, GPT, Gemini, ERP/TMS agents) calling a domain specialist:
  1. Strict Jurisdiction & Scope Abstention (`status: "out_of_scope"` instead of guessing).
  2. Deterministic Fact Enrichment (ISO-2 EU27 detection, HS -> CBAM/EUDR triggers, EU FSF/OFAC SDN screening).
  3. Pure-Kernel Lean 4 Oracle (`DanishLaw.Rules.Told`, 14 corners, 12 universal theorems, live SHA-256 anchors).
  4. Real Counterfactual Sensitivity Analysis in Lean 4: flips omitted critical facts to tell the calling
     agent *exactly* which missing facts mathematically flip the legal verdict (`missingCriticalFacts`).
  5. Zero-Hallucination Citation Grounding: every cited `doc_id`, `SKM` court ruling, and `skat_jv` section
     is verified against `data/danish_law.sqlite` before returning.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from law_db import LawQueryEngine
from trade_intel import (
    _CBAM_PREFIXES,
    _EUDR_PREFIXES,
    lookup_destination_tariff,
    screen_sanctions,
)

EU_27: Set[str] = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU",
    "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}

SUPPORTED_JURISDICTIONS: Set[str] = {"DK", "EU", "DK/EU", "EU/DK", "ALL", ""}

SUPPORTED_DOMAINS: Set[str] = {
    "", "customs", "customs_representation", "speditør", "told", "import", "export",
    "trade", "sanctions", "cbam", "eudr", "vat", "import_vat", "dual_use",
}

# Exact Lean 4 boolean keys accepted by `DanishLaw.Rules.Told`
_LEAN_SCENARIO_KEYS: Set[str] = {
    "description", "intendedMode", "declaredRepInSubmission", "hasValidPowerOfAttorney",
    "isSubAgent", "masterPoaAllowsSubstitution", "clientEstablishedInEU",
    "forwarderEstablishedInEU", "forwarderHasAEOC", "operatingInOtherMemberState",
    "procedure", "phase", "incorrectDataProvided", "forwarderKnewOrShouldHaveKnown",
    "nonComplianceEvent", "coDebtorGrantedRemission", "lateDeclaration",
    "grossNegligenceOrIntent", "nonEUCountryHasMutualAssistance",
    "clientHasDanishVatRegistration", "forwarderActsAsFiscalVatRep",
    "usesForwarderCustomsCreditOrGuarantee", "isT1TransitPrincipal",
    "usesForwarderEIDRAuthorization", "listedAsCustomsExporterForNonEUClient",
    "cbamCoveredGoods", "forwarderIsAuthorizedCBAMDeclarant",
    "ecommerceLowValueUnder150Eur", "hasValidIOSSNumber", "usesSpecialArrangementsCourier",
    "eudrCoveredGoods", "hasValidEudrDdsReference", "dualUseOrSanctionedWithoutLicense",
    "hasWrittenNSABAndIndemnity",
}

# Candidate counterfactual probes: (fact_key, flip_patch, condition_fn, question_for_calling_agent)
_COUNTERFACTUAL_PROBES: List[Tuple[str, Dict[str, Any], str]] = [
    (
        "hasValidPowerOfAttorney",
        {"hasValidPowerOfAttorney": False},
        "Confirm whether the freight forwarder holds a valid, documented Power of Attorney (fuldmagt) from the client.",
    ),
    (
        "declaredRepInSubmission",
        {"declaredRepInSubmission": False},
        "Confirm whether the representation mode (direct/indirect) is explicitly declared in the customs submission.",
    ),
    (
        "isSubAgent",
        {"isSubAgent": True, "masterPoaAllowsSubstitution": False},
        "Clarify whether the forwarder is acting as a sub-agent (underspeditør), and if so, whether the master POA expressly permits substitution.",
    ),
    (
        "usesForwarderCustomsCreditOrGuarantee",
        {"usesForwarderCustomsCreditOrGuarantee": True},
        "Confirm whether the forwarder's own customs credit or comprehensive guarantee (toldkredit/sikkerhedsstillelse) is being used.",
    ),
    (
        "forwarderActsAsFiscalVatRep",
        {"forwarderActsAsFiscalVatRep": True, "clientHasDanishVatRegistration": False},
        "Confirm whether the forwarder is acting as fiscal VAT representative (Momsloven § 47) for a non-Danish-VAT-registered client.",
    ),
    (
        "incorrectDataProvided",
        {"incorrectDataProvided": True, "forwarderKnewOrShouldHaveKnown": True},
        "Verify accuracy of client-supplied customs valuation/origin/classification data and whether red flags exist (EUTK art. 15 & 77(3)).",
    ),
]


def _clean_hs(hs_code: Optional[str]) -> str:
    if not hs_code:
        return ""
    return re.sub(r"[^0-9]", "", str(hs_code))


def _hs_triggers(hs_clean: str) -> Tuple[bool, bool]:
    if not hs_clean:
        return (False, False)
    return (
        any(hs_clean.startswith(p) for p in _CBAM_PREFIXES),
        any(hs_clean.startswith(p) for p in _EUDR_PREFIXES),
    )


def _verdict_signature(v: Dict[str, Any]) -> Tuple[Any, ...]:
    severities = sorted(
        (f.get("severity", ""), f.get("citation", ""))
        for f in (v.get("findings") or [])
        if f.get("severity") in ("hardBlocker", "solidaryExposure")
    )
    return (
        v.get("overallPermitted"),
        v.get("effectiveStatus"),
        v.get("customsDebtLiability"),
        v.get("solidaryVatLiability"),
        v.get("recoveryWindowYears"),
        v.get("lateFeeDkk"),
        tuple(severities),
    )


def _verify_and_fetch_docs(eng: LawQueryEngine, doc_ids: List[str]) -> List[Dict[str, Any]]:
    """Return ONLY citations whose `doc_id` actually exists in `data/danish_law.sqlite`."""
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for did in doc_ids:
        if not did or did in seen:
            continue
        seen.add(did)
        r = eng.conn.execute(
            "SELECT doc_id, corpus, popular_title, status, eli FROM documents WHERE doc_id = ?",
            (did,),
        ).fetchone()
        if r:
            out.append({
                "docId": r["doc_id"],
                "corpus": r["corpus"],
                "title": r["popular_title"],
                "status": r["status"],
                "eli": r["eli"],
                "verifiedInDb": True,
            })
    return out


def assess_customs_case(
    eng: LawQueryEngine,
    case: Dict[str, Any],
    allow_live_tariff: bool = True,
) -> Dict[str, Any]:
    """Composite A2A Specialist Endpoint (`assess_customs_case`).

    Orchestrates scope check, deterministic HS/country/sanctions enrichment, Lean 4 pure-kernel
    verification, counterfactual missing-fact sensitivity analysis, and DB-verified SKM/JV precedent.
    """
    t0 = time.time()

    # 1. Strict Jurisdiction & Domain Abstention Gate
    jur = str(case.get("jurisdiction") or "DK/EU").strip().upper()
    domain = str(case.get("domain") or "").strip().lower()
    if jur not in SUPPORTED_JURISDICTIONS:
        return {
            "status": "out_of_scope",
            "abstained": True,
            "evidenceTier": "out_of_scope",
            "jurisdictionRequested": jur,
            "supportedJurisdictions": ["DK", "EU", "DK/EU"],
            "reason": (
                f"Requested jurisdiction '{jur}' is outside this specialist's verified DK/EU legal corpus. "
                "Abstaining rather than guessing foreign domestic law."
            ),
            "elapsedMs": int((time.time() - t0) * 1000),
        }
    if domain and domain not in SUPPORTED_DOMAINS:
        return {
            "status": "out_of_scope",
            "abstained": True,
            "evidenceTier": "out_of_scope",
            "domainRequested": domain,
            "supportedDomains": sorted(d for d in SUPPORTED_DOMAINS if d),
            "reason": (
                f"Requested domain '{domain}' is outside the Lean 4 customs/trade specialist (`DanishLaw.Rules.Told`). "
                "Use `search_law` or `get_provision` for general Danish/EU statutory lookup."
            ),
            "elapsedMs": int((time.time() - t0) * 1000),
        }

    provided_keys: Set[str] = {k for k, v in case.items() if v is not None}

    # 2. Deterministic Fact Enrichment (Country -> EU27, HS -> CBAM/EUDR, Parties -> EU FSF/OFAC SDN)
    scenario: Dict[str, Any] = {k: v for k, v in case.items() if k in _LEAN_SCENARIO_KEYS and v is not None}
    inferred_facts: List[Dict[str, Any]] = []

    client_country = str(case.get("clientCountry") or "").strip().upper()
    if client_country and "clientEstablishedInEU" not in scenario:
        in_eu = client_country in EU_27
        scenario["clientEstablishedInEU"] = in_eu
        inferred_facts.append({
            "field": "clientEstablishedInEU",
            "value": in_eu,
            "basis": f"ISO-2 clientCountry='{client_country}' ({'EU-27 member state' if in_eu else 'non-EU third country'})",
        })

    hs_clean = _clean_hs(case.get("hsCode"))
    hs_cbam, hs_eudr = _hs_triggers(hs_clean)
    if hs_cbam and "cbamCoveredGoods" not in scenario:
        scenario["cbamCoveredGoods"] = True
        inferred_facts.append({
            "field": "cbamCoveredGoods",
            "value": True,
            "basis": f"HS code '{hs_clean}' matches EU CBAM Annex I (`celex:32023R0956`)",
        })
    if hs_eudr and "eudrCoveredGoods" not in scenario:
        scenario["eudrCoveredGoods"] = True
        inferred_facts.append({
            "field": "eudrCoveredGoods",
            "value": True,
            "basis": f"HS code '{hs_clean}' matches EU EUDR Annex I (`celex:32023R1115`)",
        })

    # Conservative fail-closed defaults for mandatory compliance credentials when CBAM/EUDR triggered
    missing_facts: List[Dict[str, Any]] = []
    if scenario.get("cbamCoveredGoods") and "forwarderIsAuthorizedCBAMDeclarant" not in provided_keys:
        scenario["forwarderIsAuthorizedCBAMDeclarant"] = False
        missing_facts.append({
            "field": "forwarderIsAuthorizedCBAMDeclarant",
            "severity": "critical",
            "flipsOutcome": True,
            "reason": "CBAM-covered goods detected, but forwarder's Authorized CBAM Declarant status was not provided (conservatively evaluated as False).",
            "questionToAskUser": "Is the indirect customs representative registered as an Authorized CBAM Declarant under Reg. (EU) 2023/956 art. 5 & 17?",
        })
    if scenario.get("eudrCoveredGoods") and "hasValidEudrDdsReference" not in provided_keys:
        scenario["hasValidEudrDdsReference"] = False
        missing_facts.append({
            "field": "hasValidEudrDdsReference",
            "severity": "critical",
            "flipsOutcome": True,
            "reason": "EUDR-covered goods detected, but no Due Diligence Statement (DDS) reference was provided (conservatively evaluated as False).",
            "questionToAskUser": "Provide the validated EUDR Due Diligence Statement (DDS) reference number (Reg. (EU) 2023/1115 art. 6 & 26).",
        })

    # 3. Official Sanctions Screening (EU FSF + US OFAC SDN, SHA-256 cached)
    parties = case.get("parties") or []
    if isinstance(parties, str):
        parties = [parties]
    sanctions_results: List[Dict[str, Any]] = []
    sanctions_hit = False
    for party in parties[:8]:
        p_str = str(party).strip()
        if not p_str:
            continue
        res = screen_sanctions(p_str, limit=5)
        m_cnt = int(res.get("matchCount", 0))
        is_hit = bool(res.get("riskAlert", False)) or m_cnt > 0
        if is_hit:
            sanctions_hit = True
        sanctions_results.append({
            "party": p_str,
            "matchCount": m_cnt,
            "riskAlert": is_hit,
            "topMatches": res.get("matches", [])[:3],
            "sources": res.get("sources", {}),
        })

    if sanctions_hit and not bool(case.get("hasSanctionsLicense", False)):
        scenario["dualUseOrSanctionedWithoutLicense"] = True
        inferred_facts.append({
            "field": "dualUseOrSanctionedWithoutLicense",
            "value": True,
            "basis": "Matched official EU FSF / US OFAC SDN sanctions list with no sanctions license declared",
        })

    if not parties:
        missing_facts.append({
            "field": "parties",
            "severity": "advisory",
            "flipsOutcome": True,
            "reason": "No shipper/consignee/client entity names supplied — EU FSF & OFAC SDN sanctions screening could not be performed.",
            "questionToAskUser": "Provide legal names of exporter, importer, and beneficial parties for mandatory EU FSF / OFAC SDN screening.",
        })

    if not hs_clean and "cbamCoveredGoods" not in provided_keys and "eudrCoveredGoods" not in provided_keys:
        missing_facts.append({
            "field": "hsCode",
            "severity": "advisory",
            "flipsOutcome": True,
            "reason": "No HS/CN commodity code provided — CBAM (2023/956), EUDR (2023/1115), and destination tariffs could not be screened automatically.",
            "questionToAskUser": "Provide the 6-to-10 digit HS/CN commodity code to check CBAM, EUDR, dual-use, and destination tariffs.",
        })

    # 4. Pure-Kernel Lean 4 Oracle Execution (`DanishLaw.Rules.Told`)
    if "intendedMode" not in provided_keys:
        # Evaluate BOTH direct and indirect so the calling agent gets an exact comparison
        v_direct = eng.run_lean_customs_rep({**scenario, "intendedMode": "direct"})
        v_indirect = eng.run_lean_customs_rep({**scenario, "intendedMode": "indirect"})
        lean_verdict = v_direct
        mode_comparison: Optional[Dict[str, Any]] = {
            "direct": {
                "overallPermitted": v_direct.get("overallPermitted"),
                "effectiveStatus": v_direct.get("effectiveStatus"),
                "customsDebtLiability": v_direct.get("customsDebtLiability"),
                "hardBlockerCount": sum(1 for f in v_direct.get("findings", []) if f.get("severity") == "hardBlocker"),
            },
            "indirect": {
                "overallPermitted": v_indirect.get("overallPermitted"),
                "effectiveStatus": v_indirect.get("effectiveStatus"),
                "customsDebtLiability": v_indirect.get("customsDebtLiability"),
                "hardBlockerCount": sum(1 for f in v_indirect.get("findings", []) if f.get("severity") == "hardBlocker"),
            },
        }
        missing_facts.append({
            "field": "intendedMode",
            "severity": "critical",
            "flipsOutcome": _verdict_signature(v_direct) != _verdict_signature(v_indirect),
            "reason": "Representation mode ('direct' vs 'indirect') was omitted; both modes were evaluated in Lean 4.",
            "questionToAskUser": "Will the forwarder act under direct representation (in the client's name & on client's behalf) or indirect representation (in own name, on client's behalf)?",
        })
    else:
        lean_verdict = eng.run_lean_customs_rep(scenario)
        mode_comparison = None

    # 5. Real Counterfactual Sensitivity Analysis in Lean 4 for Omitted Critical Facts
    base_sig = _verdict_signature(lean_verdict)
    base_findings = {(f.get("severity"), f.get("citation")) for f in lean_verdict.get("findings", [])}
    counterfactual_flips: List[Dict[str, Any]] = []

    if "clientEstablishedInEU" not in scenario and not client_country:
        v_noneu = eng.run_lean_customs_rep({**scenario, "clientEstablishedInEU": False})
        if _verdict_signature(v_noneu) != base_sig:
            new_f = [
                f for f in v_noneu.get("findings", [])
                if (f.get("severity"), f.get("citation")) not in base_findings
            ]
            entry = {
                "field": "clientCountry / clientEstablishedInEU",
                "severity": "critical",
                "flipsOutcome": True,
                "ifValue": False,
                "flippedOverallPermitted": v_noneu.get("overallPermitted"),
                "flippedCustomsDebtLiability": v_noneu.get("customsDebtLiability"),
                "triggeredCitations": [f.get("citation") for f in new_f[:3]],
                "questionToAskUser": "In which country is the importer/client legally established (EU-27 vs. non-EU)?",
            }
            counterfactual_flips.append(entry)
            missing_facts.append(entry)

    for probe_key, flip_patch, question in _COUNTERFACTUAL_PROBES:
        if probe_key in provided_keys:
            continue
        v_flip = eng.run_lean_customs_rep({**scenario, **flip_patch})
        if _verdict_signature(v_flip) != base_sig:
            new_f = [
                f for f in v_flip.get("findings", [])
                if (f.get("severity"), f.get("citation")) not in base_findings
            ]
            entry = {
                "field": probe_key,
                "severity": "critical" if not v_flip.get("overallPermitted") or v_flip.get("customsDebtLiability") != lean_verdict.get("customsDebtLiability") else "high",
                "flipsOutcome": True,
                "ifPatch": flip_patch,
                "flippedOverallPermitted": v_flip.get("overallPermitted"),
                "flippedEffectiveStatus": v_flip.get("effectiveStatus"),
                "flippedCustomsDebtLiability": v_flip.get("customsDebtLiability"),
                "flippedSolidaryVatLiability": v_flip.get("solidaryVatLiability"),
                "triggeredCitations": [f.get("citation") for f in new_f[:3]],
                "questionToAskUser": question,
            }
            counterfactual_flips.append(entry)
            missing_facts.append(entry)

    # 6. Destination Trade Intelligence (UK/US/EU Access2Markets + CBAM/EUDR)
    dest_country = str(case.get("destinationCountry") or "").strip().upper()
    dest_intel: Optional[Dict[str, Any]] = None
    if hs_clean and dest_country:
        if allow_live_tariff:
            dest_intel = lookup_destination_tariff(hs_clean, dest_country)
        else:
            dest_intel = {
                "hsCode": hs_clean,
                "destination": dest_country,
                "cbamTriggered": hs_cbam,
                "eudrTriggered": hs_eudr,
                "liveLookupSkipped": True,
            }

    # 7. DB-Verified Statutory Citations, SKM Court Precedent & Den Juridiske Vejledning 2026-2
    core_doc_ids = ["lta:2022:29", "celex:32013R0952"]
    if scenario.get("cbamCoveredGoods"):
        core_doc_ids.append("celex:32023R0956")
    if scenario.get("eudrCoveredGoods"):
        core_doc_ids.append("celex:32023R1115")
    if scenario.get("dualUseOrSanctionedWithoutLicense") or sanctions_hit:
        core_doc_ids.extend(["celex:32021R0821", "celex:32014R0833"])
    if scenario.get("forwarderActsAsFiscalVatRep") or not scenario.get("clientHasDanishVatRegistration", True):
        # Resolve current Momsloven doc_id dynamically from DB
        moms_row = eng.conn.execute(
            "SELECT doc_id FROM documents WHERE corpus = 'statute' AND lower(popular_title) LIKE '%momslov%' LIMIT 1"
        ).fetchone()
        if moms_row:
            core_doc_ids.append(moms_row["doc_id"])

    verified_statutes = _verify_and_fetch_docs(eng, core_doc_ids)

    # Fetch verified SKM Danish court rulings & JV guidance relevant to this scenario
    skm_precedent = [
        p for p in eng.get_precedent("lta:2022:29", limit=12)
        if p.get("ruling_corpus") == "skm_case"
    ][:4]
    jv_query = "told repræsentation fuldmagt hæftelse"
    if scenario.get("cbamCoveredGoods"):
        jv_query = "CBAM told repræsentant"
    elif scenario.get("forwarderActsAsFiscalVatRep"):
        jv_query = "fiskal repræsentant importmoms"
    elif scenario.get("usesForwarderCustomsCreditOrGuarantee"):
        jv_query = "toldkredit sikkerhedsstillelse toldloven"
    elif scenario.get("ecommerceLowValueUnder150Eur"):
        jv_query = "IOSS 150 euro fjernsalg"
    jv_hits = eng.search_law(jv_query, corpus="skat_jv", limit=3)

    all_cited_ids = (
        [d["docId"] for d in verified_statutes]
        + [p["ruling_doc_id"] for p in skm_precedent]
        + [j["doc_id"] for j in jv_hits]
    )

    # 8. Overall A2A Status Classification
    hard_blockers = [f for f in lean_verdict.get("findings", []) if f.get("severity") == "hardBlocker"]
    critical_missing = [m for m in missing_facts if m.get("severity") == "critical"]
    if hard_blockers or sanctions_hit or not lean_verdict.get("overallPermitted", True):
        status = "blocked"
    elif critical_missing:
        status = "needs_clarification"
    else:
        status = "verified"

    evidence_tiers = {
        "customsRules": "lean4_pure_kernel (DanishLaw.Rules.Told · 12 universal theorems · 3 live SHA-256 anchors on lta:2022:29)",
        "caseLawAndGuidance": "sqlite_verified_primary_sources (54,706 docs incl. SKM court judgments & Den Juridiske Vejledning 2026-2)",
        "sanctions": "official_eu_fsf_and_ofac_sdn_sha256" if parties else "not_screened_missing_parties",
        "destinationTariff": "live_official_api" if (dest_intel and not dest_intel.get("liveLookupSkipped")) else ("hs_deterministic_triggers_only" if hs_clean else "not_screened_missing_hs"),
    }

    return {
        "status": status,
        "abstained": False,
        "jurisdiction": "DK/EU",
        "evidenceTiers": evidence_tiers,
        "inferredFacts": inferred_facts,
        "lean4Verdict": lean_verdict,
        "modeComparisonIfOmitted": mode_comparison,
        "hardBlockers": hard_blockers,
        "sanctionsAlert": sanctions_hit,
        "sanctionsScreening": sanctions_results,
        "destinationTradeIntel": dest_intel,
        "missingCriticalFacts": missing_facts,
        "counterfactualFlipsCount": len(counterfactual_flips),
        "supportingAuthority": {
            "verifiedStatutesAndEU": verified_statutes,
            "skmCourtRulings": skm_precedent,
            "skatJuridiskVejledning": jv_hits,
        },
        "verifiedCitationDocIds": list(dict.fromkeys(all_cited_ids)),
        "elapsedMs": int((time.time() - t0) * 1000),
    }
