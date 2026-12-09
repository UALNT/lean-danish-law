#!/usr/bin/env python3
"""Gap #2 Harvester + Docling Converter: Skatteministeriet's live *Den Juridiske Vejledning* (`info.skat.dk`).

Run with `.venv-docling/bin/python tools/fetch_skat_jv.py`.
Auto-discovers the live edition's `data-id` and `data-childrenCount` from `info.skat.dk/data.aspx?oid=124`,
downloads every section from `WEBsrv/treedata.ashx`, and converts HTML (including complex tax tables
and inline `retsinformation.dk/eli/...` links) into clean Markdown via IBM Docling.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import html as html_lib
import json
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from docling.datamodel.base_models import DocumentStream, InputFormat
from docling.document_converter import DocumentConverter

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "skat_jv"
INDEX_PATH = ROOT / "data" / "skat_index.json"
ROOT_URL = "https://info.skat.dk/data.aspx?oid=124"
TREE_URL = "https://info.skat.dk/WEBsrv/treedata.ashx?id={pid}&lang=DA&jura=1"

_H1_RE = re.compile(
    r'<h1[^>]*title=["\']oid:\s*(\d+),\s*vid:\s*(\d+)["\'][^>]*>(.*?)</h1>',
    re.IGNORECASE | re.DOTALL,
)
_SECTION_CODE_RE = re.compile(r"^([A-J]\.[A-Z](?:\.[0-9A-Za-z.]+)?)\b")

_TLS = threading.local()


def _get_converter() -> DocumentConverter:
    conv = getattr(_TLS, "conv", None)
    if conv is None:
        conv = DocumentConverter(allowed_formats=[InputFormat.HTML])
        _TLS.conv = conv
    return conv


def discover_edition() -> Tuple[int, int, str]:
    req = urllib.request.Request(ROOT_URL, headers={"User-Agent": "Mozilla/5.0 (lean-danish-law/1.0)"})
    body = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    m_id = re.search(r'id="treeindexjs"[^>]*data-id="(\d+)"', body, re.I)
    m_cnt = re.search(r'id="treeindexjs"[^>]*data-childrenCount="(\d+)"', body, re.I)
    m_name = re.search(r'id="treeindexjs"[^>]*data-name="([^"]+)"', body, re.I)
    start_pid = int(m_id.group(1)) if m_id else 4982442
    count = int(m_cnt.group(1)) if m_cnt else 9288
    name = html_lib.unescape(m_name.group(1)) if m_name else "Den juridiske vejledning"
    return (start_pid, count, name)


def fetch_and_convert_one(pid: int, edition: str, force: bool = False) -> Tuple[str, Optional[Dict[str, Any]]]:
    md_path = OUT_DIR / f"{pid}.md"
    meta_path = OUT_DIR / f"{pid}.json"
    if not force and md_path.exists() and meta_path.exists():
        try:
            return ("cached", json.loads(meta_path.read_text(encoding="utf-8")))
        except Exception:
            pass

    url = TREE_URL.format(pid=pid)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (lean-danish-law/1.0)",
            "Referer": ROOT_URL,
            "Accept": "text/html,*/*",
        },
    )
    raw: bytes = b""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
            break
        except Exception:
            if attempt == 2:
                return ("err", None)
            time.sleep(0.5 * (attempt + 1))

    if len(raw) < 120:
        return ("empty", None)

    html_str = raw.decode("utf-8", "replace")
    m_h1 = _H1_RE.search(html_str)
    oid = int(m_h1.group(1)) if m_h1 else pid
    vid = int(m_h1.group(2)) if m_h1 else 0
    raw_title = html_lib.unescape(re.sub(r"<[^>]+>", " ", m_h1.group(3))) if m_h1 else f"JV section {pid}"
    title = " ".join(raw_title.split())
    m_code = _SECTION_CODE_RE.match(title)
    sec_code = m_code.group(1) if m_code else f"pid_{pid}"

    # Convert HTML -> clean Markdown with IBM Docling
    from io import BytesIO

    wrapped = b'<!DOCTYPE html><html lang="da"><body>' + raw + b"</body></html>"
    try:
        conv = _get_converter()
        doc_res = conv.convert(DocumentStream(name=f"{pid}.html", stream=BytesIO(wrapped)))
        md = doc_res.document.export_to_markdown().strip()
    except Exception:
        # Clean text fallback if malformed HTML causes parser hiccup
        md = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", html_str)).split())

    if len(md) < 40:
        return ("empty", None)

    md_path.write_text(md, encoding="utf-8")
    entry = {
        "doc_id": f"skat:jv:{sec_code.lower()}",
        "pid": pid,
        "oid": oid,
        "vid": vid,
        "section_code": sec_code,
        "title": title,
        "edition": edition,
        "url": f"https://info.skat.dk/data.aspx?oid={oid}",
        "md_file": f"{pid}.md",
        "chars": len(md),
    }
    meta_path.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")
    return ("ok", entry)


def main() -> int:
    ap = argparse.ArgumentParser(description="Scrape & Docling-convert Skatteministeriet Den Juridiske Vejledning.")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--limit", type=int, default=0, help="0 = all sections")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    start_pid, count, edition = discover_edition()
    total = count + 1
    if args.limit > 0:
        total = min(total, args.limit)
    pids = list(range(start_pid, start_pid + total))
    print(f"[skat-jv] discovered `{edition}`: pids {start_pid}..{start_pid + total - 1} ({len(pids):,} sections, {args.workers} Docling workers)", flush=True)

    t0 = time.time()
    ok = cached = empty = err = 0
    entries: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(fetch_and_convert_one, pid, edition, args.force) for pid in pids]
        for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            status, entry = fut.result()
            if status == "ok":
                ok += 1
            elif status == "cached":
                cached += 1
            elif status == "empty":
                empty += 1
            else:
                err += 1
            if entry is not None:
                # Disambiguate rare duplicate section codes by pid
                if entry["doc_id"] in seen_ids:
                    entry["doc_id"] = f"{entry['doc_id']}_{entry['pid']}"
                seen_ids.add(entry["doc_id"])
                entries.append(entry)
            if i % 500 == 0 or i == len(pids):
                print(
                    f"  [skat-jv] {i:,}/{len(pids):,} ok={ok:,} cached={cached:,} empty={empty:,} err={err:,} "
                    f"docs={len(entries):,} ({time.time() - t0:.1f}s)",
                    flush=True,
                )

    entries.sort(key=lambda e: e["pid"])
    INDEX_PATH.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    tot_mb = sum(e["chars"] for e in entries) / 1e6
    print(f"[skat-jv] DONE! Saved {len(entries):,} Docling-converted sections ({tot_mb:.1f} MB text) -> {INDEX_PATH.relative_to(ROOT)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
