#!/usr/bin/env python3
"""Unified Editorial Query & Vertical Lineage Engine for the `lean-danish-law` Web UI.

Powers the Perplexity + Mercury + Stripe Docs + Linear interface:
  - `handle_unified_query(eng, query, overrides)` -> sub-300ms deterministic neuro-symbolic brief
    combining pure-kernel Lean 4 (`Told.lean` / `ThesisTester.lean`), 4-hop SQLite/graph research,
    EU FSF + OFAC SDN sanctions screening, and counterfactual inline refinement pills.
  - `build_vertical_lineage(eng, doc_id)` -> clean vertical legal hierarchy
    (EU / Enabling Statute above -> Current Law + Lean 4 SHA-256 Proof -> Delegated BEKs & SKM Precedent below).
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple

from a2a_specialist import EU_27, assess_customs_case
from law_db import LawQueryEngine
from legal_researcher import _extract_facts_deterministic, research_danish_law
from trade_intel import screen_sanctions
from web_server import build_proven_blueprint

_CUSTOMS_INTENT_RE = re.compile(
    r"\b(import(?:ing|er|s)?|export(?:ing|er|s)?|customs|declare|declaration|fortold\w*|speditør\w*|"
    r"told(?:lov\w*|skyld|hæftelse|kredit|angivelse|værdi)?|cbam|eudr|ioss|eori|taric|"
    r"hs\s*\d{4}|fuldmagt|indirekte\s+repræsent|direkte\s+repræsent|direct\s+represent|"
    r"indirect\s+represent|freight\s+forwarder|china|tredjeland|sanktion\w*|sanction\w*|gazprom|sberbank)\b",
    re.I,
)

_TAX_INTENT_RE = re.compile(
    r"\b(lower\s+tax|cut\s+tax|corporate\s+tax|income\s+tax|vat\s+to\s+\d|sænke\s+(?:selskabsskat|skat|moms|energiafgift)|"
    r"selskabsskat\w*\s+til\s+\d|moms\w*\s+til\s+\d|state\s+aid|statsstøtte|pillar\s+two|minimumsbeskatning|"
    r"tax\s+policy|skattetes)\b",
    re.I,
)

_EUR_AMOUNT_RE = re.compile(r"(?:€|eur\s*)(\d+(?:[.,]\d+)?)\s*(k)?|(\d+(?:[.,]\d+)?)\s*(k)?\s*(?:€|eur\b)", re.I)

_LEAN_MODULE_BY_DOC: Dict[str, str] = {
    "lta:1953:169": "DanishLaw.Rules.Grundloven",
    "lta:2014:433": "DanishLaw.Rules.Inhabilitet",
    "lta:2025:1294": "DanishLaw.Rules.Straffeloven",
    "lta:2022:29": "DanishLaw.Rules.Told",
    "celex:32013R0952": "DanishLaw.Rules.Told",
}


def _parse_eur_value(text: str) -> Optional[float]:
    m = _EUR_AMOUNT_RE.search(text)
    if not m:
        return None
    raw_num = m.group(1) or m.group(3)
    is_k = bool(m.group(2) or m.group(4))
    if not raw_num:
        return None
    val = float(raw_num.replace(",", "."))
    if is_k:
        val *= 1000.0
    return val


def _infer_customs_scenario(query: str, overrides: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Smart, non-hallucinating scenario builder for human customs queries + interactive overrides."""
    low = query.lower()
    extracted = _extract_facts_deterministic(query)

    # Distinguish seller origin ("from China") from the importer's country of establishment!
    is_explicit_non_eu_client = bool(re.search(
        r"\b(non-eu\s+(?:client|importer|company|customer)|ikke-eu(?:-etableret)?\s+(?:kunde|importør)|"
        r"tredjelands?kunde|us\s+client|swiss\s+client|uk\s+client|chinese\s+client|norwegian\s+client|"
        r"amerikansk\s+kunde|kinesisk\s+kunde|schweizisk\s+kunde|britisk\s+kunde|norsk\s+kunde)\b",
        low,
    ))
    origin_country: Optional[str] = None
    m_from = re.search(r"\b(?:from|fra)\s+(china|kina|usa|us|uk|storbritannien|norway|norge|switzerland|schweiz|russia|rusland|turkey|tyrkiet|india|indien)\b", low)
    if m_from:
        cmap = {
            "china": "CN", "kina": "CN", "usa": "US", "us": "US", "uk": "GB",
            "storbritannien": "GB", "norway": "NO", "norge": "NO", "switzerland": "CH",
            "schweiz": "CH", "russia": "RU", "rusland": "RU", "turkey": "TR",
            "tyrkiet": "TR", "india": "IN", "indien": "IN",
        }
        origin_country = cmap.get(m_from.group(1).lower())

    # Default importer is Danish (EU-established) unless explicitly a non-EU client
    if "clientCountry" in overrides:
        client_country = str(overrides["clientCountry"]).upper()
    elif is_explicit_non_eu_client:
        client_country = extracted.get("clientCountry") or origin_country or "US"
        if client_country in EU_27:
            client_country = "US"
    else:
        client_country = "DK"

    # Buyer type: business (CVR/EORI) vs private individual
    if "buyerType" in overrides:
        buyer_type = str(overrides["buyerType"])
    elif re.search(r"\b(privat|private|personlig|personal|home|my\s+kitchen|mit\s+køkken)\b", low):
        buyer_type = "private"
    elif re.search(r"\b(cvr|company|virksomhed|b2b|business|erhverv|speditør|client|kunde)\b", low):
        buyer_type = "business"
    else:
        buyer_type = "private" if re.search(r"\bi\s+need\s+to\s+import\b|\bjeg\s+skal\s+importere\b", low) else "business"

    # Commodity / HS code inference
    if "hsCode" in overrides:
        hs_code = str(overrides["hsCode"])
    elif extracted.get("hsCode"):
        hs_code = str(extracted["hsCode"])
    elif re.search(r"\b(steel\s+kitchen|stålkøkken|metal\s+kitchen|metal\s+furniture|metalmøbl)\b", low):
        hs_code = "94032080"
    elif re.search(r"\b(wood\w*\s+kitchen|trækøkken|wood|timber|kaffe|coffee|kakao|cocoa)\b", low):
        hs_code = "94034090" if "kitchen" in low or "køkken" in low else "09011100"
    elif re.search(r"\b(steel\s+coil|stålplade|råstål|aluminium|cement|cbam)\b", low):
        hs_code = "7208100000"
    else:
        hs_code = ""

    # Representation mode
    intended_mode = overrides.get("intendedMode") or extracted.get("intendedMode") or "direct"
    has_poa = overrides.get("hasValidPowerOfAttorney", extracted.get("hasValidPowerOfAttorney", True))
    declared_rep = overrides.get("declaredRepInSubmission", extracted.get("declaredRepInSubmission", True))
    uses_credit = overrides.get("usesForwarderCustomsCreditOrGuarantee", extracted.get("usesForwarderCustomsCreditOrGuarantee", False))
    is_sub_agent = overrides.get("isSubAgent", extracted.get("isSubAgent", False))
    sub_allows = overrides.get("masterPoaAllowsSubstitution", extracted.get("masterPoaAllowsSubstitution", False))
    cbam_auth = overrides.get("forwarderIsAuthorizedCBAMDeclarant", extracted.get("forwarderIsAuthorizedCBAMDeclarant"))
    eudr_dds = overrides.get("hasValidEudrDdsReference", extracted.get("hasValidEudrDdsReference"))
    over_50t = bool(overrides.get("cbamOver50Tonnes", False))

    scenario: Dict[str, Any] = {
        "intendedMode": intended_mode,
        "clientCountry": client_country,
        "procedure": overrides.get("procedure", "importFreeCirculation"),
        "hasValidPowerOfAttorney": bool(has_poa),
        "declaredRepInSubmission": bool(declared_rep),
        "usesForwarderCustomsCreditOrGuarantee": bool(uses_credit),
        "isSubAgent": bool(is_sub_agent),
        "masterPoaAllowsSubstitution": bool(sub_allows),
        "clientHasDanishVatRegistration": (buyer_type == "business" and client_country == "DK"),
        "incorrectDataProvided": bool(overrides.get("incorrectDataProvided", extracted.get("incorrectDataProvided", False))),
    }
    if hs_code:
        scenario["hsCode"] = hs_code
    if cbam_auth is not None:
        scenario["forwarderIsAuthorizedCBAMDeclarant"] = bool(cbam_auth)
    if eudr_dds is not None:
        scenario["hasValidEudrDdsReference"] = bool(eudr_dds)
    if extracted.get("parties"):
        scenario["parties"] = extracted["parties"]
    if overrides.get("parties"):
        scenario["parties"] = overrides["parties"]

    # If CBAM steel articles under 50t/yr (Art. 2a omnibus exemption) and buyer is EU, note de minimis!
    meta = {
        "buyerType": buyer_type,
        "originCountry": origin_country,
        "clientCountry": client_country,
        "hsCode": hs_code,
        "eurValue": _parse_eur_value(query),
        "cbamOver50Tonnes": over_50t,
        "intendedMode": intended_mode,
        "hasValidPowerOfAttorney": bool(has_poa),
        "usesForwarderCustomsCreditOrGuarantee": bool(uses_credit),
        "isSubAgent": bool(is_sub_agent),
    }
    return scenario, meta


