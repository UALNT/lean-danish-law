#!/usr/bin/env python3
"""Phase 4 Harvester: Fetch EU Regulations, Directives, and Treaties cited by Danish law
directly from the EU Publications Office Cellar REST API (`https://publications.europa.eu/resource/celex/<CELEX>`)
in official Danish (`Accept-Language: dan`, with `eng` fallback).
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "xml_eu"
INDEX_PATH = ROOT / "data" / "eu_index.json"

# Core EU treaties, tax/state-aid, digital, financial, and constitutional instruments
# directly relevant to Danish law & ThesisTester.lean
CORE_EU_INSTRUMENTS: Dict[str, str] = {
    "12016E/TXT": "Traktaten om Den Europæiske Unions funktionsmåde (TEUF)",
    "12016M/TXT": "Traktaten om Den Europæiske Union (TEU)",
    "12016P/TXT": "Den Europæiske Unions charter om grundlæggende rettigheder",
    "32016R0679": "Databeskyttelsesforordningen (GDPR)",
    "32022L2523": "Minimumsbeskatningsdirektivet (EU Pillar Two 15%)",
    "32006L0112": "Momsdirektivet (EU VAT Directive)",
    "32003L0096": "Energibeskatningsdirektivet (EU Energy Tax Directive)",
    "32014R0651": "Generel gruppefritagelsesforordning (GBER State Aid)",
    "32023R2831": "De minimis-forordningen (EU State Aid €300k/3yr)",
    "32015R1589": "Statsstøtteprocedureforordningen (State Aid Procedural Reg)",
    "32011L0096": "Moder-/datterselskabsdirektivet",
    "32003L0049": "Rente-/royaltydirektivet",
    "32009L0133": "Fusionsskattedirektivet",
    "32016L1164": "Direktivet om bekæmpelse af skatteundgåelse (ATAD)",
    "32011L0016": "Direktivet om administrativt samarbejde på beskatningsområdet (DAC)",
    "32024R1689": "Forordningen om kunstig intelligens (EU AI Act)",
    "32022R2065": "Forordningen om digitale tjenester (DSA)",
    "32022R1925": "Forordningen om digitale markeder (DMA)",
    "32022L2555": "NIS 2-direktivet om cybersikkerhed",
    "32022R2554": "DORA-forordningen om digital operationel modstandsdygtighed",
    "32023R1114": "MiCA-forordningen om markeder for kryptoaktiver",
    "32013R0575": "Kapitalkravsforordningen (CRR)",
    "32013L0036": "Kapitalkravsdirektivet (CRD IV)",
    "32015L0849": "Hvidvaskdirektivet (AMLD)",
    "32014L0065": "MiFID II-direktivet",
    "32014R0600": "MiFIR-forordningen",
    "32016L0680": "Retshåndhævelsesdirektivet (LED)",
    "32002L0058": "e-Databeskyttelsesdirektivet (ePrivacy)",
    "32014L0024": "Udbudsdirektivet (Public Procurement)",
    "32013R0952": "EU-toldkodeksen (Union Customs Code)",
}

_REG_RE = re.compile(
    r"forordning\s*\((?P<org>EU|EF|EØF|Euratom)(?:,\s*Euratom)?\)\s*(?P<nr>nr\.\s*)?(?P<a>\d{1,4})/(?P<b>\d{2,4})",
    re.IGNORECASE,
)
_DIR_RE = re.compile(
    r"direktiv\s*(?:\((?:EU|EF|EØF)\)\s*)?(?P<a>\d{2,4})/(?P<b>\d{1,4})(?:/(?:EU|EF|EØF))?",
    re.IGNORECASE,
)


def _to_celex(kind: str, a: str, b: str, *, has_nr: bool = False, org: str = "EU") -> str | None:
    from lex_dania import _pair_to_celex
    return _pair_to_celex(kind, a, b, has_nr=has_nr, org=org)


def discover_top_cited_celex(top_n: int = 100, include_beks: bool = False) -> Dict[str, int]:
    counts: collections.Counter = collections.Counter()
    dirs = [ROOT / "data" / "xml_statutes"]
    if include_beks:
        dirs.append(ROOT / "data" / "xml_bekendtgorelser")
    for xml_dir in dirs:
        if not xml_dir.exists():
            continue
        for p in xml_dir.glob("*.xml"):
            txt = p.read_text(encoding="utf-8", errors="replace")
            for m in _REG_RE.finditer(txt):
                c = _to_celex("R", m.group("a"), m.group("b"), has_nr=bool(m.group("nr")), org=m.group("org"))
                if c:
                    counts[c] += 1
            for m in _DIR_RE.finditer(txt):
                c = _to_celex("L", m.group("a"), m.group("b"))
                if c:
                    counts[c] += 1
    selected: Dict[str, int] = {}
    for c in CORE_EU_INSTRUMENTS:
        selected[c] = counts.get(c, 0)
    limit = len(counts) if top_n <= 0 else top_n
    for c, cnt in counts.most_common(limit):
        if c not in selected:
            selected[c] = cnt
    return selected


def query_cellar_consolidations_and_status(celex_list: List[str]) -> Dict[str, Dict[str, Any]]:
    """Batch-query EU Publications Office Cellar SPARQL for:
      1. Real `inForce` status (`cdm:resource_legal_in-force`) — fixes Opus R3 #16!
      2. Latest consolidated CELEX (`0YYYY...` via `cdm:act_consolidated_based_on_resource_legal`) — fixes Opus R3 #2!
    """
    info: Dict[str, Dict[str, Any]] = {c: {"inForce": True, "consolidatedCelex": None} for c in celex_list}
    # Batch in chunks of 45 to keep SPARQL URLs concise and fast
    for i in range(0, len(celex_list), 45):
        chunk = [c for c in celex_list[i : i + 45] if "/" not in c]
        if not chunk:
            continue
        vals = " ".join(f'"{c}"^^<http://www.w3.org/2001/XMLSchema#string>' for c in chunk)
        q = (
            "PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>\n"
            "SELECT ?base (SAMPLE(?inf) AS ?inforce) (MAX(?cons) AS ?latest) WHERE {\n"
            f"  VALUES ?base {{ {vals} }}\n"
            "  ?w cdm:resource_legal_id_celex ?base .\n"
            "  OPTIONAL { ?w cdm:resource_legal_in-force ?inf . }\n"
            "  OPTIONAL { ?cw cdm:act_consolidated_based_on_resource_legal ?w . ?cw cdm:resource_legal_id_celex ?cons . }\n"
            "} GROUP BY ?base"
        )
        url = "https://publications.europa.eu/webapi/rdf/sparql?query=" + urllib.parse.quote(q)
        try:
            req = urllib.request.Request(
                url,
                headers={"Accept": "application/sparql-results+json", "User-Agent": "lean-danish-law/0.5"},
            )
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.loads(r.read().decode("utf-8"))
            for b in data.get("results", {}).get("bindings", []):
                base = b["base"]["value"]
                inf = b.get("inforce", {}).get("value")
                latest = b.get("latest", {}).get("value")
                if base in info:
                    if inf is not None:
                        info[base]["inForce"] = (inf in ("1", "true", "True"))
                    if latest:
                        info[base]["consolidatedCelex"] = latest
        except Exception as exc:
            print(f"  [warn] SPARQL batch {i} failed ({exc}); falling back to base CELEX", flush=True)
    return info


def celex_to_filename(celex: str) -> str:
    return celex.replace("/", "_")


def fetch_one_celex(
    celex: str,
    consolidated_celex: Optional[str] = None,
    force: bool = False,
) -> Tuple[str, str, str, str, int, str]:
    """Fetch latest consolidated XHTML if available, falling back to original OJ CELEX."""
    fname = celex_to_filename(celex) + ".xhtml"
    out_path = OUT_DIR / fname
    if not force and out_path.exists() and out_path.stat().st_size > 200:
        return (celex, "cached", consolidated_celex or celex, "dan", out_path.stat().st_size, "")

    targets = [c for c in (consolidated_celex, celex) if c]
    last_err = ""
    for target_celex in targets:
        encoded = urllib.parse.quote(target_celex, safe="")
        url = f"https://publications.europa.eu/resource/celex/{encoded}"
        for lang in ("dan", "eng"):
            for attempt in range(3):
                try:
                    req = urllib.request.Request(
                        url,
                        headers={
                            "Accept": "application/xhtml+xml, text/html",
                            "Accept-Language": lang,
                            "User-Agent": "lean-danish-law/0.5 (+https://github.com/UALNT/lean-danish-law)",
                        },
                    )
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        raw = resp.read()
                    if len(raw) > 200:
                        out_path.write_bytes(raw)
                        return (celex, "ok", target_celex, lang, len(raw), "")
                    last_err = f"tiny response ({len(raw)} bytes) for {target_celex}/{lang}"
                except Exception as exc:
                    last_err = str(exc)
                    if "404" in last_err or "406" in last_err:
                        break
                    time.sleep(0.5 * (2 ** attempt))
    return (celex, "error", celex, "", 0, last_err)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=120, help="Top N cited EU acts (0 = ALL cited EU acts)")
    ap.add_argument("--include-beks", action="store_true", help="Also scan BEKH/ANDH XMLs for EU CELEX citations")
    ap.add_argument("--index-path", type=str, default=str(INDEX_PATH), help="Output catalog JSON path")
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--consolidated", action="store_true", default=True)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_index_path = Path(args.index_path)
    selected = discover_top_cited_celex(top_n=args.top, include_beks=args.include_beks)
    print(f"Querying EU Cellar SPARQL for latest consolidations & in-force status of {len(selected)} EU instruments ...", flush=True)
    meta_map = query_cellar_consolidations_and_status(list(selected.keys()))
    n_cons = sum(1 for v in meta_map.values() if v["consolidatedCelex"])
    n_rep = sum(1 for v in meta_map.values() if not v["inForce"])
    print(f"  SPARQL resolved: {n_cons}/{len(selected)} have consolidated versions, {n_rep} marked repealed (in-force=0)", flush=True)

    t0 = time.time()
    catalog: List[Dict] = []
    counts = {"ok": 0, "cached": 0, "error": 0}
    total_bytes = 0
    errors: List[Tuple[str, str]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {
            ex.submit(fetch_one_celex, c, meta_map[c]["consolidatedCelex"], args.force): c
            for c in selected
        }
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            celex, status, fetched_celex, lang, nbytes, err = fut.result()
            counts[status] = counts.get(status, 0) + 1
            total_bytes += nbytes
            if status in ("ok", "cached"):
                in_force = meta_map[celex]["inForce"]
                catalog.append({
                    "celex": celex,
                    "fetchedCelex": fetched_celex,
                    "isConsolidated": fetched_celex != celex,
                    "inForce": in_force,
                    "status": "Valid" if in_force else "Repealed",
                    "docId": f"celex:{celex}",
                    "filename": celex_to_filename(celex) + ".xhtml",
                    "language": lang,
                    "danishCitations": selected[celex],
                    "popularTitle": CORE_EU_INSTRUMENTS.get(celex, ""),
                    "bytes": nbytes,
                })
            else:
                errors.append((celex, err))
            if idx % 25 == 0 or idx == len(selected):
                print(
                    f"  [{idx}/{len(selected)}] ok={counts['ok']} cached={counts['cached']} "
                    f"err={counts['error']} ({total_bytes / 1e6:.1f} MB, {time.time() - t0:.1f}s)",
                    flush=True,
                )

    catalog.sort(key=lambda x: (-x["danishCitations"], x["celex"]))
    out_index_path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out_index_path} ({len(catalog)} EU instruments ready)")
    if errors:
        print(f"Errors ({len(errors)}): {errors[:10]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
