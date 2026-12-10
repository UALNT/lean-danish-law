#!/usr/bin/env python3
"""Pakke 2: Live Export Compliance, Sanctions Screening & Destination Tariff Intelligence.

Bridges the "ukendte ud af landet" (export destination) gap alongside our Danish + EU legal corpus:
  1. Official Sanctions Screening (`screen_sanctions`):
     - European Commission Financial Sanctions File (EU FSF)
     - US Treasury OFAC Specially Designated Nationals (SDN)
     Cached locally under `data/trade_intel/` with SHA-256 digest & UTC timestamp for auditability.
  2. Live Destination Tariff & Trade-Lane Lookup (`lookup_destination_tariff`):
     - UK Gov Trade Tariff API v2 (`trade-tariff.service.gov.uk`)
     - USITC Harmonized Tariff Schedule REST API (`hts.usitc.gov`)
     - EU Access2Markets + TARIC deep links for 120+ destinations
     - Deterministic CBAM (`celex:32023R0956`) & EUDR (`celex:32023R1115`) HS-code screening
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
INTEL_DIR = ROOT / "data" / "trade_intel"
EU_FSF_PATH = INTEL_DIR / "eu_fsf.csv"
OFAC_SDN_PATH = INTEL_DIR / "ofac_sdn.csv"
META_PATH = INTEL_DIR / "sanctions_meta.json"

EU_FSF_URL = "https://webgate.ec.europa.eu/fsd/fsf/public/files/csvFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw"
OFAC_SDN_URL = "https://www.treasury.gov/ofac/downloads/sdn.csv"

# Deterministic HS chapter/heading triggers for EU CBAM (2023/956 Annex I) & EUDR (2023/1115 Annex I)
_CBAM_PREFIXES = ("72", "7301", "7302", "7303", "7304", "7305", "7306", "7307", "7308", "7309", "7310", "7311", "7318", "7326", "76", "2523", "280410", "2808", "2814", "283421", "3102", "3105", "2716")
_EUDR_PREFIXES = ("0102", "0201", "0202", "4101", "4104", "0901", "1801", "1802", "1803", "1804", "1805", "1806", "120710", "1511", "151321", "151329", "4001", "4005", "4006", "4007", "4008", "4010", "4011", "4012", "4013", "4015", "4016", "1201", "120810", "1507", "2304", "44", "47", "48", "49", "940161", "940169", "940191", "940330", "940340", "940350", "940360", "940391")

_SANCTIONS_MEM: Optional[List[Dict[str, str]]] = None


def refresh_sanctions_cache(force: bool = False) -> Dict[str, Any]:
    """Download & SHA-256-stamp official EU FSF + US OFAC SDN lists."""
    global _SANCTIONS_MEM
    INTEL_DIR.mkdir(parents=True, exist_ok=True)
    meta: Dict[str, Any] = json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.exists() else {}

    for key, url, path in (
        ("eu_fsf", EU_FSF_URL, EU_FSF_PATH),
        ("ofac_sdn", OFAC_SDN_URL, OFAC_SDN_PATH),
    ):
        if not force and path.exists() and path.stat().st_size > 10000:
            if key not in meta:
                raw = path.read_bytes()
                meta[key] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "url": url}
            continue
        req = urllib.request.Request(url, headers={"User-Agent": "lean-danish-law/1.0"})
        raw = urllib.request.urlopen(req, timeout=45).read()
        path.write_bytes(raw)
        meta[key] = {
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "fetchedUtc": datetime.now(timezone.utc).isoformat(),
            "url": url,
        }

    META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    _SANCTIONS_MEM = None
    return meta


def _load_sanctions_index() -> List[Dict[str, str]]:
    global _SANCTIONS_MEM
    if _SANCTIONS_MEM is not None:
        return _SANCTIONS_MEM
    if not EU_FSF_PATH.exists() or not OFAC_SDN_PATH.exists():
        try:
            refresh_sanctions_cache(force=False)
        except Exception:
            pass

    rows: List[Dict[str, str]] = []
    # 1. Parse official EU FSF semicolon-delimited CSV
    if EU_FSF_PATH.exists():
        seen_eu: set[str] = set()
        raw = EU_FSF_PATH.read_text(encoding="utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(raw), delimiter=";")
        for r in reader:
            name = (r.get("NameAlias_WholeName") or "").strip()
            if not name:
                continue
            ref = (r.get("Entity_EU_ReferenceNumber") or r.get("Entity_LogicalId") or "").strip()
            key = f"{ref}|{name.lower()}"
            if key in seen_eu:
                continue
            seen_eu.add(key)
            rows.append({
                "list": "EU_FSF",
                "id": ref,
                "name": name,
                "name_low": name.lower(),
                "type": (r.get("Entity_SubjectType_ClassificationCode") or "").strip(),
                "program": (r.get("Entity_Regulation_Programme") or "").strip(),
                "regulation": (r.get("Entity_Regulation_NumberTitle") or "").strip(),
                "country": (r.get("Address_CountryIso2Code") or r.get("Citizenship_CountryIso2Code") or "").strip(),
                "remark": (r.get("Entity_Remark") or "")[:200].strip(),
            })

    # 2. Parse official US Treasury OFAC SDN CSV
    if OFAC_SDN_PATH.exists():
        raw = OFAC_SDN_PATH.read_text(encoding="utf-8", errors="replace")
        for r in csv.reader(io.StringIO(raw)):
            if len(r) < 4:
                continue
            uid = r[0].strip()
            name = r[1].strip()
            if not name or name == "-0-":
                continue
            sdn_type = r[2].strip() if r[2].strip() != "-0-" else "entity"
            prog = r[3].strip() if r[3].strip() != "-0-" else ""
            rem = r[11].strip() if len(r) > 11 and r[11].strip() != "-0-" else ""
            rows.append({
                "list": "US_OFAC_SDN",
                "id": f"OFAC-{uid}",
                "name": name,
                "name_low": name.lower(),
                "type": sdn_type,
                "program": prog,
                "regulation": "US 31 CFR (OFAC SDN)",
                "country": "",
                "remark": rem[:200],
            })

    _SANCTIONS_MEM = rows
    return rows


_CORP_SUFFIXES = frozenset({
    "aps", "as", "ab", "ag", "gmbh", "inc", "ltd", "llc", "co", "corp", "company",
    "export", "import", "trading", "holding", "holdings", "group", "international",
    "europe", "pao", "ooo", "jsc", "pjsc", "sa", "bv", "nv", "oy", "sp", "plc",
})


def screen_sanctions(query: str, country: Optional[str] = None, limit: int = 15) -> Dict[str, Any]:
    """Deterministic sub-25ms screening against official EU FSF + US OFAC SDN lists."""
    q = query.strip()
    if not q:
        return {"error": "Missing entity/person name to screen"}
    toks = [t.lower() for t in re.findall(r"[A-Za-zÆØÅæøå0-9]{2,}", q)]
    if not toks:
        return {"error": "Query too short"}
    core_toks = [t for t in toks if t not in _CORP_SUFFIXES]
    core_pats = [re.compile(rf"\b{re.escape(t)}\b") for t in core_toks] if core_toks else []
    rows = _load_sanctions_index()
    q_low = q.lower()
    ctry = (country or "").strip().upper()

    scored: List[tuple[int, Dict[str, str]]] = []
    for r in rows:
        nl = r["name_low"]
        if ctry and r["country"] and r["country"].upper() != ctry:
            continue
        if q_low == nl:
            scored.append((100, r))
        elif q_low in nl:
            scored.append((85, r))
        elif all(t in nl for t in toks):
            scored.append((75, r))
        elif core_pats and (len(core_toks) >= 2 or len(core_toks[0]) >= 6) and all(p.search(nl) for p in core_pats):
            scored.append((70, r))
        elif len(toks) >= 2 and sum(1 for t in toks if t in nl) >= max(2, len(toks) - 1):
            scored.append((55, r))

    scored.sort(key=lambda x: (-x[0], x[1]["list"], x[1]["name"]))
    # Deduplicate multilingual alias rows by (list, id) and interleave EU_FSF + US_OFAC_SDN
    dedup_eu: List[tuple[int, Dict[str, str]]] = []
    dedup_us: List[tuple[int, Dict[str, str]]] = []
    seen_ids: set[tuple[str, str]] = set()
    for sc, r in scored:
        key = (r["list"], r["id"])
        if key in seen_ids:
            continue
        seen_ids.add(key)
        if r["list"] == "US_OFAC_SDN":
            dedup_us.append((sc, r))
        else:
            dedup_eu.append((sc, r))

    interleaved: List[tuple[int, Dict[str, str]]] = []
    max_len = max(len(dedup_eu), len(dedup_us))
    for i in range(max_len):
        if i < len(dedup_eu):
            interleaved.append(dedup_eu[i])
        if i < len(dedup_us):
            interleaved.append(dedup_us[i])

    lim = min(max(1, limit), 30)
    hits = [
        {
            "score": sc,
            "list": r["list"],
            "id": r["id"],
            "name": r["name"],
            "type": r["type"],
            "program": r["program"],
            "regulation": r["regulation"],
            "country": r["country"],
            "remark": r["remark"],
        }
        for sc, r in interleaved[:lim]
    ]
    meta = json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.exists() else {}
    return {
        "query": q,
        "countryFilter": ctry or None,
        "indexedRecords": len(rows),
        "matchCount": len(interleaved),
        "rawAliasMatches": len(scored),
        "euFsfMatches": len(dedup_eu),
        "ofacSdnMatches": len(dedup_us),
        "riskAlert": len(scored) > 0,
        "matches": hits,
        "sources": {
            k: {"sha256": v.get("sha256", "")[:16], "fetchedUtc": v.get("fetchedUtc")}
            for k, v in meta.items()
        },
        "note": "Screening covers official EU Financial Sanctions File (EU FSF) & US Treasury OFAC SDN. Always verify exact identity, ownership (50% rule), and end-use before release.",
    }


def classify_eu_export_triggers(hs_code: str) -> Dict[str, Any]:
    digits = re.sub(r"\D", "", hs_code)
    cbam = any(digits.startswith(p) for p in _CBAM_PREFIXES)
    eudr = any(digits.startswith(p) for p in _EUDR_PREFIXES)
    return {
        "hsDigits": digits,
        "cbamCandidate": cbam,
        "cbamCitation": "celex:32023R0956 (CBAM Annex I)" if cbam else None,
        "eudrCandidate": eudr,
        "eudrCitation": "celex:32023R1115 (EUDR Annex I)" if eudr else None,
    }


def lookup_destination_tariff(hs_code: str, destination: str = "GB") -> Dict[str, Any]:
    """Query live UK Trade Tariff API v2, USITC HTS REST API, or EU Access2Markets for export destinations."""
    digits = re.sub(r"\D", "", hs_code)
    if len(digits) < 4:
        return {"error": "Provide at least a 4-digit HS heading (e.g. 7208, 720810, 7208100000)."}
    dest = destination.strip().upper()
    if dest == "UK":
        dest = "GB"
    if dest == "USA":
        dest = "US"

    hs6 = digits[:6]
    hs10 = digits.ljust(10, "0")[:10]
    triggers = classify_eu_export_triggers(digits)

    result: Dict[str, Any] = {
        "hsCode": hs_code,
        "hs6": hs6,
        "destination": dest,
        "euOriginTriggers": triggers,
        "access2MarketsUrl": f"https://trade.ec.europa.eu/access-to-markets/en/results?product={hs6}&origin=DK&destination={dest}",
        "euTaricUrl": f"https://ec.europa.eu/taxation_customs/dds2/taric/measures.jsp?Lang=da&Taric={hs10}",
        "liveData": None,
    }

    if dest == "GB":
        # Live UK Gov Trade Tariff API v2
        url = (
            f"https://www.trade-tariff.service.gov.uk/api/v2/commodities/{hs10}"
            if len(digits) >= 8
            else f"https://www.trade-tariff.service.gov.uk/api/v2/headings/{digits[:4]}"
        )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "lean-danish-law/1.0", "Accept": "application/json"})
            data = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
            attrs = (data.get("data") or {}).get("attributes") or {}
            inc = data.get("included") or []
            duty_exprs = [
                x["attributes"].get("formatted_base") or x["attributes"].get("base")
                for x in inc
                if x.get("type") == "duty_expression" and (x.get("attributes") or {}).get("base")
            ]
            measure_types = sorted({
                (x.get("attributes") or {}).get("description", "")
                for x in inc
                if x.get("type") == "measure_type" and (x.get("attributes") or {}).get("description")
            })
            result["liveData"] = {
                "authority": "UK Trade Tariff API v2 (GOV.UK)",
                "endpoint": url,
                "goodsNomenclatureId": attrs.get("goods_nomenclature_item_id") or hs10,
                "description": attrs.get("formatted_description") or attrs.get("description") or "",
                "dutyExpressionsSample": list(dict.fromkeys(duty_exprs))[:8],
                "measureTypes": measure_types[:12],
            }
        except Exception as exc:
            result["liveData"] = {"authority": "UK Trade Tariff API v2", "endpoint": url, "error": str(exc)}

    elif dest == "US":
        # Live USITC Harmonized Tariff Schedule REST API
        kw = f"{digits[:4]}.{digits[4:6]}" if len(digits) >= 6 else digits[:4]
        url = f"https://hts.usitc.gov/reststop/search?keyword={urllib.parse.quote(kw)}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "lean-danish-law/1.0", "Accept": "application/json"})
            items = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
            matches = [
                {
                    "htsno": x.get("htsno") or "",
                    "description": x.get("description") or "",
                    "generalRate": x.get("general") or "",
                    "specialRate": x.get("special") or "",
                    "otherRate": x.get("other") or "",
                    "units": x.get("units") or [],
                }
                for x in (items or [])[:10]
            ]
            result["liveData"] = {
                "authority": "USITC Harmonized Tariff Schedule REST API",
                "endpoint": url,
                "matchCount": len(items or []),
                "entries": matches,
            }
        except Exception as exc:
            result["liveData"] = {"authority": "USITC HTS API", "endpoint": url, "error": str(exc)}
    else:
        result["liveData"] = {
            "authority": "EU Access2Markets (120+ destinations)",
            "note": f"Use Access2Markets URL for live destination tariffs, RoO & SPS/technical requirements for DK -> {dest} (HS {hs6}).",
        }

    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Live EU/US Sanctions Screening & Export Destination Tariff Lookup.")
    ap.add_argument("--refresh-sanctions", action="store_true")
    ap.add_argument("--screen", type=str, help="Screen an entity/person name against EU FSF + US OFAC SDN")
    ap.add_argument("--tariff", nargs=2, metavar=("HS_CODE", "DEST_ISO2"), help="Lookup live destination tariff (e.g. 7208100000 GB)")
    args = ap.parse_args()

    if args.refresh_sanctions:
        print(json.dumps(refresh_sanctions_cache(force=True), indent=2))
    if args.screen:
        print(json.dumps(screen_sanctions(args.screen), indent=2, ensure_ascii=False))
    if args.tariff:
        print(json.dumps(lookup_destination_tariff(args.tariff[0], args.tariff[1]), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