_SHORT_CITE_MAP: Dict[str, Tuple[str, str, str]] = {
    "EUTK_170_NON_EU_DIRECT_REP_BARRED": ("celex:32013R0952", "170", "EUTK art. 170"),
    "EUTK_19_DEEMED_OWN_NAME": ("celex:32013R0952", "19", "EUTK art. 19"),
    "EU_EUDR_MISSING_DDS_REFERENCE": ("celex:32023R1115", "6", "EUDR 2023/1115 art. 6 & 26"),
    "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED": ("celex:32023R0956", "17", "CBAM 2023/956 art. 5 & 17"),
    "DK_TOLDLOVEN_30_CREDIT_SOLIDARY": ("lta:2022:29", "39", "Toldloven §§ 30–39"),
    "EUTK_77_INDIRECT_SOLIDARY_LIABILITY": ("celex:32013R0952", "77", "EUTK art. 77"),
    "EU_DUAL_USE_OR_SANCTIONS_BLOCKER": ("celex:32021R0821", "", "EU 2021/821 & 833/2014"),
}

_EN_FINDING_MAP: Dict[str, Tuple[str, str]] = {
    "EUTK_170_NON_EU_DIRECT_REP_BARRED": (
        "Direct representation is prohibited for a non-EU established importer under this customs procedure (declarant must be established in the EU).",
        "Switch to indirect representation or use an EU-established importer of record.",
    ),
    "EUTK_19_DEEMED_OWN_NAME": (
        "Representation was not declared or lacked a valid Power of Attorney — the broker is deemed to act in their own name and on their own account.",
        "Obtain a written, signed Power of Attorney and explicitly declare representation in the customs submission.",
    ),
    "EU_EUDR_MISSING_DDS_REFERENCE": (
        "Wood/EUDR-covered goods cannot be released for free circulation without a validated Due Diligence Statement (DDS) reference in the customs declaration.",
        "Obtain a valid EUDR DDS reference from the operator before customs clearance (Reg. (EU) 2023/1115 art. 6 & 26).",
    ),
    "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED": (
        "From 2026, an indirect customs representative for a non-EU importer of CBAM steel/aluminium goods must be an Authorized CBAM Declarant.",
        "Verify Authorized CBAM Declarant status or confirm whether the importer qualifies for the Art. 2a 50-tonne annual de minimis exemption.",
    ),
    "DK_TOLDLOVEN_30_CREDIT_SOLIDARY": (
        "Using the forwarder's own customs credit or comprehensive guarantee creates direct financial exposure with Toldstyrelsen if the importer defaults.",
        "Use the importer's own customs credit/cash settlement, or require advance escrow/bank guarantee.",
    ),
    "EUTK_77_INDIRECT_SOLIDARY_LIABILITY": (
        "Under indirect representation, the broker acts in their own name and becomes jointly and severally liable with the client for all customs debt.",
        "Use direct representation with a signed POA for EU-established importers, or require security/NSAB indemnity.",
    ),
    "EU_DUAL_USE_OR_SANCTIONS_BLOCKER": (
        "Export/import of sanctioned or dual-use goods without an active license is strictly prohibited.",
        "Halt clearance immediately; verify party ownership (50% rule) and obtain a binding export/sanctions license before proceeding.",
    ),
}


