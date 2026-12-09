#!/usr/bin/env python3
"""Phase 3 Harvester: Fetch full HTML text for pre-2007 metadata-only Danish statutes & BEKs.

Retsinformation.dk's `/xml` ELI endpoint omits `<DokumentIndhold>` for pre-2007 legislation
(including *Danmarks Riges Grundlov* 1953, *Statsskatteloven* 1922, and 2,660+ other in-force
statutes and executive orders). However, Retsinformation's official public document API
(`POST https://www.retsinformation.dk/api/document/<eli-path>` with `{"isRawHtml": false}`)
returns the complete structured `documentHtml` (with `<DIV CLASS=KAPITEL>`, `<DIV CLASS=PARAGRAPH>`,
`<P CLASS=STK>`, etc.) plus structured metadata.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "html_pre2007"
API_BASE = "https://www.retsinformation.dk/api/document/"


def doc_id_to_slug(doc_id: str) -> str:
    return doc_id.replace(":", "_")


def eli_to_api_path(eli: str, doc_id: str) -> str:
    if eli:
        # e.g. https://www.retsinformation.dk/eli/lta/1953/169 -> eli/lta/1953/169
        if "retsinformation.dk/" in eli:
            return eli.split("retsinformation.dk/", 1)[1].lstrip("/")
        return eli.lstrip("/")
    parts = doc_id.split(":")
    if len(parts) == 3:
        ns, year, num = parts
        return f"eli/{ns}/{year}/{num}"
    return ""


def collect_meta_only_targets(statutes_only: bool = False) -> List[Tuple[str, str, str]]:
    """Return list of (doc_id, api_path, corpus_kind) for all docs with hasBody == False
    (or missing `<DokumentIndhold>` in `data/xml_statutes/`)."""
    targets: List[Tuple[str, str, str]] = []
    seen = set()
    files = [("corpus_statutes.jsonl", "statute")]
    if not statutes_only:
        files.append(("corpus_bekendtgorelser.jsonl", "bek"))
    for fname, kind in files:
        p = ROOT / "data" / fname
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                doc_id = d["docId"]
                if doc_id in seen:
                    continue
                # Check if XML lacks DokumentIndhold OR corpus hasBody is False
                slug = doc_id_to_slug(doc_id)
                xml_dir = "xml_statutes" if kind == "statute" else "xml_bekendtgorelser"
                xml_p = ROOT / "data" / xml_dir / f"{slug}.xml"
                needs_html = not d.get("hasBody")
                if not needs_html and xml_p.exists():
                    # Quick byte check: if XML doesn't contain <DokumentIndhold, it needs HTML fallback
                    if b"<DokumentIndhold" not in xml_p.read_bytes():
                        needs_html = True
                if not needs_html:
                    continue
                seen.add(doc_id)
                api_path = eli_to_api_path(d.get("eli", ""), doc_id)
                targets.append((doc_id, api_path, kind))
    return targets


def fetch_one(item: Tuple[str, str, str], force: bool = False) -> Tuple[str, str, int, str]:
    doc_id, api_path, kind = item
    slug = doc_id_to_slug(doc_id)
    html_path = OUT_DIR / f"{slug}.html"
    meta_path = OUT_DIR / f"{slug}.meta.json"
    if not force and html_path.exists() and html_path.stat().st_size > 0:
        return (doc_id, "cached", html_path.stat().st_size, "")

    url = API_BASE + api_path
    payload = json.dumps({"isRawHtml": False}).encode("utf-8")
    headers = {
        "User-Agent": "lean-danish-law/0.3 (+https://github.com/UALNT/lean-danish-law)",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    last_err = ""
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, data=payload, method="POST", headers=headers)
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            doc = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})
            html = doc.get("documentHtml") or ""
            meta = {
                "docId": doc_id,
                "kind": kind,
                "apiPath": api_path,
                "id": doc.get("id"),
                "accessionNumber": doc.get("accessionNumber"),
                "title": doc.get("title"),
                "shortName": doc.get("shortName"),
                "popularTitle": doc.get("popularTitle"),
                "isHistorical": doc.get("isHistorical"),
                "euReferenceGroups": doc.get("euReferenceGroups"),
                "htmlBytes": len(html.encode("utf-8")),
            }
            html_path.write_text(html, encoding="utf-8")
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            status = "ok" if len(html) > 100 else "empty"
            return (doc_id, status, len(html), "")
        except Exception as exc:
            last_err = str(exc)
            time.sleep(0.5 * (2 ** attempt))
    return (doc_id, "error", 0, last_err)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--statutes-only", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    targets = collect_meta_only_targets(statutes_only=args.statutes_only)
    if args.limit > 0:
        targets = targets[: args.limit]
    n_statutes = sum(1 for _, _, k in targets if k == "statute")
    n_beks = sum(1 for _, _, k in targets if k == "bek")
    print(f"Fetching pre-2007 full HTML for {len(targets)} meta-only instruments ({n_statutes} statutes + {n_beks} BEK/AND)...")

    t0 = time.time()
    counts: Dict[str, int] = {"ok": 0, "cached": 0, "empty": 0, "error": 0}
    total_bytes = 0
    errors: List[Tuple[str, str]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(fetch_one, item, args.force) for item in targets]
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            doc_id, status, nbytes, err = fut.result()
            counts[status] = counts.get(status, 0) + 1
            total_bytes += nbytes
            if status == "error":
                errors.append((doc_id, err))
            if idx % 250 == 0 or idx == len(targets):
                elapsed = time.time() - t0
                print(
                    f"  [{idx}/{len(targets)}] ok={counts['ok']} cached={counts['cached']} "
                    f"empty={counts['empty']} err={counts['error']} ({total_bytes / 1e6:.1f} MB, {elapsed:.1f}s)",
                    flush=True,
                )

    if errors:
        print(f"First 10 errors ({len(errors)} total):")
        for doc_id, err in errors[:10]:
            print(f"  {doc_id}: {err}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
