#!/usr/bin/env python3
"""Gap #3 Harvester + Docling Converter: Recover all remaining `has_body=0` Danish documents.

Run with `.venv-docling/bin/python tools/fetch_meta_only_docling.py`.
Queries `data/danish_law.sqlite` for every `statute`, `bek`, `extra_danish`, and `fob` document
with `has_body = 0`, fetches full `documentHtml` from Retsinformation's public `POST /api/document/<eli>`
endpoint (plus any embedded `.pdf` links), filters out Faroese/Greenlandic off-site placeholders,
and converts every recovered document into structured Markdown via IBM Docling.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import html as html_lib
import json
import re
import sqlite3
import threading
import time
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from docling.datamodel.base_models import DocumentStream, InputFormat
from docling.document_converter import DocumentConverter

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "danish_law.sqlite"
OUT_DIR = ROOT / "data" / "html_extra_pre2007"
INDEX_PATH = ROOT / "data" / "recovered_meta_index.json"
API_BASE = "https://www.retsinformation.dk/api/document/"

_OFFSITE_CUE = "ikke tilgængeligt på retsinformation.dk"
_PDF_RE = re.compile(r'href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\']', re.IGNORECASE)
_TLS = threading.local()


def _get_converter() -> DocumentConverter:
    conv = getattr(_TLS, "conv", None)
    if conv is None:
        conv = DocumentConverter(allowed_formats=[InputFormat.HTML, InputFormat.PDF])
        _TLS.conv = conv
    return conv


def eli_to_api_path(eli: str, doc_id: str) -> str:
    if eli and "retsinformation.dk/" in eli:
        return eli.split("retsinformation.dk/", 1)[1].lstrip("/")
    parts = doc_id.split(":")
    if len(parts) == 3:
        return f"eli/{parts[0]}/{parts[1]}/{parts[2]}"
    return ""


def recover_one(item: Tuple[str, str, str], force: bool = False) -> Tuple[str, Optional[Dict[str, Any]]]:
    doc_id, corpus, eli = item
    slug = doc_id.replace(":", "_").replace("/", "_")
    md_path = OUT_DIR / f"{slug}.md"
    meta_path = OUT_DIR / f"{slug}.json"
    if not force and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("status") == "recovered" and md_path.exists():
                return ("cached", meta)
            if meta.get("status") in ("offsite_fo_gl", "empty"):
                return (meta["status"], None)
        except Exception:
            pass

    api_path = eli_to_api_path(eli, doc_id)
    if not api_path:
        return ("err", None)

    req = urllib.request.Request(
        API_BASE + api_path,
        data=b'{"isRawHtml":false}',
        headers={
            "Content-Type": "application/json",
            "User-Agent": "lean-danish-law/1.0",
            "Accept": "application/json",
        },
    )
    payload: Optional[Dict[str, Any]] = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = json.loads(r.read().decode("utf-8"))
                payload = raw[0] if isinstance(raw, list) and raw else (raw if isinstance(raw, dict) else None)
            break
        except Exception:
            if attempt == 2:
                return ("err", None)
            time.sleep(0.4 * (attempt + 1))

    if not payload:
        return ("empty", None)

    doc_html = payload.get("documentHtml") or ""
    plain_probe = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", doc_html)).split())

    if _OFFSITE_CUE in plain_probe.lower():
        meta_path.write_text(json.dumps({"doc_id": doc_id, "status": "offsite_fo_gl"}), encoding="utf-8")
        return ("offsite_fo_gl", None)

    md = ""
    # Check for embedded PDFs if HTML body is minimal
    pdf_links = _PDF_RE.findall(doc_html)
    if len(plain_probe) < 200 and pdf_links:
        pdf_url = pdf_links[0]
        if pdf_url.startswith("/"):
            pdf_url = "https://www.retsinformation.dk" + pdf_url
        try:
            pdf_bytes = urllib.request.urlopen(
                urllib.request.Request(pdf_url, headers={"User-Agent": "lean-danish-law/1.0"}), timeout=25
            ).read()
            conv = _get_converter()
            res = conv.convert(DocumentStream(name=f"{slug}.pdf", stream=BytesIO(pdf_bytes)))
            md = res.document.export_to_markdown().strip()
        except Exception:
            md = ""

    if not md and len(plain_probe) >= 60:
        wrapped = ('<!DOCTYPE html><html lang="da"><body>' + doc_html + "</body></html>").encode("utf-8", "replace")
        try:
            conv = _get_converter()
            res = conv.convert(DocumentStream(name=f"{slug}.html", stream=BytesIO(wrapped)))
            md = res.document.export_to_markdown().strip()
        except Exception:
            md = plain_probe

    if len(md) < 60:
        meta_path.write_text(json.dumps({"doc_id": doc_id, "status": "empty"}), encoding="utf-8")
        return ("empty", None)

    md_path.write_text(md, encoding="utf-8")
    meta = {
        "doc_id": doc_id,
        "corpus": corpus,
        "status": "recovered",
        "md_file": f"{slug}.md",
        "chars": len(md),
        "used_pdf": bool(pdf_links and len(plain_probe) < 200),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return ("ok", meta)


def main() -> int:
    ap = argparse.ArgumentParser(description="Recover pre-2007 meta-only Danish documents with Docling.")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT doc_id, corpus, eli FROM documents "
        "WHERE has_body = 0 AND corpus IN ('statute', 'bek', 'extra_danish', 'fob') "
        "ORDER BY CASE corpus WHEN 'statute' THEN 1 WHEN 'bek' THEN 2 WHEN 'fob' THEN 3 ELSE 4 END, year DESC"
    ).fetchall()
    conn.close()

    if args.limit > 0:
        rows = rows[: args.limit]
    print(f"[meta-docling] targeting {len(rows):,} has_body=0 Danish docs ({args.workers} Docling workers) ...", flush=True)

    t0 = time.time()
    counts = {"ok": 0, "cached": 0, "offsite_fo_gl": 0, "empty": 0, "err": 0}
    recovered: List[Dict[str, Any]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(recover_one, r, args.force) for r in rows]
        for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            st, meta = fut.result()
            counts[st] = counts.get(st, 0) + 1
            if meta:
                recovered.append(meta)
            if i % 500 == 0 or i == len(rows):
                print(
                    f"  [meta-docling] {i:,}/{len(rows):,} recovered={len(recovered):,} "
                    f"(ok={counts['ok']:,} cached={counts['cached']:,}) offsite_fo_gl={counts['offsite_fo_gl']:,} "
                    f"empty={counts['empty']:,} err={counts['err']:,} ({time.time() - t0:.1f}s)",
                    flush=True,
                )

    INDEX_PATH.write_text(json.dumps(recovered, ensure_ascii=False, indent=1), encoding="utf-8")
    tot_mb = sum(r["chars"] for r in recovered) / 1e6
    print(
        f"[meta-docling] DONE! Recovered {len(recovered):,}/{len(rows):,} docs ({tot_mb:.1f} MB text; "
        f"{counts['offsite_fo_gl']:,} Faroese/Greenlandic off-site) -> {INDEX_PATH.relative_to(ROOT)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