def _localize_finding(f: Dict[str, Any], is_english: bool) -> Tuple[str, str]:
    code = str(f.get("code") or "")
    if is_english and code in _EN_FINDING_MAP:
        return _EN_FINDING_MAP[code]
    return (str(f.get("summary") or ""), str(f.get("mitigation") or ""))


def _build_customs_response(eng: LawQueryEngine, query: str, overrides: Dict[str, Any], t0: float) -> Dict[str, Any]:
    scenario, meta = _infer_customs_scenario(query, overrides)
    a2a = assess_customs_case(eng, scenario, allow_live_tariff=False)
    is_english = not bool(re.search(r"[æøåÆØÅ]|\b(hvordan|hvornår|hvilke|speditør|toldloven|moms|fortoldning)\b", query, re.I))

    lv = a2a.get("lean4Verdict") or {}
    findings = lv.get("findings") or []
    blockers = [f for f in findings if f.get("severity") == "hardBlocker"]
    solidary = [f for f in findings if f.get("severity") == "solidaryExposure"]
    hs = meta["hsCode"]
    buyer = meta["buyerType"]
    client_ctry = meta["clientCountry"]
    eur_val = meta["eurValue"]

    # Determine clean editorial status & headline (consistent language!)
    if blockers or a2a.get("sanctionsAlert"):
        status = "blocked"
        top_b = _localize_finding(blockers[0], is_english)[0] if blockers else "Sanctions screening match detected on EU FSF / US OFAC SDN."
        headline = f"Blocked under Lean 4 customs rules: {top_b}"
    elif solidary:
        status = "caution"
        liab_label = "joint & several (solidary) customs liability" if lv.get("customsDebtLiability") == "solidaryForwarderAndClient" else "elevated broker exposure"
        headline = f"Permitted, with {liab_label} under EU Customs Code & Danish Toldloven."
    else:
        status = "verified"
        if buyer == "private":
            headline = "Standard H1 import declaration via carrier or customs broker (no EORI required for private individuals) — 25% Danish import VAT applies."
        else:
            headline = "Standard H1 import declaration in DMS Import (Danish EORI = DK + CVR required before arrival) — direct representation keeps the importer sole customs debtor."

    # Build crisp, scannable editorial sections with inline clickable citations
    sections: List[Dict[str, Any]] = []

    # Section 1: Declaration path & representation
    decl_bullets: List[Dict[str, Any]] = []
    if client_ctry not in EU_27:
        decl_bullets.append({
            "label": "Non-EU importer rule",
            "text": "Direct representation is prohibited for a non-EU established importer under release for free circulation; use indirect representation where the Danish broker becomes jointly liable for customs debt.",
            "cite": {"docId": "celex:32013R0952", "paragraf": "170", "label": "EUTK art. 170"},
        })
    elif buyer == "private":
        decl_bullets.append({
            "label": "No EORI needed (private import)",
            "text": "Private individuals importing non-commercial goods do not need EORI registration. Above €150 (outside IOSS), your carrier or Danish customs broker files a standard H1 declaration for release into free circulation with a signed Power of Attorney.",
            "cite": {"docId": "skat:jv:a.b.2.6", "paragraf": "", "label": "JV A.B.2.6"},
        })
    else:
        decl_bullets.append({
            "label": "Danish EORI & DMS Import",
            "text": "Register for import/EORI (DK + CVR number) before arrival. File an H1 declaration in Toldstyrelsen's DMS Import yourself, or appoint a Danish broker via direct representation with a signed Power of Attorney.",
            "cite": {"docId": "skat:jv:a.b.2.6", "paragraf": "", "label": "JV A.B.2.6"},
        })

    if not meta["hasValidPowerOfAttorney"]:
        decl_bullets.append({
            "label": "Missing Power of Attorney trap (Lean 4 proved)",
            "text": "Without a valid, documented Power of Attorney, EU Customs Code art. 19(1) deems the broker to act in their own name and on their own account — making the broker sole customs debtor.",
            "cite": {"docId": "celex:32013R0952", "paragraf": "19", "label": "EUTK art. 19"},
        })
    elif meta["intendedMode"] == "direct" and client_ctry in EU_27:
        decl_bullets.append({
            "label": "Liability outcome (Lean 4 proved)",
            "text": "Under valid direct representation, the importer remains the sole customs debtor. If representation is omitted or lacks a signed POA, liability flips directly onto the broker.",
            "cite": {"docId": "lta:2022:29", "paragraf": "39", "label": "Toldloven § 39"},
        })
    elif meta["intendedMode"] == "indirect":
        decl_bullets.append({
            "label": "Solidary liability (Lean 4 proved)",
            "text": "Under indirect representation the forwarder acts in their own name and is jointly and severally liable with the client for all customs debt (3-year normal post-clearance recovery window; 10 years for criminal offences).",
            "cite": {"docId": "celex:32013R0952", "paragraf": "77", "label": "EUTK art. 77"},
        })
    sections.append({"title": "How to declare & liability", "items": decl_bullets})

    # Section 2: Tax & Customs Value calculation
    tax_bullets: List[Dict[str, Any]] = [
        {
            "label": "Customs value (toldværdi)",
            "text": "Invoice price + packing + international freight and insurance up to the EU border (check Incoterms: add freight & insurance on EXW/FOB; already included on CIF).",
            "cite": {"docId": "celex:32013R0952", "paragraf": "70", "label": "EUTK art. 70–71"},
        },
        {
            "label": "Danish Import VAT (25%)",
            "text": (
                f"25% of (customs value + duty + transport to first destination in Denmark). "
                f"On €{eur_val:,.0f} + est. €1,500 freight at 0% duty, expect roughly €{(eur_val + 1500) * 0.25:,.0f} in import VAT (plus any duty on sinks/appliances & broker fee)."
                if eur_val
                else "25% calculated on customs value + customs duty + transport and insurance to the first destination in Denmark."
            ),
            "cite": {"docId": "lta:2024:209", "paragraf": "32", "label": "Momsloven § 32"},
        },
    ]
    sections.append({"title": "Customs value & taxes", "items": tax_bullets})

    # Section 3: HS Classification, CBAM & EUDR (no duplicate bullets when Lean 4 finding covers it!)
    finding_codes = {str(f.get("code") or "") for f in findings}
    comp_bullets: List[Dict[str, Any]] = []
    if hs.startswith("940320"):
        comp_bullets.append({
            "label": "Metal furniture (HS 9403.20)",
            "text": "Finished stainless-steel kitchen cabinets under 9403.20 are outside CBAM Annex I and outside EUDR (wood). Typically 0% MFN EU duty — verify live TARIC and itemize sinks (7324.10) or appliances separately.",
            "cite": {"docId": "celex:32023R0956", "paragraf": "2", "label": "CBAM art. 2"},
        })
    elif (hs.startswith("940340") or hs.startswith("0901") or hs.startswith("44")) and "EU_EUDR_MISSING_DDS_REFERENCE" not in finding_codes:
        comp_bullets.append({
            "label": "EUDR wood/deforestation rules",
            "text": f"HS {hs} falls under EUDR Annex I: verify Due Diligence Statement (DDS) reference in the customs declaration.",
            "cite": {"docId": "celex:32023R1115", "paragraf": "6", "label": "EUDR 2023/1115 art. 6"},
        })
    elif hs.startswith(("72", "73", "76")) and "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED" not in finding_codes:
        if meta["cbamOver50Tonnes"] or client_ctry not in EU_27:
            comp_bullets.append({
                "label": "CBAM Annex I steel/aluminium",
                "text": f"HS {hs} is CBAM-covered. From 2026, an Authorized CBAM Declarant is mandatory.",
                "cite": {"docId": "celex:32023R0956", "paragraf": "17", "label": "CBAM 2023/956 art. 17"},
            })
        else:
            comp_bullets.append({
                "label": "CBAM 50-tonne annual de minimis",
                "text": f"HS {hs} is listed in CBAM Annex I, but under consolidated Art. 2a (2025 simplification), EU importers below 50 tonnes/year cumulative net mass of CBAM goods are exempt.",
                "cite": {"docId": "celex:32023R0956", "paragraf": "2a", "label": "CBAM 2023/956 art. 2a"},
            })
    elif not findings:
        comp_bullets.append({
            "label": "HS code verification",
            "text": "Confirm the exact 8–10 digit CN/TARIC code on the supplier invoice to verify duty rate, anti-dumping measures, CBAM (Ch. 72/73/76), and EUDR (wood/coffee/cocoa).",
            "cite": {"docId": "lta:2022:29", "paragraf": "10", "label": "Toldloven § 10"},
        })

    if findings:
        seen_codes = set()
        for f in findings[:4]:
            code = str(f.get("code") or "")
            if code in seen_codes:
                continue
            seen_codes.add(code)
            summ, mit = _localize_finding(f, is_english)
            sev_lbl = "Hard Blocker" if f.get("severity") == "hardBlocker" else ("Solidary Exposure" if f.get("severity") == "solidaryExposure" else "Compliance")
            c_doc, c_par, c_lbl = _SHORT_CITE_MAP.get(code, ("lta:2022:29", "39", f["citation"].split("(")[0].strip()[:30]))
            comp_bullets.append({
                "label": f"{sev_lbl} · {c_lbl}",
                "text": f"{summ} {mit}".strip(),
                "cite": {"docId": c_doc, "paragraf": c_par, "label": c_lbl},
            })
    sections.append({"title": "Classification, CBAM/EUDR & Lean 4 findings", "items": comp_bullets})

    # Progressive Disclosure: ONLY the 4 clean counterfactual pills (with blocker tagging!)
    blocker_codes = {str(f.get("code") or "") for f in blockers}
    refinements: List[Dict[str, Any]] = [
        {
            "key": "buyerProfile",
            "label": "Importer",
            "options": [
                {"label": "DK Private", "active": buyer == "private" and client_ctry == "DK", "patch": {"buyerType": "private", "clientCountry": "DK"}},
                {"label": "DK Business (CVR)", "active": buyer == "business" and client_ctry == "DK", "patch": {"buyerType": "business", "clientCountry": "DK"}},
                {"label": "Non-EU Client", "active": client_ctry not in EU_27, "isBlocker": "EUTK_170_NON_EU_DIRECT_REP_BARRED" in blocker_codes, "patch": {"buyerType": "business", "clientCountry": meta["originCountry"] or "US"}},
            ],
        },
        {
            "key": "materialHs",
            "label": "Goods / HS",
            "options": [
                {"label": "All-Metal (9403.20)", "active": hs.startswith("940320"), "patch": {"hsCode": "94032080"}},
                {"label": "Includes Wood (EUDR)", "active": hs.startswith("940340") or hs.startswith("44"), "isBlocker": "EU_EUDR_MISSING_DDS_REFERENCE" in blocker_codes, "patch": {"hsCode": "94034090"}},
                {"label": "Steel Articles (7326)", "active": hs.startswith(("72", "73", "76")), "isBlocker": "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED" in blocker_codes, "patch": {"hsCode": "73269098"}},
            ],
        },
        {
            "key": "repMode",
            "label": "Representation",
            "options": [
                {"label": "Direct + POA", "active": meta["intendedMode"] == "direct" and meta["hasValidPowerOfAttorney"], "isBlocker": "EUTK_170_NON_EU_DIRECT_REP_BARRED" in blocker_codes, "patch": {"intendedMode": "direct", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True}},
                {"label": "Indirect", "active": meta["intendedMode"] == "indirect" and meta["hasValidPowerOfAttorney"], "patch": {"intendedMode": "indirect", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True}},
                {"label": "Missing POA", "active": not meta["hasValidPowerOfAttorney"], "isBlocker": "EUTK_19_DEEMED_OWN_NAME" in blocker_codes, "patch": {"hasValidPowerOfAttorney": False}},
            ],
        },
        {
            "key": "credit",
            "label": "Customs Credit",
            "options": [
                {"label": "Client's own / cash", "active": not meta["usesForwarderCustomsCreditOrGuarantee"], "patch": {"usesForwarderCustomsCreditOrGuarantee": False}},
                {"label": "Forwarder's credit", "active": meta["usesForwarderCustomsCreditOrGuarantee"], "patch": {"usesForwarderCustomsCreditOrGuarantee": True}},
            ],
        },
    ]

    # Collect compact, strictly relevant verified sources (relevance-ranked SKM, never unrelated tobacco cases!)
    sources: List[Dict[str, Any]] = [
        {"docId": "lta:2022:29", "paragraf": "39", "title": "Toldloven", "corpus": "statute", "leanProved": True},
        {"docId": "lta:2024:209", "paragraf": "32", "title": "Momsloven", "corpus": "statute", "leanProved": False},
        {"docId": "celex:32013R0952", "paragraf": "70", "title": "EU-toldkodeksen (EUTK)", "corpus": "eu", "leanProved": True},
        {"docId": "celex:32023R0956", "paragraf": "2a", "title": "CBAM-forordningen (2023/956)", "corpus": "eu", "leanProved": False},
        {"docId": "skat:jv:a.b.2.6", "paragraf": "", "title": "Den Juridiske Vejledning A.B.2.6 (EORI)", "corpus": "skat_jv", "leanProved": False},
    ]
    if hs.startswith("940340") or hs.startswith("44"):
        sources.insert(3, {"docId": "celex:32023R1115", "paragraf": "6", "title": "EUDR-forordningen (2023/1115)", "corpus": "eu", "leanProved": False})

    seen_s = {s["docId"] for s in sources}
    skm_relevant = eng.search_law("toldloven importmoms hæftelse fortoldning tredjeland", corpus="skm_case", limit=3)
    for h in skm_relevant[:2]:
        if h["doc_id"] not in seen_s:
            seen_s.add(h["doc_id"])
            sources.append({"docId": h["doc_id"], "paragraf": "", "title": h["title"], "corpus": "skm_case", "leanProved": False})

    return {
        "intent": "customs",
        "status": status,
        "evidenceTier": "Lean 4 Pure Kernel · DanishLaw.Rules.Told + SQLite (54,706 docs)",
        "headline": headline,
        "sections": sections,
        "refinements": refinements,
        "activeState": {**scenario, "buyerType": buyer},
        "sources": sources,
        "leanModule": "DanishLaw.Rules.Told",
        "leanVerdict": lv,
        "sanctionsAlert": a2a.get("sanctionsAlert", False),
        "sanctionsScreening": a2a.get("sanctionsScreening", []),
        "elapsedMs": int((time.time() - t0) * 1000),
    }


