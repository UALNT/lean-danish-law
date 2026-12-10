#!/usr/bin/env python3
"""Pakke 3 Harvester + Docling Converter: Danish SKM Court Judgments (`HR`, `ØLR`, `VLR`, `LR`, `BR`)
and Customs/VAT/Tax Tribunal Rulings (`LSR`, `SR`) cited across *Den Juridiske Vejledning 2026-2*.

Run with `.venv-docling/bin/python tools/fetch_skm_cases.py`.
Extracts unique `(oid, SKM-code)` references from `data/skat_jv/*.md`, fetches full official case
HTML from `https://info.skat.dk/data.aspx?oid=<oid>`, extracts the main judgment body, and converts
it cleanly to structured Markdown via IBM Docling.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import html as html_lib
import json
import re
import threading
import time
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from docling.datamodel.base_models import DocumentStream, InputFormat
from docling.document_converter import DocumentConverter

ROOT = Path(__file__).resolve().parent.parent
JV_DIR = ROOT / "data" / "skat_jv"
OUT_DIR = ROOT / "data" / "skm_cases"
INDEX_PATH = ROOT / "data" / "skm_cases_index.json"

_SKM_LINK_RE = re.compile(r"\[(SKM(\d{4})\.(\d+)\.([A-ZÆØÅ]+))\]\(data\.aspx\?oid=(\d+)", re.IGNORECASE)
_COURT_PRIORITY = {"HR": 0, "ØLR": 1, "VLR": 1, "LR": 1, "BR": 2, "LSR": 3, "SR": 4}
_TLS = threading.local()


def _get_converter() -> DocumentConverter:
    conv = getattr(_TLS, "conv", None)
    if conv is None:
        conv = DocumentConverter(allowed_formats=[InputFormat.HTML])
        _TLS.conv = conv
    return conv


def discover_skm_targets(courts_only: bool = True, max_docs: int = 5500) -> List[Dict[str, Any]]:
    """Harvest unique SKM court judgments + customs/VAT tribunal rulings from `data/skat_jv/*.md`."""
    found: Dict[str, Dict[str, Any]] = {}
    for md_p in sorted(JV_DIR.glob("*.md")):
        txt = md_p.read_text(encoding="utf-8", errors="replace")
        is_customs_or_vat = any(
            md_p.name.startswith(pref) for pref in ("4988", "4989", "4990")
        ) or ("F.A." in txt[:120] or "D.A." in txt[:120] or "C.K." in txt[:120])
        for m in _SKM_LINK_RE.finditer(txt):
            code, yr_s, num_s, body_s, oid = m.group(1), m.group(2), m.group(3), m.group(4).upper(), m.group(5)
            if oid not in found:
                found[oid] = {
                    "oid": oid,
                    "skm_code": code.upper(),
                    "year": int(yr_s),
                    "num": int(num_s),
                    "court": body_s,
                    "customs_vat": is_customs_or_vat,
                    "refs_in_jv": 1,
                }
            else:
                found[oid]["refs_in_jv"] += 1
                if is_customs_or_vat:
                    found[oid]["customs_vat"] = True

    items = list(found.values())
    if courts_only:
        # Keep ALL court judgments (HR, ØLR, VLR, LR, BR) + customs/VAT/Pillar2 LSR/SR rulings!
        items = [
            x for x in items
            if x["court"] in ("HR", "ØLR", "VLR", "LR", "BR")
            or (x["court"] in ("LSR", "SR") and x["customs_vat"])
        ]

    items.sort(key=lambda x: (_COURT_PRIORITY.get(x["court"], 9), -x["year"], -x["refs_in_jv"]))
    if max_docs > 0:
        items = items[:max_docs]
    return items


def extract_main_html(full_html: str) -> Tuple[str, str]:
    m_title = re.search(r"<title[^>]*>(.*?)</title>", full_html, re.I | re.S)
    title = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", m_title.group(1))).split()) if m_title else ""
    title = re.sub(r"\s*-\s*info\.skat\.dk\s*$", "", title, flags=re.I).strip()

    # Extract main content container on info.skat.dk (`id="content"` or `<main>` or `class="document"`)
    m_body = (
        re.search(r'<div[^>]+id=["\'](?:content|mainContent|ctl\d+_Content|documentContent)["\'][^>]*>([\s\S]*?)</div>\s*<!--', full_html, re.I)
        or re.search(r"<main[^>]*>([\s\S]*?)</main>", full_html, re.I)
        or re.search(r'<div[^>]+class=["\'][^"\']*(?:skts-content|document-content|main-content)[^"\']*["\'][^>]*>([\s\S]*?)</section>', full_html, re.I)
    )
    frag = m_body.group(1) if m_body else full_html
    # Strip nav/script/style boilerplate cleanly
    frag = re.sub(r"<(?:script|style|nav|header|footer)[^>]*>[\s\S]*?</(?:script|style|nav|header|footer)>", " ", frag, flags=re.I)
    return (title, frag)


def fetch_one_case(item: Dict[str, Any], force: bool = False) -> Tuple[str, Optional[Dict[str, Any]]]:
    oid = item["oid"]
    code = item["skm_code"]
    md_path = OUT_DIR / f"{oid}.md"
    meta_path = OUT_DIR / f"{oid}.json"
    if not force and md_path.exists() and meta_path.exists():
        try:
            return ("cached", json.loads(meta_path.read_text(encoding="utf-8")))
        except Exception:
            pass

    url = f"https://info.skat.dk/data.aspx?oid={oid}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (lean-danish-law/1.0)"})
    raw: bytes = b""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
            break
        except Exception:
            if attempt == 2:
                return ("err", None)
            time.sleep(0.4 * (attempt + 1))

    if len(raw) < 500:
        return ("empty", None)

    full_html = raw.decode("utf-8", "replace")
    title, frag = extract_main_html(full_html)
    if not title:
        title = code
    elif code.lower() not in title.lower():
        title = f"{code} — {title}"

    wrapped = ('<!DOCTYPE html><html lang="da"><body>' + frag + "</body></html>").encode("utf-8", "replace")
    try:
        conv = _get_converter()
        res = conv.convert(DocumentStream(name=f"{oid}.html", stream=BytesIO(wrapped)))
        md = res.document.export_to_markdown().strip()
    except Exception:
        md = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", frag)).split())

    # Trim recurring info.skat.dk top/footer navigation lines if present
    idx_skm = md.find(code)
    if 0 < idx_skm < 1500:
        md = md[idx_skm:]
    idx_print = md.rfind("Print aktuel side")
    if idx_print > 200:
        md = md[:idx_print].strip()

    if len(md) < 80:
        return ("empty", None)

    md_path.write_text(md, encoding="utf-8")
    entry = {
        "doc_id": f"skm:{item['year']}:{item['num']}:{item['court'].lower()}",
        "oid": oid,
        "skm_code": code,
        "court": item["court"],
        "year": item["year"],
        "title": title[:240],
        "url": url,
        "md_file": f"{oid}.md",
        "chars": len(md),
    }
    meta_path.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")
    return ("ok", entry)


def main() -> int:
    ap = argparse.ArgumentParser(description="Scrape & Docling-convert Danish SKM court judgments from info.skat.dk.")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--max-docs", type=int, default=5500)
    ap.add_argument("--all", action="store_true", help="Include all LSR/SR rulings (not just courts + customs/VAT)")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    targets = discover_skm_targets(courts_only=not args.all, max_docs=args.max_docs)
    print(f"[skm-cases] targeting {len(targets):,} Danish court/tribunal rulings ({args.workers} Docling workers) ...", flush=True)

    t0 = time.time()
    ok = cached = empty = err = 0
    entries: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(fetch_one_case, it, args.force) for it in targets]
        for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            st, entry = fut.result()
            if st == "ok": ok += 1
            elif st == "cached": cached += 1
            elif st == "empty": empty += 1
            else: err += 1
            if entry:
                if entry["doc_id"] in seen_ids:
                    entry["doc_id"] = f"{entry['doc_id']}_{entry['oid']}"
                seen_ids.add(entry["doc_id"])
                entries.append(entry)
            if i % 400 == 0 or i == len(targets):
                print(
                    f"  [skm-cases] {i:,}/{len(targets):,} ok={ok:,} cached={cached:,} empty={empty:,} err={err:,} "
                    f"saved={len(entries):,} ({time.time() - t0:.1f}s)",
                    flush=True,
                )

    entries.sort(key=lambda e: (-e["year"], e["skm_code"]))
    INDEX_PATH.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    tot_mb = sum(e["chars"] for e in entries) / 1e6
    print(f"[skm-cases] DONE! Saved {len(entries):,} Docling-converted Danish court/tribunal rulings ({tot_mb:.1f} MB) -> {INDEX_PATH.relative_to(ROOT)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
