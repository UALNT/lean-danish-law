#!/usr/bin/env python3
"""Generic, resumable, high-throughput Retsinformation.dk LexDania XML + HTML fallback harvester.

Supports Stage 1 (LOVC amending acts, DSKH, CIR circulars, VEJ guidelines, Skatteministeriets
store vejledninger, BKI international treaties, SKR/CIS/UDT) and Stage 3 (FOB Ombudsman
rulings, ADM administrative rulings, and recent Folketinget lovforslag LFF).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
UA = "lean-danish-law/0.6 (+https://github.com/UALNT/lean-danish-law)"


def link_to_slug(retsinfo_link: str, doc_id_fallback: int) -> str:
    parts = [p for p in retsinfo_link.strip("/").split("/") if p]
    # e.g. ['eli', 'lta', '2026', '123'] -> lta_2026_123
    # e.g. ['eli', 'fob', '2026', '1001'] -> fob_2026_1001
    # e.g. ['eli', 'ft', '202612L00111'] -> ft_202612L00111
    if len(parts) >= 2 and parts[0] == "eli":
        return "_".join(parts[1:])
    return f"doc_{doc_id_fallback}"


def fetch_catalog_for_dt(dt: int, historical: bool = False, max_docs: int = 0) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    page = 0
    ps = 100
    h_str = "true" if historical else "false"
    while True:
        url = f"https://www.retsinformation.dk/api/documentsearch?dt={dt}&h={h_str}&ps={ps}&page={page}&s=1"
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        last_err = ""
        payload = None
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    payload = json.loads(r.read().decode("utf-8"))
                break
            except Exception as exc:
                last_err = str(exc)
                time.sleep(0.5 * (2 ** attempt))
        if payload is None:
            print(f"  [warn] dt={dt} page={page} failed: {last_err}", flush=True)
            break
        batch = payload.get("documents") or []
        if not batch:
            break
        for d in batch:
            lnk = d.get("retsinfoLink") or ""
            if not lnk:
                continue
            slug = link_to_slug(lnk, int(d.get("id") or 0))
            docs.append({
                "id": d.get("id"),
                "dt": dt,
                "slug": slug,
                "eli": "https://www.retsinformation.dk" + lnk,
                "retsinfoLink": lnk,
                "shortName": d.get("shortName") or "",
                "title": d.get("title") or "",
                "popularTitle": d.get("popularTitle") or "",
                "ressortName": d.get("ressortName") or "",
                "documentType": d.get("documentType") or "",
                "documentTypeEliCode": d.get("documentTypeEliCode") or "",
                "offentliggoerelsesDato": d.get("offentliggoerelsesDato") or "",
            })
            if max_docs > 0 and len(docs) >= max_docs:
                return docs
        if len(batch) < ps:
            break
        page += 1
    return docs


def fetch_one_doc(entry: Dict[str, Any], out_dir: Path, force: bool = False) -> Tuple[str, str, int, str]:
    slug = entry["slug"]
    xml_path = out_dir / f"{slug}.xml"
    if not force and xml_path.exists() and xml_path.stat().st_size > 100:
        return (slug, "cached", xml_path.stat().st_size, "")

    url = entry["eli"].rstrip("/") + "/xml"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/xml"})
    last_err = ""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                raw = r.read()
            if len(raw) > 50:
                xml_path.write_bytes(raw)
                return (slug, "ok", len(raw), "")
            last_err = f"tiny xml ({len(raw)} bytes)"
        except Exception as exc:
            last_err = str(exc)
            if "404" in last_err:
                break
            time.sleep(0.4 * (2 ** attempt))
    return (slug, "error", 0, last_err)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="Bundle name (e.g. extra_danish, rulings, bills)")
    ap.add_argument("--dt", type=int, nargs="+", required=True, help="Retsinformation dt codes")
    ap.add_argument("--out-dir", required=True, help="Output directory relative to repo root")
    ap.add_argument("--index-path", required=True, help="Output index JSON path relative to repo root")
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--max-per-dt", type=int, default=0, help="Optional cap per dt code (0 = all)")
    ap.add_argument("--historical", action="store_true", help="Include historical (h=true)")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    out_dir = ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    index_path = ROOT / args.index_path

    t0 = time.time()
    all_entries: List[Dict[str, Any]] = []
    seen_slugs: set[str] = set()
    for dt in args.dt:
        entries = fetch_catalog_for_dt(dt, historical=args.historical, max_docs=args.max_per_dt)
        added = 0
        for e in entries:
            if e["slug"] not in seen_slugs:
                seen_slugs.add(e["slug"])
                all_entries.append(e)
                added += 1
        print(f"[{args.name}] catalog dt={dt}: {added:,} unique docs (running total {len(all_entries):,}, {time.time() - t0:.1f}s)", flush=True)

    index_path.write_text(json.dumps(all_entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[{args.name}] saved {index_path.relative_to(ROOT)} ({len(all_entries):,} entries). Downloading XMLs with {args.workers} workers ...", flush=True)

    t1 = time.time()
    counts = {"ok": 0, "cached": 0, "error": 0}
    total_bytes = 0
    errors: List[Tuple[str, str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(fetch_one_doc, e, out_dir, args.force) for e in all_entries]
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), 1):
            slug, st, nb, err = fut.result()
            counts[st] = counts.get(st, 0) + 1
            total_bytes += nb
            if st == "error":
                errors.append((slug, err))
            if idx % 500 == 0 or idx == len(all_entries):
                print(
                    f"  [{args.name}] {idx:,}/{len(all_entries):,} ok={counts['ok']:,} "
                    f"cached={counts['cached']:,} err={counts['error']} "
                    f"({total_bytes / 1e6:.1f} MB, {time.time() - t1:.1f}s)",
                    flush=True,
                )

    if errors:
        print(f"[{args.name}] first 10 errors ({len(errors)} total): {errors[:10]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