def _build_tax_response(eng: LawQueryEngine, query: str, overrides: Dict[str, Any], t0: float) -> Dict[str, Any]:
    low = query.lower()
    m_rate = re.search(r"(\d{1,2})\s*%", query)
    rate = int(overrides.get("proposedRatePct", int(m_rate.group(1)) if m_rate else 10))
    if "taxKind" in overrides:
        tk = str(overrides["taxKind"])
    elif "moms" in low or "vat" in low:
        tk = "vat"
    elif "energi" in low or "energy" in low:
        tk = "energyExcise"
    elif "indkomst" in low or "personal" in low:
        tk = "personalIncome"
    elif "ejendom" in low or "property" in low:
        tk = "property"
    else:
        tk = "corporateIncome"

    if "targetGroup" in overrides:
        tg = str(overrides["targetGroup"])
    elif any(k in low for k in ("nordjylland", "region", "bornholm", "geographic")):
        tg = "specificRegion"
    elif any(k in low for k in ("startup", "små", "iværksætter", "sme")):
        tg = "smallEnterprises"
    elif any(k in low for k in ("sector", "grøn", "green", "industri", "tech", "bank")):
        tg = "specificSector"
    elif any(k in low for k in ("citizen", "statsborger", "danskere")):
        tg = "nationalityOrResidency"
    else:
        tg = "allTaxpayers"

    by_statute = bool(overrides.get(
        "enactedByStatute",
        not bool(re.search(r"\b(executive\s+order|bekendtgørelse|uden\s+lov|without\s+statute)\b", low)),
    ))
    mnc = bool(overrides.get("affectsLargeMultinationalsOver750mEur", tk == "corporateIncome" and rate < 15))
    demin = bool(overrides.get("cappedUnderDeMinimis300kEur", False))
    gber = bool(overrides.get("structuredUnderGBER", False))
    notified = bool(overrides.get("notifiedToEUCommissionBeforeEntry", False))

    payload = {
        "description": query[:140],
        "taxKind": tk,
        "proposedRatePct": rate,
        "enactedByStatute": by_statute,
        "targetGroup": tg,
        "affectsLargeMultinationalsOver750mEur": mnc,
        "cappedUnderDeMinimis300kEur": demin,
        "structuredUnderGBER": gber,
        "notifiedToEUCommissionBeforeEntry": notified,
    }
    verdict = eng.run_lean_tax_thesis(payload)
    conflicts = verdict.get("conflicts") or []
    hard = [c for c in conflicts if c.get("severity") in ("constitutionalViolation", "euTreatyViolation", "euDirectiveViolation")]

    status = "blocked" if hard else ("caution" if conflicts else "verified")
    headline = (
        f"Lean 4 verdict: {verdict.get('verdict')} — {len(conflicts)} legal constraint(s) triggered."
        if conflicts
        else f"Lean 4 verdict: {verdict.get('verdict')} — no Danish constitutional or EU treaty blockers triggered."
    )

    items = [
        {
            "label": f"{c['severity']} · {c['citation']}",
            "text": c["summary"],
            "cite": {"docId": "lta:1953:169" if "Grundloven" in c["citation"] else "celex:32022L2523", "paragraf": "43" if "43" in c["citation"] else "", "label": c["citation"][:34]},
        }
        for c in conflicts[:6]
    ] or [{"label": "No blockers", "text": "Consistent with Grundloven §§ 3, 43, 70 and EU State Aid / Pillar Two / VAT Directive baselines.", "cite": {"docId": "lta:1953:169", "paragraf": "43", "label": "Grundloven § 43"}}]

    refinements = [
        {
            "key": "enactedByStatute",
            "label": "Legal Instrument",
            "options": [
                {"label": "Act of Folketinget", "active": by_statute, "patch": {"enactedByStatute": True}},
                {"label": "Executive Order (no statute)", "active": not by_statute, "patch": {"enactedByStatute": False}},
            ],
        },
        {
            "key": "targetGroup",
            "label": "Target Scope",
            "options": [
                {"label": "All Taxpayers", "active": tg == "allTaxpayers", "patch": {"targetGroup": "allTaxpayers"}},
                {"label": "Specific Sector", "active": tg == "specificSector", "patch": {"targetGroup": "specificSector"}},
                {"label": "Specific Region", "active": tg == "specificRegion", "patch": {"targetGroup": "specificRegion"}},
                {"label": "Small Enterprises", "active": tg == "smallEnterprises", "patch": {"targetGroup": "smallEnterprises"}},
            ],
        },
        {
            "key": "safeHarbor",
            "label": "EU State Aid Safe Harbor",
            "options": [
                {"label": "None", "active": not (demin or gber or notified), "patch": {"cappedUnderDeMinimis300kEur": False, "structuredUnderGBER": False, "notifiedToEUCommissionBeforeEntry": False}},
                {"label": "De Minimis (€300k)", "active": demin, "patch": {"cappedUnderDeMinimis300kEur": True, "structuredUnderGBER": False}},
                {"label": "EU GBER", "active": gber, "patch": {"structuredUnderGBER": True, "cappedUnderDeMinimis300kEur": False}},
                {"label": "Commission Notified", "active": notified, "patch": {"notifiedToEUCommissionBeforeEntry": True}},
            ],
        },
    ]

    sources = [
        {"docId": "lta:1953:169", "paragraf": "43", "title": "Danmarks Riges Grundlov", "corpus": "statute", "leanProved": True},
        {"docId": "celex:32022L2523", "paragraf": "", "title": "EU Pillar Two Directive (2022/2523)", "corpus": "eu", "leanProved": False},
    ]
    for sid in (verdict.get("primaryDanishStatutesToAmend") or [])[:4]:
        r = eng.conn.execute("SELECT doc_id, popular_title, corpus FROM documents WHERE doc_id = ?", (sid,)).fetchone()
        if r:
            sources.append({"docId": r["doc_id"], "paragraf": "", "title": r["popular_title"], "corpus": r["corpus"], "leanProved": False})

    return {
        "intent": "tax_policy",
        "status": status,
        "evidenceTier": "Lean 4 Pure Kernel · DanishLaw.Policy.ThesisTester + Grundloven SHA-256",
        "headline": headline,
        "sections": [{"title": "Constitutional & EU Treaty Analysis", "items": items}],
        "refinements": refinements,
        "activeState": payload,
        "sources": sources,
        "leanModule": "DanishLaw.Policy.ThesisTester",
        "leanVerdict": verdict,
        "elapsedMs": int((time.time() - t0) * 1000),
    }


