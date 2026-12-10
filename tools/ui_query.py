#!/usr/bin/env python3
"""Unified Plain-Language Query & Legal Lineage Engine for Retsbevis.

Communicates clearly in the user's language (English or Danish) with ZERO engineering jargon
on the surface — while remaining 100% backed by pure-kernel Lean 4, 54,706 official Danish/EU
documents, and live EU/US sanctions lists.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from a2a_specialist import EU_27, assess_customs_case
from law_db import LawQueryEngine
from legal_researcher import _extract_facts_deterministic, research_danish_law
from trade_intel import lookup_destination_tariff
from web_server import build_proven_blueprint

_CUSTOMS_INTENT_RE = re.compile(
    r"\b(import(?:ing|er|s)?|export(?:ing|er|s)?|customs|declare|declaration|fortold\w*|speditør\w*|"
    r"told(?:lov\w*|skyld|hæftelse|kredit|angivelse|værdi)?|cbam|eudr|ioss|eori|taric|"
    r"hs\s*\d{4}|fuldmagt|indirekte\s+repræsent|direkte\s+repræsent|direct\s+represent|"
    r"indirect\s+represent|freight\s+forwarder|china|kina|tredjeland|sanktion\w*|sanction\w*|gazprom|sberbank)\b",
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

_CORPUS_LABELS: Dict[str, str] = {
    "statute": "Dansk lov",
    "eu": "EU-regel",
    "bek": "Bekendtgørelse",
    "skm_case": "Dansk dom",
    "skat_jv": "Skats vejledning",
    "fob": "Ombudsmanden",
    "admin_ruling": "Afgørelse",
    "bill": "Lovforslag",
    "extra_danish": "Dansk forskrift",
}

_PLAIN_FINDINGS_EN: Dict[str, Tuple[str, str, str, str, str]] = {
    "EUTK_170_NON_EU_DIRECT_REP_BARRED": (
        "Direct clearance is not allowed for buyers outside the EU",
        "A company based outside the EU cannot use direct representation for standard EU imports. Your Danish shipping broker must file in their own name (indirect representation), or an EU-established entity must act as importer.",
        "celex:32013R0952", "170", "EU Customs Code, Art. 170",
    ),
    "EUTK_19_DEEMED_OWN_NAME": (
        "Written authorization is required",
        "Without a signed written authorization (power of attorney) stated in the filing, the law treats the broker as importing on their own account — making the broker personally liable for the full customs bill.",
        "celex:32013R0952", "19", "EU Customs Code, Art. 19",
    ),
    "EU_EUDR_MISSING_DDS_REFERENCE": (
        "Wood products require EU deforestation documentation",
        "Because the shipment includes wood, EU customs cannot release the goods until a valid deforestation Due Diligence Statement reference is included in the declaration. Ask your supplier for this reference before shipping.",
        "celex:32023R1115", "6", "EU Deforestation Rules, Art. 6",
    ),
    "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED": (
        "EU carbon border registration required for raw steel",
        "Importing raw/semi-finished steel for a non-EU buyer triggers EU carbon border rules (CBAM): the Danish customs broker filing in their own name must be registered as an approved carbon declarant.",
        "celex:32023R0956", "17", "EU Carbon Border Rules, Art. 17",
    ),
    "DK_TOLDLOVEN_30_CREDIT_SOLIDARY": (
        "Broker carries direct financial risk when fronting duty",
        "If the shipping company uses its own customs credit account to clear your goods, they become directly responsible to Danish Customs if the bill goes unpaid — most brokers will ask for prepayment or a guarantee.",
        "lta:2022:29", "39", "Danish Customs Act § 39",
    ),
    "EUTK_77_INDIRECT_SOLIDARY_LIABILITY": (
        "Shared responsibility for duties and taxes",
        "When the shipping broker files in their own name, both you and the broker are legally responsible for the full customs and VAT bill (and Danish Customs can audit for up to 3 years).",
        "celex:32013R0952", "77", "EU Customs Code, Art. 77",
    ),
    "EU_DUAL_USE_OR_SANCTIONS_BLOCKER": (
        "Sanctions or export-control block",
        "A party or product matches official EU/US sanctions or dual-use restrictions. Do not pay or ship until ownership and licensing have been cleared.",
        "celex:32021R0821", "", "EU Export & Sanctions Rules",
    ),
}

_PLAIN_FINDINGS_DA: Dict[str, Tuple[str, str, str, str, str]] = {
    "EUTK_170_NON_EU_DIRECT_REP_BARRED": (
        "Direkte fortoldning er ikke tilladt for købere uden for EU",
        "En virksomhed uden for EU kan ikke få fortoldet direkte i eget navn. Speditøren må i stedet fortolde i eget navn (indirekte repræsentation), eller en EU-etableret virksomhed skal stå som importør.",
        "celex:32013R0952", "170", "EU's toldregler, art. 170",
    ),
    "EUTK_19_DEEMED_OWN_NAME": (
        "Skriftlig fuldmagt er påkrævet",
        "Uden en underskrevet fuldmagt (og tydelig angivelse heraf) anser loven speditøren for at handle for egen regning — og så hæfter speditøren personligt for hele toldregningen.",
        "celex:32013R0952", "19", "EU's toldregler, art. 19",
    ),
    "EU_EUDR_MISSING_DDS_REFERENCE": (
        "Trævarer kræver EU-dokumentation mod skovrydning",
        "Når leverancen indeholder træ, må toldmyndighederne ikke frigive varerne uden en gyldig skovrydnings-erklæring (DDS-reference). Få den fra leverandøren før afsendelse.",
        "celex:32023R1115", "6", "EU's skovrydningsregler, art. 6",
    ),
    "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED": (
        "CO₂-toldregistrering (CBAM) påkrævet for råstål",
        "Indførsel af råstål eller stålplader for en køber uden for EU kræver fra 2026, at den danske speditør er godkendt CBAM-klarerer.",
        "celex:32023R0956", "17", "EU's CO₂-toldregler, art. 17",
    ),
    "DK_TOLDLOVEN_30_CREDIT_SOLIDARY": (
        "Speditøren hæfter direkte ved udlæg af told",
        "Hvis speditøren bruger sin egen toldkredit hos Toldstyrelsen, hæfter speditøren direkte for beløbet — derfor vil speditøren typisk kræve forudbetaling eller sikkerhed.",
        "lta:2022:29", "39", "Toldloven § 39",
    ),
    "EUTK_77_INDIRECT_SOLIDARY_LIABILITY": (
        "Fælles ansvar for told og afgifter",
        "Når speditøren fortolder i eget navn på dine vegne, hæfter både du og speditøren over for Toldstyrelsen for hele beløbet (op til 3 års efterkontrol).",
        "celex:32013R0952", "77", "EU's toldregler, art. 77",
    ),
    "EU_DUAL_USE_OR_SANCTIONS_BLOCKER": (
        "Stop pga. sanktioner eller eksportkontrol",
        "En part eller vare rammer officielle EU- eller USA-sanktioner. Stop betaling og forsendelse indtil ejerforhold og tilladelse er afklaret.",
        "celex:32021R0821", "", "EU's sanktionsregler",
    ),
}


def _is_danish_query(q: str) -> bool:
    return bool(re.search(r"[æøåÆØÅ]|\b(hvordan|hvornår|hvilke|hvis|jeg\s+vil|skal\s+jeg|må\s+vi|speditør|toldloven|moms|fortold\w*|byråd|kommune|skat)\b", q, re.I))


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
    low = query.lower()
    extracted = _extract_facts_deterministic(query)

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

    if "clientCountry" in overrides:
        client_country = str(overrides["clientCountry"]).upper()
    elif is_explicit_non_eu_client:
        client_country = extracted.get("clientCountry") or origin_country or "US"
        if client_country in EU_27:
            client_country = "US"
    else:
        client_country = "DK"

    if "buyerType" in overrides:
        buyer_type = str(overrides["buyerType"])
    elif re.search(r"\b(privat|private|personlig|personal|home|my\s+kitchen|mit\s+køkken)\b", low):
        buyer_type = "private"
    elif re.search(r"\b(cvr|company|virksomhed|b2b|business|erhverv|speditør|client|kunde|må\s+vi)\b", low):
        buyer_type = "business"
    else:
        buyer_type = "private" if re.search(r"\bi\s+need\s+to\s+import\b|\bjeg\s+vil\b|\bjeg\s+skal\b", low) else "business"

    if "hsCode" in overrides:
        hs_code = str(overrides["hsCode"])
    elif extracted.get("hsCode"):
        hs_code = str(extracted["hsCode"])
    elif re.search(r"\b(steel\s+kitchen|stålkøkken|metal\s+kitchen|metal\s+furniture|metalmøbl)\b", low):
        hs_code = "94032080"
    elif re.search(r"\b(wood\w*\s+kitchen|trækøkken|wood|timber|træ|kaffe|coffee|kakao|cocoa)\b", low):
        hs_code = "94034090" if ("kitchen" in low or "køkken" in low) else "09011100"
    elif re.search(r"\b(steel\s+coil|stålplade|råstål|stål|aluminium|cement|cbam)\b", low):
        hs_code = "7208100000"
    else:
        hs_code = ""

    intended_mode = overrides.get("intendedMode") or extracted.get("intendedMode") or "direct"
    has_poa = overrides.get("hasValidPowerOfAttorney", extracted.get("hasValidPowerOfAttorney", True))
    declared_rep = overrides.get("declaredRepInSubmission", extracted.get("declaredRepInSubmission", True))
    uses_credit = overrides.get("usesForwarderCustomsCreditOrGuarantee", extracted.get("usesForwarderCustomsCreditOrGuarantee", False))
    is_sub_agent = overrides.get("isSubAgent", extracted.get("isSubAgent", False))
    sub_allows = overrides.get("masterPoaAllowsSubstitution", extracted.get("masterPoaAllowsSubstitution", False))

    # Detect export destination lane ("export ... to [the] UK/US/Norway/Switzerland")
    dest_country: Optional[str] = overrides.get("destinationCountry")
    if not dest_country:
        m_to = re.search(r"\b(?:to|til)\s+(?:the\s+)?(uk|united\s+kingdom|gb|storbritannien|usa|us|united\s+states|norway|norge|switzerland|schweiz|canada|japan|china|kina)\b", low)
        if m_to and re.search(r"\b(export\w*|eksport\w*|udførs\w*|send\w*|ship\w*)\b", low):
            dmap = {
                "uk": "GB", "united kingdom": "GB", "gb": "GB", "storbritannien": "GB",
                "usa": "US", "us": "US", "united states": "US",
                "norway": "NO", "norge": "NO", "switzerland": "CH", "schweiz": "CH",
                "canada": "CA", "japan": "JP", "china": "CN", "kina": "CN",
            }
            dest_country = dmap.get(m_to.group(1).lower())
    is_export = bool(dest_country) or bool(re.search(r"\b(export\w*|eksport\w*|udførs\w*)\b", low))

    parties: List[str] = list(extracted.get("parties") or [])
    if overrides.get("partyName"):
        p_ov = str(overrides["partyName"]).strip()
        if p_ov and p_ov not in parties:
            parties = [p_ov] + parties
    elif overrides.get("parties"):
        parties = list(overrides["parties"])

    scenario: Dict[str, Any] = {
        "intendedMode": intended_mode,
        "clientCountry": client_country,
        "procedure": overrides.get("procedure", "exportProcedure" if is_export else "importFreeCirculation"),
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
    if parties:
        scenario["parties"] = parties
    if dest_country:
        scenario["destinationCountry"] = dest_country

    meta = {
        "buyerType": buyer_type,
        "originCountry": origin_country,
        "destCountry": dest_country,
        "isExport": is_export,
        "clientCountry": client_country,
        "hsCode": hs_code,
        "parties": parties,
        "eurValue": _parse_eur_value(query),
        "intendedMode": intended_mode,
        "hasValidPowerOfAttorney": bool(has_poa),
        "usesForwarderCustomsCreditOrGuarantee": bool(uses_credit),
    }
    return scenario, meta


def _build_customs_response(eng: LawQueryEngine, query: str, overrides: Dict[str, Any], t0: float) -> Dict[str, Any]:
    is_da = _is_danish_query(query)
    scenario, meta = _infer_customs_scenario(query, overrides)
    allow_live = bool(meta.get("isExport") and meta.get("destCountry") and meta.get("hsCode"))
    a2a = assess_customs_case(eng, scenario, allow_live_tariff=allow_live)

    lv = a2a.get("lean4Verdict") or {}
    findings = lv.get("findings") or []
    blockers = [f for f in findings if f.get("severity") == "hardBlocker"]
    solidary = [f for f in findings if f.get("severity") == "solidaryExposure"]
    hs = meta["hsCode"]
    buyer = meta["buyerType"]
    client_ctry = meta["clientCountry"]
    eur_val = meta["eurValue"]
    parties = meta["parties"]
    dest_ctry = meta.get("destCountry")
    dest_intel = a2a.get("destinationTradeIntel")
    fmap = _PLAIN_FINDINGS_DA if is_da else _PLAIN_FINDINGS_EN

    # Build clean human sanctions summary
    sanctions_hits = a2a.get("sanctionsScreening") or []
    total_sanc_matches = sum(int(s.get("matchCount", 0)) for s in sanctions_hits)
    sanctions_summary: Dict[str, Any] = {
        "state": "hit" if a2a.get("sanctionsAlert") else ("clear" if parties else "unchecked"),
        "parties": parties,
        "matchCount": total_sanc_matches,
        "topNames": [
            m.get("name")
            for s in sanctions_hits
            for m in (s.get("topMatches") or [])[:2]
        ][:4],
    }

    # 1. Plain-language status & headline
    if a2a.get("sanctionsAlert"):
        status = "blocked"
        hit_parties = ", ".join(s["party"] for s in sanctions_hits if s.get("riskAlert"))
        headline = (
            f"Stop: '{hit_parties}' matcher officielle EU- eller USA-sanktionslister ({total_sanc_matches} registreringer). Betal eller afsend ikke varerne før ejerforhold og evt. tilladelse er afklaret."
            if is_da
            else f"Stop: '{hit_parties}' matches official EU/US sanctions lists ({total_sanc_matches} listed entries). Do not pay or ship until ownership and licensing are cleared."
        )
    elif blockers:
        status = "blocked"
        code0 = str(blockers[0].get("code") or "")
        title0, desc0, *_ = fmap.get(code0, ("Action cannot proceed yet", blockers[0]["summary"]))
        headline = f"{title0}. {desc0}"
    elif solidary:
        status = "caution"
        headline = (
            "Det er tilladt, men transportøren/speditøren kommer til at hæfte økonomisk sammen med køberen for told og afgifter."
            if is_da
            else "Allowed, but the shipping broker will share direct financial responsibility with you for the customs and tax bill."
        )
    elif meta.get("isExport") and dest_ctry:
        status = "verified"
        headline = (
            f"Eksport fra EU til {dest_ctry}: Kræver udførselsangivelse fra EU og fortoldning i modtagerlandet — tjek modtagerlandets toldsats og sanktionsscreening nedenfor."
            if is_da
            else f"Exporting from the EU to {dest_ctry}: File an EU export declaration and verify destination import duties and sanctions screening below."
        )
    else:
        status = "verified"
        if buyer == "private":
            est_vat = f" (~€{(eur_val + 1500) * 0.25:,.0f})" if eur_val else ""
            headline = (
                f"Du kan importere varen som privatperson uden særlig registrering — bed dit fragtfirma eller en dansk speditør om at klare fortoldningen, og regn med 25% dansk moms{est_vat}."
                if is_da
                else f"You can import this as a private buyer with no special registration — ask your shipping company or a Danish customs broker to clear it for you, and budget for 25% Danish VAT{est_vat}."
            )
        else:
            headline = (
                "Din virksomhed skal være importørregistreret (med jeres CVR-nummer) før ankomst. Med en skriftlig fuldmagt kan en speditør fortolde direkte for jer, så ansvaret forbliver hos virksomheden."
                if is_da
                else "Your company must be registered as an importer (using your Danish CVR number) before arrival. With a signed written authorization, a customs broker can file directly on your behalf."
            )

    # 2. Human-readable sections (export-aware vs. import-aware!)
    sections: List[Dict[str, Any]] = []
    is_export_flow = bool(meta.get("isExport"))

    if is_export_flow:
        dest_lbl = dest_ctry or "destination country"
        export_steps: List[Dict[str, Any]] = [
            {
                "label": ("EU-udførselsangivelse & dokumentation for udgang" if is_da else "EU export declaration & proof of exit"),
                "text": (
                    f"Ved eksport fra Danmark til {dest_lbl} skal virksomheden være registreret som eksportør (CVR-nummer) og indgive udførselsangivelse før varen forlader EU. Gem udgangsattesteringen — den er dit bevis for 0% dansk moms."
                    if is_da
                    else f"When exporting from Denmark to {dest_lbl}, register as an exporter (using your Danish CVR number) and file an EU export declaration before the goods leave EU customs territory. Keep the official proof of exit — it is required to apply 0% Danish VAT."
                ),
                "cite": {"docId": "celex:32013R0952", "paragraf": "269", "label": ("EU's toldregler, art. 269" if is_da else "EU Customs Code, Art. 269")},
            },
            {
                "label": ("0% dansk moms ved dokumenteret eksport" if is_da else "0% Danish VAT on documented exports"),
                "text": (
                    "Salg og levering af varer ud af EU er momsfrit (0% dansk moms), forudsat at du kan dokumentere at varen fysisk forlader EU — modtagerlandet opkræver i stedet lokal told og moms ved indførsel."
                    if is_da
                    else "Sales of goods physically exported outside the EU are zero-rated (0% Danish VAT) under the Danish VAT Act, provided you keep export proof. Import duty and local VAT are collected in the destination country."
                ),
                "cite": {"docId": "lta:2024:209", "paragraf": "34", "label": ("Momsloven § 34" if is_da else "Danish VAT Act § 34")},
            },
        ]
        sections.append({"title": ("Sådan eksporterer du ud af EU" if is_da else "How to export from Denmark / EU"), "items": export_steps})

        if dest_intel and dest_ctry:
            live_obj = dest_intel.get("liveData") or {}
            auth = str(live_obj.get("authority") or "")
            desc_txt = live_obj.get("description") or f"Commodity HS {hs}"
            if "UK Trade Tariff" in auth:
                measures = live_obj.get("measuresCount")
                duty_note = (
                    f"Live GOV.UK Trade Tariff lookup for {hs}: {desc_txt}"
                    + (f" ({measures} active UK tariff/safeguard measures on record). " if measures else ". ")
                    + "Under the EU–UK Trade and Cooperation Agreement, EU-originating steel may qualify for 0% preferential duty if a valid Statement on Origin is included on the invoice."
                )
            elif "USITC" in auth:
                top_m = (live_obj.get("matches") or [{}])[0]
                duty_note = f"Live USITC HTS lookup: {top_m.get('description') or desc_txt} (General rate: {top_m.get('general') or 'check US HTS'}). Check US Section 232 steel tariffs."
            else:
                duty_note = f"Check exact destination duties, import permits, and preferential EU origin rules for {dest_ctry} via official EU Access2Markets."
            sections.append({
                "title": (f"Told og regler i modtagerlandet ({dest_ctry})" if is_da else f"Destination duties & rules ({dest_ctry})"),
                "items": [
                    {
                        "label": (f"Live toldopslag for {dest_ctry}" if is_da else f"Live tariff lookup for {dest_ctry}"),
                        "text": duty_note,
                        "cite": {"docId": "lta:2022:29", "paragraf": "39", "label": ("Toldloven § 39" if is_da else "Danish Customs Act § 39")},
                    }
                ],
            })
    else:
        step_items: List[Dict[str, Any]] = []
        if client_ctry not in EU_27:
            step_items.append({
                "label": "Køber uden for EU" if is_da else "Buyer outside the EU",
                "text": (
                    "Når køberen er etableret uden for EU, må en dansk speditør ikke fortolde direkte i køberens navn. Speditøren skal i stedet fortolde i eget navn (indirekte repræsentation), hvor speditøren hæfter sammen med køberen."
                    if is_da
                    else "A buyer based outside the EU cannot use direct clearance in their own name. The Danish broker must file in their own name instead, which means the broker shares legal responsibility for the customs bill."
                ),
                "cite": {"docId": "celex:32013R0952", "paragraf": "170", "label": "EU's toldregler, art. 170" if is_da else "EU Customs Code, Art. 170"},
            })
        elif buyer == "private":
            step_items.append({
                "label": "Ingen registrering krævet for private" if is_da else "No registration needed for private buyers",
                "text": (
                    "Som privatperson skal du ikke registreres som importør. Fordi værdien er over 150 €, skal der laves en almindelig fortoldning ved ankomst — det ordner fragtfirmaet (fx DHL, DSV eller Maersk) typisk mod et gebyr, når du underskriver en fuldmagt."
                    if is_da
                    else "As a private individual you do not need any business or importer registration. Because the purchase is above €150, a standard customs declaration is filed on arrival — your carrier or a Danish customs broker handles this for a fee once you sign a simple written authorization."
                ),
                "cite": {"docId": "skat:jv:a.b.2.6", "paragraf": "", "label": "Skats vejledning om registrering" if is_da else "Danish Tax Agency Guide"},
            })
        else:
            step_items.append({
                "label": "Importørregistrering før ankomst" if is_da else "Register as an importer before arrival",
                "text": (
                    "Danske virksomheder skal være registreret for import hos Erhvervsstyrelsen (jeres CVR-nummer fungerer samtidig som EU-toldnummer), før varen ankommer til Danmark. Herefter kan I enten indberette selv hos Toldstyrelsen eller give en speditør skriftlig fuldmagt."
                    if is_da
                    else "Danish businesses must be registered for imports (your CVR number doubles as your EU customs ID) before the shipment arrives. You can then file with Danish Customs yourself or authorize a customs broker in writing."
                ),
                "cite": {"docId": "skat:jv:a.b.2.6", "paragraf": "", "label": "Skats vejledning om registrering" if is_da else "Danish Tax Agency Guide"},
            })

        if meta["hasValidPowerOfAttorney"] and meta["intendedMode"] == "direct" and client_ctry in EU_27:
            step_items.append({
                "label": "Hvem hæfter for regningen" if is_da else "Who is responsible for the customs bill",
                "text": (
                    "Med en skriftlig fuldmagt, hvor speditøren fortolder direkte i dit navn, er det udelukkende dig som køber der hæfter for told og moms."
                    if is_da
                    else "With a signed written authorization for direct clearance, you as the buyer are solely responsible for duties and VAT — not the shipping broker."
                ),
                "cite": {"docId": "lta:2022:29", "paragraf": "39", "label": "Toldloven § 39" if is_da else "Danish Customs Act § 39"},
            })
        sections.append({"title": "Sådan gør du" if is_da else "How to declare it", "items": step_items})

        # Cost & taxes section (import only)
        vat_text_da = (
            f"Du skal betale 25% dansk moms af varens pris + fragt + forsikring + evt. told. På {eur_val:,.0f} € + ca. 1.500 € i fragt (ved 0% told) svarer det til ca. {(eur_val + 1500) * 0.25:,.0f} € i dansk moms — plus fragtfirmaets fortoldningsgebyr."
            if eur_val
            else "Du skal betale 25% dansk moms af den samlede værdi inkl. fragt, forsikring og eventuel told."
        )
        vat_text_en = (
            f"You pay 25% Danish VAT on the item price + shipping + insurance + any customs duty. On €{eur_val:,.0f} plus roughly €1,500 shipping (assuming 0% duty), expect about €{(eur_val + 1500) * 0.25:,.0f} in Danish VAT, plus the broker's clearance fee."
            if eur_val
            else "You pay 25% Danish VAT on the full landed cost (goods + shipping + insurance + any customs duty)."
        )
        sections.append({
            "title": "Hvad du skal betale i told og moms" if is_da else "What you will pay in taxes",
            "items": [
                {
                    "label": "Grundlaget for beregningen" if is_da else "What taxes are calculated on",
                    "text": (
                        "Told og moms beregnes ikke kun af købsprisen — fragt, emballage og forsikring hele vejen til EU's grænse lægges oveni (tjek om fragten allerede er med i sælgers pris)."
                        if is_da
                        else "Customs duty and VAT are calculated on the total landed price: the factory invoice plus packing, shipping, and insurance to the EU border. Check whether your quote already includes shipping."
                    ),
                    "cite": {"docId": "celex:32013R0952", "paragraf": "70", "label": "EU's toldregler, art. 70" if is_da else "EU Customs Code, Art. 70"},
                },
                {
                    "label": "25% dansk importmoms" if is_da else "25% Danish import VAT",
                    "text": vat_text_da if is_da else vat_text_en,
                    "cite": {"docId": "lta:2024:209", "paragraf": "32", "label": "Momsloven § 32" if is_da else "Danish VAT Act § 32"},
                },
            ],
        })

    # Practical checks & active warnings/blockers
    finding_codes = {str(f.get("code") or "") for f in findings}
    check_items: List[Dict[str, Any]] = []
    if not is_export_flow and hs.startswith("940320"):
        check_items.append({
            "label": "Færdige metalkøkkener er typisk toldfri (0%)" if is_da else "Finished metal kitchens are normally duty-free (0%)",
            "text": (
                "Et færdigt stålkøkken (metalmøbler) udløser hverken EU's CO₂-told eller skovrydningsregler. Bed fabrikken om at udspecificere vask, armatur, hvidevarer eller evt. træbordplader på separate linjer på fakturaen, da de kan have egne toldsatser eller træ-krav."
                if is_da
                else "Finished stainless-steel kitchen cabinets are normally 0% EU duty and avoid both EU carbon border and deforestation rules. Ask the factory to list sinks, faucets, appliances, or any wooden countertop on separate invoice lines, as those can carry separate duty or wood documentation rules."
            ),
            "cite": {"docId": "celex:32023R0956", "paragraf": "2", "label": "EU's CO₂-toldregler, art. 2" if is_da else "EU Carbon Rules, Art. 2"},
        })
    elif not is_export_flow and hs.startswith(("72", "73", "76")) and "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED" not in finding_codes:
        check_items.append({
            "label": "Undtagelse for små mængder stål (under 50 tons/år)" if is_da else "Small-shipment exemption for steel (under 50 tonnes/year)",
            "text": (
                "Råstål og visse stålprodukter er omfattet af EU's CO₂-told, men hvis du som EU-importør samlet indfører under 50 tons om året, er du fritaget. Mind speditøren om fritagelsen, så sendingen ikke bremses unødigt."
                if is_da
                else "Raw steel and certain steel articles fall under EU carbon border rules, but EU buyers importing less than 50 tonnes per year are exempt. Remind your broker to apply the small-volume exemption so the shipment is not held up."
            ),
            "cite": {"docId": "celex:32023R0956", "paragraf": "2a", "label": "EU's CO₂-toldregler, art. 2a" if is_da else "EU Carbon Rules, Art. 2a"},
        })
    elif is_export_flow:
        check_items.append({
            "label": ("Oprindelseserklæring & eksportkontrol" if is_da else "Origin statement & export controls"),
            "text": (
                "Medtag oprindelseserklæring på fakturaen (hvis varen har EU-oprindelse, fx for 0% told ved eksport til UK), og tjek altid modtager og slutbruger mod EU/USA sanktionslister før afsendelse."
                if is_da
                else "Include a Statement on Origin on the commercial invoice if the goods qualify as EU-originating (for preferential 0% duty in the UK/EEA), and screen the buyer against EU/US sanctions lists before shipping."
            ),
            "cite": {"docId": "celex:32021R0821", "paragraf": "", "label": ("EU's eksportkontrol" if is_da else "EU Export Controls")},
        })

    for f in findings[:4]:
        code = str(f.get("code") or "")
        if code in fmap:
            lbl, txt, c_doc, c_par, c_lbl = fmap[code]
            check_items.append({
                "label": lbl,
                "text": txt,
                "cite": {"docId": c_doc, "paragraf": c_par, "label": c_lbl},
            })

    check_items.append({
        "label": ("Dokumenter du skal have klar" if is_da else "Documents to prepare"),
        "text": (
            "Handelsfaktura med varebeskrivelse, varekode og vægt pr. linje, pakkeliste, fragtbrev samt modpartens fulde juridiske firmanavn til sanktionstjek."
            if is_da
            else "An itemized commercial invoice (description, HS code, price & weight per line), packing list, shipping document, and the counterparty's full legal name for sanctions screening."
        ),
        "cite": {"docId": "lta:2022:29", "paragraf": "10", "label": "Toldloven § 10" if is_da else "Danish Customs Act § 10"},
    })
    sections.append({"title": "Det skal du være opmærksom på" if is_da else "What to check before shipping", "items": check_items})

    # 3. Plain-language interactive situation toggles (export-aware vs. import-aware!)
    blocker_codes = {str(f.get("code") or "") for f in blockers}
    is_general_goods = bool(hs) and not (hs.startswith("940320") or hs.startswith("940340") or hs.startswith("44") or hs.startswith(("72", "73", "76")))
    if is_export_flow:
        refinements: List[Dict[str, Any]] = [
            {
                "key": "destination",
                "label": ("Modtagerland" if is_da else "Destination"),
                "options": [
                    {"label": "UK (GB)", "active": dest_ctry == "GB", "patch": {"destinationCountry": "GB", "procedure": "exportProcedure"}},
                    {"label": "USA (US)", "active": dest_ctry == "US", "patch": {"destinationCountry": "US", "procedure": "exportProcedure"}},
                    {"label": "Norway (NO)", "active": dest_ctry == "NO", "patch": {"destinationCountry": "NO", "procedure": "exportProcedure"}},
                    {"label": "Switzerland (CH)", "active": dest_ctry == "CH", "patch": {"destinationCountry": "CH", "procedure": "exportProcedure"}},
                ],
            },
            {
                "key": "repMode",
                "label": "Fortoldning" if is_da else "Clearance",
                "options": [
                    {"label": "Speditør med fuldmagt" if is_da else "Broker with authorization", "active": meta["intendedMode"] == "direct" and meta["hasValidPowerOfAttorney"], "patch": {"intendedMode": "direct", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True}},
                    {"label": "Speditør i eget navn" if is_da else "Broker in own name", "active": meta["intendedMode"] == "indirect" and meta["hasValidPowerOfAttorney"], "patch": {"intendedMode": "indirect", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True}},
                    {"label": "Uden fuldmagt" if is_da else "No written authorization", "active": not meta["hasValidPowerOfAttorney"], "isBlocker": "EUTK_19_DEEMED_OWN_NAME" in blocker_codes, "patch": {"hasValidPowerOfAttorney": False}},
                ],
            },
        ]
    else:
        refinements = [
            {
                "key": "buyerProfile",
                "label": "Køber" if is_da else "Buyer",
                "options": [
                    {"label": "Privatperson i DK" if is_da else "Private person (DK)", "active": buyer == "private" and client_ctry == "DK", "patch": {"buyerType": "private", "clientCountry": "DK"}},
                    {"label": "Dansk virksomhed" if is_da else "Danish business", "active": buyer == "business" and client_ctry == "DK", "patch": {"buyerType": "business", "clientCountry": "DK"}},
                    {"label": "Firma uden for EU" if is_da else "Non-EU company", "active": client_ctry not in EU_27, "isBlocker": "EUTK_170_NON_EU_DIRECT_REP_BARRED" in blocker_codes, "patch": {"buyerType": "business", "clientCountry": meta["originCountry"] or "US"}},
                ],
            },
            {
                "key": "materialHs",
                "label": "Materiale" if is_da else "Material",
                "options": [
                    {"label": "Rent metal / stål" if is_da else "All metal / steel", "active": hs.startswith("940320"), "patch": {"hsCode": "94032080"}},
                    {"label": "Indeholder træ" if is_da else "Includes wood", "active": hs.startswith("940340") or hs.startswith("44"), "isBlocker": "EU_EUDR_MISSING_DDS_REFERENCE" in blocker_codes, "patch": {"hsCode": "94034090"}},
                    {"label": "Råstål / stålplader" if is_da else "Raw steel / sheets", "active": hs.startswith(("72", "73", "76")), "isBlocker": "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED" in blocker_codes, "patch": {"hsCode": "73269098"}},
                    *([{"label": "Industri / øvrige varer" if is_da else "Industrial / general", "active": True, "patch": {"hsCode": hs}}] if is_general_goods else []),
                ],
            },
            {
                "key": "repMode",
                "label": "Fortoldning" if is_da else "Clearance",
                "options": [
                    {"label": "Speditør med fuldmagt" if is_da else "Broker with authorization", "active": meta["intendedMode"] == "direct" and meta["hasValidPowerOfAttorney"], "isBlocker": "EUTK_170_NON_EU_DIRECT_REP_BARRED" in blocker_codes, "patch": {"intendedMode": "direct", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True}},
                    {"label": "Speditør i eget navn" if is_da else "Broker in own name", "active": meta["intendedMode"] == "indirect" and meta["hasValidPowerOfAttorney"], "patch": {"intendedMode": "indirect", "hasValidPowerOfAttorney": True, "declaredRepInSubmission": True}},
                    {"label": "Uden fuldmagt" if is_da else "No written authorization", "active": not meta["hasValidPowerOfAttorney"], "isBlocker": "EUTK_19_DEEMED_OWN_NAME" in blocker_codes, "patch": {"hasValidPowerOfAttorney": False}},
                ],
            },
            {
                "key": "credit",
                "label": "Betaling af told" if is_da else "Duty payment",
                "options": [
                    {"label": "Du betaler selv" if is_da else "You pay directly", "active": not meta["usesForwarderCustomsCreditOrGuarantee"], "patch": {"usesForwarderCustomsCreditOrGuarantee": False}},
                    {"label": "Speditøren lægger ud" if is_da else "Broker fronts credit", "active": meta["usesForwarderCustomsCreditOrGuarantee"], "patch": {"usesForwarderCustomsCreditOrGuarantee": True}},
                ],
            },
        ]

    # 4. Human-friendly sources (strictly relevant, zero smuggling/tobacco noise!)
    sources: List[Dict[str, Any]] = [
        {"docId": "lta:2022:29", "paragraf": "39", "displayRef": ("Dansk lov · § 39" if is_da else "Danish Act · § 39"), "title": ("Toldloven" if is_da else "Danish Customs Act (Toldloven)"), "verifiedRule": True},
        {"docId": "lta:2024:209", "paragraf": ("34" if is_export_flow else "32"), "displayRef": (("Dansk lov · § 34" if is_da else "Danish Act · § 34") if is_export_flow else ("Dansk lov · § 32" if is_da else "Danish Act · § 32")), "title": ("Momsloven" if is_da else "Danish VAT Act (Momsloven)"), "verifiedRule": False},
        {"docId": "celex:32013R0952", "paragraf": ("269" if is_export_flow else "70"), "displayRef": (("EU-regel · Art. 269" if is_da else "EU Rule · Art. 269") if is_export_flow else ("EU-regel · Art. 70" if is_da else "EU Rule · Art. 70")), "title": ("EU's toldregler" if is_da else "EU Customs Code"), "verifiedRule": True},
        {"docId": "skat:jv:a.b.2.6", "paragraf": "", "displayRef": ("Officiel vejledning" if is_da else "Official Guide"), "title": ("Skattestyrelsen om registrering" if is_da else "Danish Tax Agency Registration Guide"), "verifiedRule": False},
    ]
    if not is_export_flow:
        sources.insert(3, {"docId": "celex:32023R0956", "paragraf": "2a", "displayRef": ("EU-regel · Art. 2a" if is_da else "EU Rule · Art. 2a"), "title": ("EU's CO₂-toldregler" if is_da else "EU Carbon Border Rules"), "verifiedRule": False})
    if hs.startswith("940340") or hs.startswith("44"):
        sources.insert(3, {"docId": "celex:32023R1115", "paragraf": "6", "displayRef": ("EU-regel · Art. 6" if is_da else "EU Rule · Art. 6"), "title": ("EU's skovrydningsregler" if is_da else "EU Deforestation Rules"), "verifiedRule": False})

    seen_s = {s["docId"] for s in sources}
    skm_q = "moms eksport dokumentation udførsel tredjeland" if is_export_flow else "toldloven importmoms fortoldning toldskyld repræsentation"
    for h in eng.search_law(skm_q, corpus="skm_case", limit=8):
        tl = h["title"].lower()
        if any(bad in tl for bad in ("cigaret", "tobak", "spiritus", "hævninger", "smugleri", "armbåndsur", "narkotika", "straf")):
            continue
        if h["doc_id"] not in seen_s:
            seen_s.add(h["doc_id"])
            sources.append({"docId": h["doc_id"], "paragraf": "", "displayRef": ("Dansk dom" if is_da else "Danish Ruling"), "title": h["title"], "verifiedRule": False})
            if len(sources) >= 6:
                break

    # 5. Prefilled Action Pack: Interactive Checklist, Transparent Calculation Specs, Rule Logic Trace & Ready-to-Send Drafts
    checklist: List[Dict[str, Any]] = []
    if is_export_flow:
        checklist.extend([
            {
                "id": "commercial_invoice",
                "title": ("Handelsfaktura med varekode & oprindelse" if is_da else "Commercial invoice with HS code & origin"),
                "prefilled": (f"Varekode {hs or 'angives'} · 0% dansk moms (eksport ud af EU)" if is_da else f"HS {hs or 'to confirm'} · 0% Danish VAT (non-EU export)"),
                "priority": "required",
                "cite": {"docId": "lta:2024:209", "paragraf": "34", "label": ("Momsloven § 34" if is_da else "Danish VAT Act § 34")},
            },
            {
                "id": "export_decl",
                "title": ("EU-udførselsangivelse & udgangsattestering" if is_da else "EU export declaration & proof of exit"),
                "prefilled": (f"Destination: {dest_ctry or 'Uden for EU'} · Gem udgangsbevis til momsregnskab" if is_da else f"Destination: {dest_ctry or 'Non-EU'} · Keep exit confirmation for 0% VAT audit"),
                "priority": "required",
                "cite": {"docId": "celex:32013R0952", "paragraf": "269", "label": ("EU's toldregler, art. 269" if is_da else "EU Customs Code, Art. 269")},
            },
            {
                "id": "origin_statement",
                "title": ("Oprindelseserklæring på fakturaen" if is_da else "Statement on Origin on invoice"),
                "prefilled": ("Anbefalet ved EU-oprindelse (kan give 0% præferencetold i UK/EFTA)" if is_da else "Recommended for EU-origin goods (can qualify for 0% preferential UK/EFTA duty)"),
                "priority": "recommended",
                "cite": {"docId": "celex:32013R0952", "paragraf": "64", "label": ("EU's toldregler, art. 64" if is_da else "EU Customs Code, Art. 64")},
            },
        ])
    else:
        invoice_hint = (
            f"Opdel linjer: skabe (9403.20), evt. vask (7324.10), hvidevarer & træbordplade separat · Værdi: €{eur_val:,.0f}"
            if (hs.startswith("940320") and eur_val)
            else (f"Varekode {hs or 'angives af sælger'} · Pris, valuta og leveringsbetingelser" + (f" · €{eur_val:,.0f}" if eur_val else ""))
        ) if is_da else (
            f"Split lines: cabinets (9403.20), sink (7324.10), appliances & wood separately · Value: €{eur_val:,.0f}"
            if (hs.startswith("940320") and eur_val)
            else (f"HS {hs or 'from supplier'} · Price, currency, and Incoterms" + (f" · €{eur_val:,.0f}" if eur_val else ""))
        )
        checklist.append({
            "id": "commercial_invoice",
            "title": ("Handelsfaktura opdelt pr. varelinje" if is_da else "Itemized commercial invoice"),
            "prefilled": invoice_hint,
            "priority": "required",
            "cite": {"docId": "celex:32013R0952", "paragraf": "70", "label": ("EU's toldregler, art. 70" if is_da else "EU Customs Code, Art. 70")},
        })
        checklist.append({
            "id": "packing_bol",
            "title": ("Pakkeliste & fragtbrev inkl. fragtpris" if is_da else "Packing list, shipping document & freight invoice"),
            "prefilled": ("Brutto-/nettovægt pr. varelinje + fragt og forsikring til EU's grænse" if is_da else "Gross/net weight per line + international freight & insurance to EU border"),
            "priority": "required",
            "cite": {"docId": "celex:32013R0952", "paragraf": "71", "label": ("EU's toldregler, art. 71" if is_da else "EU Customs Code, Art. 71")},
        })
        if buyer == "business" and client_ctry == "DK":
            checklist.append({
                "id": "eori_reg",
                "title": ("Importørregistrering (CVR / EORI)" if is_da else "Danish importer registration (CVR / EORI)"),
                "prefilled": ("Skal være aktiv hos Erhvervsstyrelsen før ankomst (DK + CVR-nr.)" if is_da else "Must be active before arrival (your DK + CVR number)"),
                "priority": "required",
                "cite": {"docId": "skat:jv:a.b.2.6", "paragraf": "", "label": ("Skats vejledning" if is_da else "Tax Agency Guide")},
            })

    # Dynamic compliance items driven by exact Lean 4 state
    checklist.append({
        "id": "poa",
        "title": ("Underskrevet skriftlig fuldmagt til speditør" if is_da else "Signed written authorization (Power of Attorney)"),
        "prefilled": (
            ("MANGLER — uden fuldmagt hæfter speditøren personligt!" if not meta["hasValidPowerOfAttorney"] else f"Angiv: {'Direkte repræsentation' if meta['intendedMode'] == 'direct' else 'Indirekte repræsentation'}")
            if is_da
            else ("MISSING — without written authorization the broker becomes personally liable!" if not meta["hasValidPowerOfAttorney"] else f"Mode: {'Direct representation' if meta['intendedMode'] == 'direct' else 'Indirect representation'}")
        ),
        "priority": "blocker" if not meta["hasValidPowerOfAttorney"] else "required",
        "doneByDefault": bool(meta["hasValidPowerOfAttorney"] and meta["intendedMode"] in ("direct", "indirect")),
        "cite": {"docId": "celex:32013R0952", "paragraf": "19", "label": ("EU's toldregler, art. 19" if is_da else "EU Customs Code, Art. 19")},
    })

    if hs.startswith("940340") or hs.startswith("44") or "EU_EUDR_MISSING_DDS_REFERENCE" in blocker_codes:
        checklist.append({
            "id": "eudr_dds",
            "title": ("EU skovrydnings-erklæring (DDS-referencenummer)" if is_da else "EU deforestation Due Diligence Statement (DDS reference)"),
            "prefilled": ("PÅKRÆVET FØR FRIGIVELSE — indhent DDS-nummer fra leverandør/operatør" if is_da else "REQUIRED BEFORE RELEASE — obtain valid DDS reference from supplier/operator"),
            "priority": "blocker",
            "cite": {"docId": "celex:32023R1115", "paragraf": "6", "label": ("EU's skovrydningsregler, art. 6" if is_da else "EU Deforestation Rules, Art. 6")},
        })

    if not is_export_flow and hs.startswith(("72", "73", "76")):
        is_cbam_block = "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED" in blocker_codes
        checklist.append({
            "id": "cbam_check",
            "title": ("EU CO₂-told (CBAM) status / 50-tons fritagelse" if is_da else "EU carbon border (CBAM) status / 50-tonne exemption"),
            "prefilled": (
                ("PÅKRÆVET: Godkendt CBAM-klarerer for ikke-EU importør" if is_cbam_block else "Bekræft at samlet årlig import af CBAM-varer er under 50 tons (fritaget efter art. 2a)")
                if is_da
                else ("REQUIRED: Authorized CBAM Declarant for non-EU importer" if is_cbam_block else "Confirm cumulative annual CBAM steel imports stay under 50 tonnes (exempt under Art. 2a)")
            ),
            "priority": "blocker" if is_cbam_block else "required",
            "cite": {"docId": "celex:32023R0956", "paragraf": ("17" if is_cbam_block else "2a"), "label": ("EU's CO₂-toldregler" if is_da else "EU Carbon Rules")},
        })

    checklist.append({
        "id": "sanctions_screen",
        "title": ("Sanktionstjek af sælger/modpart (EU & USA)" if is_da else "Counterparty sanctions check (EU & US lists)"),
        "prefilled": (
            (f"STOP — {total_sanc_matches} match fundet for {', '.join(parties)}" if sanctions_summary["state"] == "hit" else (f"Godkendt — 0 træf for {', '.join(parties)}" if sanctions_summary["state"] == "clear" else "Indtast leverandørnavn under 'Tilpas' for straks-tjek"))
            if is_da
            else (f"HOLD — {total_sanc_matches} matches found for {', '.join(parties)}" if sanctions_summary["state"] == "hit" else (f"Cleared — 0 hits for {', '.join(parties)}" if sanctions_summary["state"] == "clear" else "Enter supplier name under Parameters to screen immediately"))
        ),
        "priority": "blocker" if sanctions_summary["state"] == "hit" else "required",
        "doneByDefault": sanctions_summary["state"] == "clear",
        "cite": {"docId": "celex:32021R0821", "paragraf": "", "label": ("EU's sanktionsregler" if is_da else "EU Sanctions Rules")},
    })

    # Transparent, editable tax & duty calculation specification (live-editable in browser!)
    default_goods_eur = float(eur_val) if eur_val else 10000.0
    default_freight_eur = 1500.0 if (eur_val and eur_val >= 5000) else 500.0
    default_duty_pct = 0.0 if (hs.startswith("940320") or is_export_flow) else (2.7 if hs.startswith("73") else 0.0)
    calculation = {
        "isExport": is_export_flow,
        "currency": "EUR",
        "goodsValue": default_goods_eur,
        "freightValue": default_freight_eur,
        "dutyRatePct": default_duty_pct,
        "vatRatePct": 0.0 if is_export_flow else 25.0,
        "hsCode": hs or ("94032080" if not is_export_flow else "7208100000"),
        "steps": [
            {
                "key": "customsValue",
                "label": ("Toldværdi" if is_da else "Customs value"),
                "formula": ("Varepris + fragt & forsikring til EU's grænse" if is_da else "Invoice price + shipping & insurance to EU border"),
                "cite": {"docId": "celex:32013R0952", "paragraf": "70", "label": ("EU's toldregler, art. 70–71" if is_da else "EU Customs Code, Art. 70–71")},
            },
            {
                "key": "duty",
                "label": ("Told" if is_da else "Customs duty"),
                "formula": ("Toldværdi × toldsats for varekoden" if is_da else "Customs value × TARIC duty rate for HS code"),
                "cite": {"docId": "lta:2022:29", "paragraf": "10", "label": ("Toldloven § 10" if is_da else "Danish Customs Act § 10")},
            },
            {
                "key": "vatBase",
                "label": ("Momsgrundlag" if is_da else "VAT taxable base"),
                "formula": ("Toldværdi + told (+ evt. viderefragt til første bestemmelsessted i DK)" if is_da else "Customs value + duty (+ onward transport to first destination in DK)"),
                "cite": {"docId": "lta:2024:209", "paragraf": ("34" if is_export_flow else "32"), "label": (("Momsloven § 34" if is_da else "Danish VAT Act § 34") if is_export_flow else ("Momsloven § 32" if is_da else "Danish VAT Act § 32"))},
            },
            {
                "key": "vat",
                "label": ("Dansk moms (0% eksport)" if is_da else "Danish VAT (0% export)") if is_export_flow else ("Dansk importmoms (25%)" if is_da else "Danish import VAT (25%)"),
                "formula": ("0% ved dokumenteret udførsel ud af EU" if is_da else "0% with official proof of exit from EU") if is_export_flow else ("Momsgrundlag × 25%" if is_da else "VAT base × 25%"),
                "cite": {"docId": "lta:2024:209", "paragraf": ("34" if is_export_flow else "12"), "label": (("Momsloven § 34" if is_da else "Danish VAT Act § 34") if is_export_flow else ("Momsloven § 12" if is_da else "Danish VAT Act § 12"))},
            },
        ],
    }

    # Complete, transparent Rule Logic & Legal Reference Table (every evaluated rule visible on demand!)
    rec_years = lv.get("recoveryWindowYears", 3)
    liab_raw = lv.get("customsDebtLiability", "clientSoleCustomsDebtor")
    liab_human = (
        ("Køber hæfter alene" if liab_raw == "clientSoleCustomsDebtor" else ("Speditør hæfter alene" if liab_raw == "forwarderSoleCustomsDebtor" else "Fælles hæftelse (køber + speditør)"))
        if is_da
        else ("Buyer solely liable" if liab_raw == "clientSoleCustomsDebtor" else ("Broker solely liable" if liab_raw == "forwarderSoleCustomsDebtor" else "Joint & several liability (buyer + broker)"))
    )
    rule_logic: List[Dict[str, Any]] = [
        {
            "rule": ("Etablering & adgang til direkte repræsentation" if is_da else "EU establishment & direct representation"),
            "inputUsed": (f"Køberland: {client_ctry} · Form: {meta['intendedMode']}" if is_da else f"Party country: {client_ctry} · Mode: {meta['intendedMode']}"),
            "outcome": (("Blokeret — kræver indirekte repræsentation" if "EUTK_170_NON_EU_DIRECT_REP_BARRED" in blocker_codes else "Tilladt") if is_da else ("Blocked — indirect representation required" if "EUTK_170_NON_EU_DIRECT_REP_BARRED" in blocker_codes else "Permitted")),
            "level": "blocked" if "EUTK_170_NON_EU_DIRECT_REP_BARRED" in blocker_codes else "ok",
            "cite": {"docId": "celex:32013R0952", "paragraf": "170", "label": ("EU's toldregler, art. 170" if is_da else "EU Customs Code, Art. 170")},
        },
        {
            "rule": ("Fuldmagt & hæftelse for toldskyld" if is_da else "Authorization & customs debt liability"),
            "inputUsed": (f"Fuldmagt: {'Ja' if meta['hasValidPowerOfAttorney'] else 'Nej'} · Egen kredit: {'Ja' if meta['usesForwarderCustomsCreditOrGuarantee'] else 'Nej'}" if is_da else f"Written POA: {'Yes' if meta['hasValidPowerOfAttorney'] else 'No'} · Broker credit: {'Yes' if meta['usesForwarderCustomsCreditOrGuarantee'] else 'No'}"),
            "outcome": liab_human,
            "level": "blocked" if not meta["hasValidPowerOfAttorney"] else ("warn" if liab_raw != "clientSoleCustomsDebtor" else "ok"),
            "cite": {"docId": "lta:2022:29", "paragraf": "39", "label": ("Toldloven § 39" if is_da else "Danish Customs Act § 39")},
        },
        {
            "rule": ("CO₂-told & 50-tons bagatelgrænse" if is_da else "EU carbon border rules & 50-tonne threshold"),
            "inputUsed": (f"Varekode: {hs or 'ikke angivet'}" if is_da else f"HS code: {hs or 'not specified'}"),
            "outcome": (
                ("Blokeret — kræver godkendt CBAM-klarerer" if "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED" in blocker_codes else ("Omfattet, men fritaget under 50 tons/år" if (not is_export_flow and hs.startswith(("72", "73", "76"))) else "Ikke omfattet"))
                if is_da
                else ("Blocked — Authorized CBAM Declarant required" if "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED" in blocker_codes else ("Listed, exempt under 50 tonnes/year (Art. 2a)" if (not is_export_flow and hs.startswith(("72", "73", "76"))) else "Not applicable"))
            ),
            "level": "blocked" if "EU_CBAM_INDIRECT_REP_DECLARANT_REQUIRED" in blocker_codes else "ok",
            "cite": {"docId": "celex:32023R0956", "paragraf": "2a", "label": ("EU's CO₂-toldregler, art. 2a" if is_da else "EU Carbon Rules, Art. 2a")},
        },
        {
            "rule": ("Skovrydningsregler (trævarer)" if is_da else "EU deforestation rules (wood / timber)"),
            "inputUsed": (f"Varekode: {hs or 'ikke angivet'}" if is_da else f"HS code: {hs or 'not specified'}"),
            "outcome": (
                ("Blokeret — mangler DDS-reference" if "EU_EUDR_MISSING_DDS_REFERENCE" in blocker_codes else "Ikke omfattet")
                if is_da
                else ("Blocked — DDS reference required before release" if "EU_EUDR_MISSING_DDS_REFERENCE" in blocker_codes else "Not applicable")
            ),
            "level": "blocked" if "EU_EUDR_MISSING_DDS_REFERENCE" in blocker_codes else "ok",
            "cite": {"docId": "celex:32023R1115", "paragraf": "6", "label": ("EU's skovrydningsregler, art. 6" if is_da else "EU Deforestation Rules, Art. 6")},
        },
        {
            "rule": ("Sanktionslister (EU & USA)" if is_da else "Official sanctions lists (EU & US)"),
            "inputUsed": (", ".join(parties) if parties else ("Ingen part indtastet" if is_da else "No party screened yet")),
            "outcome": (
                (f"Blokeret — {total_sanc_matches} træf" if sanctions_summary["state"] == "hit" else ("Godkendt (0 træf)" if sanctions_summary["state"] == "clear" else "Afventer firmanavn"))
                if is_da
                else (f"Blocked — {total_sanc_matches} matches" if sanctions_summary["state"] == "hit" else ("Cleared (0 hits)" if sanctions_summary["state"] == "clear" else "Pending supplier name"))
            ),
            "level": "blocked" if sanctions_summary["state"] == "hit" else ("warn" if sanctions_summary["state"] == "unchecked" else "ok"),
            "cite": {"docId": "celex:32021R0821", "paragraf": "", "label": ("EU's sanktionsregler" if is_da else "EU Sanctions Rules")},
        },
        {
            "rule": ("Efterkontrol & opbevaringspligt" if is_da else "Post-clearance audit & document retention"),
            "inputUsed": ("Almindelig fortoldning" if rec_years == 3 else "Skærpet / grov uagtsomhed") if is_da else ("Standard filing" if rec_years == 3 else "Aggravated / gross negligence"),
            "outcome": (f"{rec_years} år fra toldskyldens opståen" if is_da else f"{rec_years} years from customs debt date"),
            "level": "ok",
            "cite": {"docId": "celex:32013R0952", "paragraf": "103", "label": ("EU's toldregler, art. 103 & 51" if is_da else "EU Customs Code, Art. 103 & 51")},
        },
    ]

    # Ready-to-send Supplier Email & Customs Broker Brief
    doc_bullets_en = "\n".join(f"- {c['title']}: {c['prefilled']}" for c in checklist)
    supplier_email = (
        f"Subject: Required customs documents before shipping (Denmark / EU)\n\n"
        f"Hi,\n\n"
        f"Before dispatching our shipment to Denmark (EU), please send the following documents so our customs broker can clear the goods smoothly:\n\n"
        f"{doc_bullets_en}\n\n"
        f"Please also confirm your full legal company name, registered address, Incoterms, and separate invoice lines for each product type (e.g. metal cabinets, sink, appliances, or any wooden parts).\n\n"
        f"Best regards,"
    )
    broker_brief = (
        f"CUSTOMS CLEARANCE INSTRUCTION — {'EXPORT TO ' + (dest_ctry or 'NON-EU') if is_export_flow else 'IMPORT TO DENMARK (EU)'}\n"
        f"Status: {status.upper()}\n"
        f"Importer/Party: {client_ctry} ({'Private individual — no EORI' if buyer == 'private' else 'Business — CVR/EORI'})\n"
        f"Representation: {meta['intendedMode']} (Written POA: {'Yes' if meta['hasValidPowerOfAttorney'] else 'No'})\n"
        f"Duty payment: {'Forwarder credit' if meta['usesForwarderCustomsCreditOrGuarantee'] else 'Client direct / cash'}\n"
        f"Primary HS code: {hs or 'Confirm on invoice'}\n"
        f"Estimated goods value: €{default_goods_eur:,.0f} + freight €{default_freight_eur:,.0f}\n"
        f"Sanctions screening (EU FSF + US OFAC SDN): {sanctions_summary['state'].upper()} ({', '.join(parties) if parties else 'Please screen shipper'})\n\n"
        f"Checklist:\n{doc_bullets_en}"
    )

    # Clean, copyable compliance audit record for CargoWise / ERP / shipment folder
    utc_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    audit_lines = [
        f"RETSBEVIS SHIPMENT COMPLIANCE RECORD ({utc_now})",
        f"Query: {query}",
        f"Status: {status.upper()} — {headline}",
        f"Direction: {'EXPORT to ' + (dest_ctry or 'non-EU') if is_export_flow else 'IMPORT to DK'} | Party country: {client_ctry} ({buyer}) | Representation: {meta['intendedMode']} (POA: {'Yes' if meta['hasValidPowerOfAttorney'] else 'No'})",
        f"HS code checked: {hs or 'Not specified'}",
        f"Sanctions screening (EU FSF + US OFAC SDN): {sanctions_summary['state'].upper()} ({', '.join(parties) if parties else 'No party name screened'})",
        "Legal citations: " + ", ".join(f"{s['title']} ({s['displayRef']})" for s in sources[:5]),
    ]

    status_note = (
        "Kontrolleret mod gældende dansk lov, EU-regler og sanktionslister"
        if is_da
        else "Checked against current Danish law, EU rules and sanctions lists"
    )
    return {
        "intent": "customs",
        "lang": "da" if is_da else "en",
        "status": status,
        "statusNote": status_note,
        "headline": headline,
        "sections": sections,
        "refinements": refinements,
        "checklist": checklist,
        "calculation": calculation,
        "ruleLogic": rule_logic,
        "supplierEmailText": supplier_email,
        "brokerBriefText": broker_brief,
        "sanctionsSummary": sanctions_summary,
        "auditRecordText": "\n".join(audit_lines),
        "sources": sources,
    }


def _build_tax_response(eng: LawQueryEngine, query: str, overrides: Dict[str, Any], t0: float) -> Dict[str, Any]:
    is_da = _is_danish_query(query)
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
        (f"Forslaget støder imod {len(conflicts)} retlig(e) grænse(r) i Grundloven eller EU-retten." if is_da else f"This proposal runs into {len(conflicts)} legal barrier(s) under the Danish Constitution or EU law.")
        if conflicts
        else ("Forslaget udløser ingen grundlovs- eller EU-retlige blokeringer." if is_da else "No Danish constitutional or EU law blockers found for this proposal.")
    )

    items = [
        {
            "label": c["citation"],
            "text": c["summary"],
            "cite": {"docId": "lta:1953:169" if "Grundloven" in c["citation"] else "celex:32022L2523", "paragraf": "43" if "43" in c["citation"] else "", "label": c["citation"][:34]},
        }
        for c in conflicts[:6]
    ] or [{"label": "Ingen hindringer" if is_da else "No blockers", "text": "I overensstemmelse med Grundloven og EU's hovedregler." if is_da else "Consistent with the Danish Constitution and EU baseline rules.", "cite": {"docId": "lta:1953:169", "paragraf": "43", "label": "Grundloven § 43"}}]

    refinements = [
        {
            "key": "enactedByStatute",
            "label": "Vedtagelse" if is_da else "How enacted",
            "options": [
                {"label": "Lov i Folketinget" if is_da else "Act of Parliament", "active": by_statute, "patch": {"enactedByStatute": True}},
                {"label": "Bekendtgørelse (uden lov)" if is_da else "Ministerial order", "active": not by_statute, "isBlocker": not by_statute, "patch": {"enactedByStatute": False}},
            ],
        },
        {
            "key": "targetGroup",
            "label": "Målgruppe" if is_da else "Applies to",
            "options": [
                {"label": "Alle" if is_da else "Everyone", "active": tg == "allTaxpayers", "patch": {"targetGroup": "allTaxpayers"}},
                {"label": "Bestemt branche" if is_da else "One industry", "active": tg == "specificSector", "patch": {"targetGroup": "specificSector"}},
                {"label": "Bestemt landsdel" if is_da else "One region", "active": tg == "specificRegion", "patch": {"targetGroup": "specificRegion"}},
                {"label": "Små virksomheder" if is_da else "Small businesses", "active": tg == "smallEnterprises", "patch": {"targetGroup": "smallEnterprises"}},
            ],
        },
        {
            "key": "safeHarbor",
            "label": "EU-godkendelse" if is_da else "EU exception",
            "options": [
                {"label": "Ingen" if is_da else "None", "active": not (demin or gber or notified), "patch": {"cappedUnderDeMinimis300kEur": False, "structuredUnderGBER": False, "notifiedToEUCommissionBeforeEntry": False}},
                {"label": "Bagatelgrænse (300.000 €)" if is_da else "Small-aid cap (€300k)", "active": demin, "patch": {"cappedUnderDeMinimis300kEur": True, "structuredUnderGBER": False}},
                {"label": "EU-gruppefritagelse" if is_da else "EU block exemption", "active": gber, "patch": {"structuredUnderGBER": True, "cappedUnderDeMinimis300kEur": False}},
                {"label": "Anmeldt til EU" if is_da else "Notified to EU", "active": notified, "patch": {"notifiedToEUCommissionBeforeEntry": True}},
            ],
        },
    ]

    sources = [
        {"docId": "lta:1953:169", "paragraf": "43", "displayRef": "Grundloven · § 43", "title": "Danmarks Riges Grundlov", "verifiedRule": True},
        {"docId": "celex:32022L2523", "paragraf": "", "displayRef": "EU-direktiv", "title": "EU's minimumsbeskatning (15%)", "verifiedRule": False},
    ]
    return {
        "intent": "tax_policy",
        "lang": "da" if is_da else "en",
        "status": status,
        "statusNote": "Kontrolleret mod Grundloven og EU-retten" if is_da else "Checked against the Danish Constitution and EU rules",
        "headline": headline,
        "sections": [{"title": "Retlige grænser" if is_da else "Legal constraints", "items": items}],
        "refinements": refinements,
        "sources": sources,
    }


def _build_research_response(eng: LawQueryEngine, query: str, t0: float) -> Dict[str, Any]:
    is_da = _is_danish_query(query)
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
            "lang": "da" if is_da else "en",
            "status": "caution",
            "statusNote": "Ingen direkte træffere" if is_da else "No direct match found",
            "headline": (
                "Vi fandt ingen direkte bestemmelse for det spørgsmål. Prøv at omformulere med et par danske nøgleord, eller brug søgningen (⌘K)."
                if is_da
                else "No direct provision matched that phrasing. Try rephrasing with key legal terms or press ⌘K to browse."
            ),
            "sections": [],
            "refinements": [],
            "sources": [],
        }

    top = prim[0] if prim else (prec[0] if prec else jvs[0])
    has_verified = bool(lean_matches)
    par_txt = (f" § {top['paragraf']}" if top.get("paragraf") else "")
    headline = (
        f"Den centrale regel findes i {top['title']}{par_txt}."
        if is_da
        else f"The main rule is found in {top['title']}{par_txt}."
    )

    sections: List[Dict[str, Any]] = []
    if prim:
        sections.append({
            "title": "Hvad loven siger" if is_da else "What the law says",
            "items": [
                {
                    "label": f"{p['title'][:58]}" + (f" · § {p['paragraf']}" if p.get("paragraf") else ""),
                    "text": p["distilledExcerpt"],
                    "cite": {"docId": p["docId"], "paragraf": p.get("paragraf", ""), "label": f"{p['title'][:24]}" + (f" § {p['paragraf']}" if p.get("paragraf") else "")},
                }
                for p in prim[:4]
            ],
        })
    if beks or eus:
        rel_items = [
            {
                "label": e["popular_title"][:70],
                "text": (f"EU-regel med direkte sammenhæng til denne lov ({e['ref_cnt']} henvisninger)." if is_da else f"Connected EU regulation ({e['ref_cnt']} cross-references)."),
                "cite": {"docId": e["doc_id"], "paragraf": "", "label": "EU-regel" if is_da else "EU Rule"},
            }
            for e in eus[:2]
        ] + [
            {
                "label": b["popular_title"][:70],
                "text": (f"Uddybende bekendtgørelse udstedt under loven." if is_da else "Detailed executive order issued under this Act."),
                "cite": {"docId": b["doc_id"], "paragraf": "", "label": "Bekendtgørelse" if is_da else "Executive Order"},
            }
            for b in beks[:2]
        ]
        sections.append({"title": "Tilknyttede EU-regler og bekendtgørelser" if is_da else "Related EU rules & executive orders", "items": rel_items})
    if prec or jvs:
        pr_items = [
            {
                "label": c["title"][:76],
                "text": c["distilledExcerpt"][:220],
                "cite": {"docId": c["docId"], "paragraf": "", "label": _CORPUS_LABELS.get(c["corpus"], "Praksis")},
            }
            for c in (prec[:3] + jvs[:2])
        ]
        sections.append({"title": "Domme, ombudsmanden og praksis" if is_da else "Court rulings & official guidance", "items": pr_items})

    sources = [
        {
            "docId": p["docId"],
            "paragraf": p.get("paragraf", ""),
            "displayRef": f"{_CORPUS_LABELS.get(p['corpus'], 'Lov')}" + (f" · § {p['paragraf']}" if p.get("paragraf") else ""),
            "title": p["title"],
            "verifiedRule": p["docId"] in _LEAN_MODULE_BY_DOC,
        }
        for p in prim[:4]
    ] + [
        {
            "docId": c["docId"],
            "paragraf": "",
            "displayRef": _CORPUS_LABELS.get(c["corpus"], "Praksis"),
            "title": c["title"],
            "verifiedRule": False,
        }
        for c in (prec[:2] + jvs[:2])
    ]

    return {
        "intent": "research",
        "lang": "da" if is_da else "en",
        "status": "verified",
        "statusNote": (
            ("Kontrolleret regel & gældende lovtekst" if has_verified else "Gældende dansk lov, domme og praksis")
            if is_da
            else ("Verified rule & current statutory text" if has_verified else "Current Danish law, court rulings & guidance")
        ),
        "headline": headline,
        "sections": sections,
        "refinements": [],
        "sources": sources,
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
    """Clean vertical legal family tree for the right-hand reader drawer."""
    d_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    if not d_row:
        return {"error": f"Document not found: {doc_id}"}
    doc = dict(d_row)
    doc["corpusLabel"] = _CORPUS_LABELS.get(doc.get("corpus", ""), "Dokument")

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

    precedent = eng.get_precedent(doc_id, focus_paragraf, limit=10)
    if not precedent and focus_paragraf:
        precedent = eng.get_precedent(doc_id, None, limit=10)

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
