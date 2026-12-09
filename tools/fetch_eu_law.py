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
from typing import Dict, List, Tuple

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
    r"forordning\s*\((?:EU|EF|EØF|Euratom)(?:,\s*Euratom)?\)\s*(?:nr\.\s*)?(\d{1,4})/(\d{2,4})",
    re.IGNORECASE,
)
_DIR_RE = re.compile(
    r"direktiv\s*(?:\((?:EU|EF|EØF)\)\s*)?(\d{2,4})/(\d{1,4})(?:/(?:EU|EF|EØF))?",
    re.IGNORECASE,
)


def _to_celex(kind: str, a: str, b: str) -> str | None:
    ai, bi = int(a), int(b)
    if 1957 <= ai <= 2030:
        yr, num = ai, bi
    elif 1957 <= bi <= 2030:
        yr, num = bi, ai
    elif 57 <= ai <= 99:
        yr, num = 1900 + ai, bi
    elif 57 <= bi <= 99:
        yr, num = 1900 + bi, ai
    else:
        return None
    if num <= 0 or num > 9999:
        return None
    return f"3{yr}{kind}{num:04d}"


def discover_top_cited_celex(top_n: int = 100) -> Dict[str, int]:
    counts: collections.Counter = collections.Counter()
    for xml_dir in [ROOT / "data" / "xml_statutes"]:
        if not xml_dir.exists():
            continue
        for p in xml_dir.glob("*.xml"):
            txt = p.read_text(encoding="utf-8", errors="replace")
            for m in _REG_RE.finditer(txt):
                c = _to_celex("R", m.group(1), m.group(2))
                if c:
                    counts[c] += 1
            for m in _DIR_RE.finditer(txt):
                c = _to_celex("L", m.group(1), m.group(2))
                if c:
                    counts[c] += 1
    selected: Dict[str, int] = {}
    for c in CORE_EU_INSTRUMENTS:
        selected[c] = counts.get(c, 0)
    for c, cnt in counts.most_common(top_n):
        if c not in selected:
            selected[c] = cnt
    return selected


def celex_to_filename(celex: str) -> str:
    return celex.replace("/", "_")


def fetch_one_celex(celex: str, force: bool = False) -> Tuple[str, str, str, int, str]:
    fname = celex_to_filename(celex) + ".xhtml"
    out_path = OUT_DIR / fname
    if not force and out_path.exists() and out_path.stat().st_size > 200:
        return (celex, "cached", "dan", out_path.stat().st_size, "")

    encoded = urllib.parse.quote(celex, safe="")
    url = f"https://publications.europa.eu/resource/celex/{encoded}"
    last_err = ""
    for lang in ("dan", "eng"):
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "Accept": "application/xhtml+xml, text/html",
                        "Accept-Language": lang,
                        "User-Agent": "lean-danish-law/0.4 (+https://github.com/UALNT/lean-danish-law)",
                    },
                )
                with urllib.request.urlopen(req, timeout=25) as resp:
                    raw = resp.read()
                if len(raw) > 200:
                    out_path.write_bytes(raw)
                    return (celex, "ok", lang, len(raw), "")
                last_err = f"tiny response ({len(raw)} bytes) for {lang}"
            except Exception as exc:
                last_err = str(exc)
                if "404" in last_err or "406" in last_err:
                    break
                time.sleep(0.5 * (2 ** attempt))
    return (celex, "error", "", 0, last_err)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=110)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    selected = discover_top_cited_celex(top_n=args.top)
    print(f"Fetching {len(selected)} EU instruments (Danish Cellar XHTML) from publications.europa.eu ...")

    t0 = time.time()
    catalog: List[Dict] = []
    counts = {"ok": 0, "cached": 0, "error": 0}
    total_bytes = 0
    errors: List[Tuple[str, str]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(fetch_one_celex, c, args.force): c for c in selected}
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            celex, status, lang, nbytes, err = fut.result()
            counts[status] = counts.get(status, 0) + 1
            total_bytes += nbytes
            if status in ("ok", "cached"):
                catalog.append({
                    "celex": celex,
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
    INDEX_PATH.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {INDEX_PATH.relative_to(ROOT)} ({len(catalog)} EU instruments ready)")
    if errors:
        print(f"Errors ({len(errors)}): {errors[:10]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