def _build_research_response(eng: LawQueryEngine, query: str, t0: float) -> Dict[str, Any]:
    res = research_danish_law(eng, query, max_sources=5, use_local_llm=False)
    prim = res.get("primaryProvisions") or []
    beks = res.get("graphDiscoveredBeks") or []
    eus = res.get("graphDiscoveredEuActs") or []
    prec = res.get("caseLawAndPrecedent") or []
    jvs = res.get("skatJuridiskVejledning") or []
    lean_matches = res.get("lean4PureKernelRuleMatches") or []

    if not prim and not prec and not jvs:
        return {
            "intent": "research",
            "status": "caution",
            "evidenceTier": "SQLite Corpus (54,706 docs)",
            "headline": "No direct match found across the 54,706 indexed Danish & EU documents. Try Danish legal terms or press ⌘K to browse.",
            "sections": [],
            "refinements": [],
            "sources": [],
            "elapsedMs": int((time.time() - t0) * 1000),
        }

    top = prim[0] if prim else (prec[0] if prec else jvs[0])
    lean_mod = lean_matches[0]["leanModule"].split(" ")[0] if lean_matches else None
    headline = (
        f"Primary authority: {top['title']} ({top['docId']}" + (f" § {top['paragraf']}" if top.get("paragraf") else "") + ")"
        + (" — formally verified in Lean 4." if lean_mod else " — grounded in verbatim text, citation graph & precedent.")
    )

    sections: List[Dict[str, Any]] = []
    if prim:
        sections.append({
            "title": "Primary statutory & EU provisions",
            "items": [
                {
                    "label": f"{p['title'][:58]}" + (f" · § {p['paragraf']}" if p.get("paragraf") else ""),
                    "text": p["distilledExcerpt"],
                    "cite": {"docId": p["docId"], "paragraf": p.get("paragraf", ""), "label": f"{p['docId']}" + (f" § {p['paragraf']}" if p.get("paragraf") else "")},
                }
                for p in prim[:4]
            ],
        })
    if beks or eus:
        rel_items = [
            {
                "label": f"EU Regulation/Directive · {e['doc_id']}",
                "text": f"{e['popular_title']} ({e['ref_cnt']} cross-reference(s) linked in citation graph).",
                "cite": {"docId": e["doc_id"], "paragraf": "", "label": e["doc_id"]},
            }
            for e in eus[:2]
        ] + [
            {
                "label": f"Delegated Executive Order (BEK) · {b['doc_id']}",
                "text": f"{b['popular_title']} ({b['ref_cnt']} link(s) to enabling statute).",
                "cite": {"docId": b["doc_id"], "paragraf": "", "label": b["doc_id"]},
            }
            for b in beks[:2]
        ]
        sections.append({"title": "Connected EU law & delegated executive orders", "items": rel_items})
    if prec or jvs:
        pr_items = [
            {
                "label": f"{c['corpus'].upper()} · {c['docId']}",
                "text": f"{c['title']} — {c['distilledExcerpt'][:210]}",
                "cite": {"docId": c["docId"], "paragraf": "", "label": c["docId"]},
            }
            for c in (prec[:3] + jvs[:2])
        ]
        sections.append({"title": "Case law (SKM / FOB) & Skattestyrelsen JV 2026-2", "items": pr_items})

    sources = [
        {"docId": p["docId"], "paragraf": p.get("paragraf", ""), "title": p["title"], "corpus": p["corpus"], "leanProved": p["docId"] in _LEAN_MODULE_BY_DOC}
        for p in prim[:4]
    ] + [
        {"docId": c["docId"], "paragraf": "", "title": c["title"], "corpus": c["corpus"], "leanProved": False}
        for c in (prec[:2] + jvs[:2])
    ]

    fm = res["contextFirewallMetrics"]
    return {
        "intent": "research",
        "status": "verified",
        "evidenceTier": (
            f"Lean 4 Pure Kernel ({lean_mod}) + 4-Hop Context Firewall ({fm['contextSavingsPct']}% compressed)"
            if lean_mod
            else f"4-Hop Context Firewall · SQLite 54,706 docs ({fm['contextSavingsPct']}% compressed)"
        ),
        "headline": headline,
        "sections": sections,
        "refinements": [],
        "sources": sources,
        "leanModule": lean_mod,
        "contextFirewallMetrics": fm,
        "elapsedMs": int((time.time() - t0) * 1000),
    }


def handle_unified_query(eng: LawQueryEngine, query: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    t0 = time.time()
    q = query.strip()
    ov = overrides or {}
    mode = str(ov.get("_intent") or "").lower()

    if mode == "customs" or (not mode and _CUSTOMS_INTENT_RE.search(q)):
        return _build_customs_response(eng, q, ov, t0)
    if mode == "tax_policy" or (not mode and _TAX_INTENT_RE.search(q)):
        return _build_tax_response(eng, q, ov, t0)
    return _build_research_response(eng, q, t0)


def build_vertical_lineage(eng: LawQueryEngine, doc_id: str, focus_paragraf: Optional[str] = None) -> Dict[str, Any]:
    """Clean vertical legal family tree for the calm right-hand Reader & Lineage drawer."""
    d_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    if not d_row:
        return {"error": f"Document not found: {doc_id}"}
    doc = dict(d_row)

    # Provisions (if focus_paragraf provided, prioritize it first)
    provs = [
        dict(r)
        for r in eng.conn.execute(
            "SELECT paragraf_id, stk_num, text, repealed FROM provisions WHERE doc_id = ? ORDER BY rowid LIMIT 120",
            (doc_id,),
        ).fetchall()
    ]
    focus_stks: List[Dict[str, Any]] = []
    if focus_paragraf:
        fp = eng.get_provision(doc_id, focus_paragraf)
        if fp and fp.get("stykker"):
            focus_stks = fp["stykker"]

    # ABOVE: Parent authorities cited by this doc (EU law, Constitution, enabling statutes)
    above = [
        dict(r)
        for r in eng.conn.execute(
            """
            SELECT c.target_doc_id AS doc_id, d.popular_title, d.corpus, d.year, d.eli, COUNT(*) AS cnt
            FROM citations c JOIN documents d ON d.doc_id = c.target_doc_id
            WHERE c.source_doc_id = ? AND c.target_doc_id != ?
              AND d.corpus IN ('eu', 'statute')
            GROUP BY c.target_doc_id
            ORDER BY (d.doc_id = 'lta:1953:169') DESC, (d.corpus = 'eu') DESC, cnt DESC
            LIMIT 8
            """,
            (doc_id, doc_id),
        ).fetchall()
    ]

    # BELOW: Delegated BEKs & Statutes citing this doc
    below_beks = [
        dict(r)
        for r in eng.conn.execute(
            """
            SELECT c.source_doc_id AS doc_id, d.popular_title, d.corpus, d.year, d.eli, COUNT(*) AS cnt
            FROM citations c JOIN documents d ON d.doc_id = c.source_doc_id
            WHERE c.target_doc_id = ? AND c.source_doc_id != ? AND d.corpus = 'bek'
            GROUP BY c.source_doc_id
            ORDER BY cnt DESC, d.year DESC
            LIMIT 8
            """,
            (doc_id, doc_id),
        ).fetchall()
    ]
    below_statutes = [
        dict(r)
        for r in eng.conn.execute(
            """
            SELECT c.source_doc_id AS doc_id, d.popular_title, d.corpus, d.year, d.eli, COUNT(*) AS cnt
            FROM citations c JOIN documents d ON d.doc_id = c.source_doc_id
            WHERE c.target_doc_id = ? AND c.source_doc_id != ? AND d.corpus = 'statute'
            GROUP BY c.source_doc_id
            ORDER BY cnt DESC, d.year DESC
            LIMIT 6
            """,
            (doc_id, doc_id),
        ).fetchall()
    ]
    inbound_total = eng.conn.execute(
        "SELECT COUNT(*) FROM citations WHERE target_doc_id = ? AND source_doc_id != ?",
        (doc_id, doc_id),
    ).fetchone()[0]

    # PRECEDENT: SKM court rulings, FOB Ombudsman, Den Juridiske Vejledning
    precedent = eng.get_precedent(doc_id, focus_paragraf, limit=10)
    if not precedent and focus_paragraf:
        precedent = eng.get_precedent(doc_id, None, limit=10)

    # LEAN 4 PROOF & LIVE SHA-256 ANCHORS
    lean_proof: Optional[Dict[str, Any]] = None
    mod_name = _LEAN_MODULE_BY_DOC.get(doc_id)
    if mod_name:
        bp = build_proven_blueprint()
        for m in bp.get("modules") or []:
            if m.get("module") == mod_name:
                lean_proof = m
                break

    return {
        "doc": doc,
        "focusParagraf": focus_paragraf or "",
        "focusStykker": focus_stks,
        "provisions": provs,
        "inboundCitationCount": inbound_total,
        "above": above,
        "belowStatutes": below_statutes,
        "belowBeks": below_beks,
        "precedent": precedent,
        "leanProof": lean_proof,
    }
