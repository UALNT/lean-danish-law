#!/usr/bin/env python3
"""Discover and download ALL in-force Danish primary statutes (gældende love &
lovbekendtgørelser: LOVH + LBKH) from Retsinformation.dk as LexDania XML.

Uses Retsinformation's public document search endpoint to enumerate in-force acts
(`h=false`, `dt=10` LOVH + `dt=30` LBKH), saves `data/statutes_index.json`, and
downloads each act's official `/xml` representation into `data/xml_statutes/`.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

USER_AGENT = "lean-danish-law/0.2 (+https://github.com/UALNT/lean-danish-law; open-data LexDania harvester)"

# Retsinformation documentsearch type codes:
#   10 = Lov (LOVH) — primary acts
#   30 = Lovbekendtgørelse (LBKH) — consolidated acts
#   60 = Bekendtgørelse (BEKH) — executive orders (Phase 2)
DEFAULT_DOC_TYPES = [10, 30]


def http_get(url: str, timeout: int = 30, retries: int = 3) -> bytes:
    last_err: Exception = RuntimeError(f"Failed to fetch {url}")
    for attempt in range(retries):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json, application/xml, text/xml;q=0.9, */*;q=0.1",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        except Exception as exc:
            last_err = exc
            time.sleep(1.0 * (attempt + 1))
    raise last_err


def eli_to_slug_and_module(retsinfo_link: str, doc_id: int) -> Tuple[str, str]:
    """Convert `/eli/lta/2025/1294` -> (`lta_2025_1294`, `Lta_2025_1294`)."""
    m = re.match(r"^/eli/([a-z0-9]+)/(\d+)/([a-z0-9_-]+)$", retsinfo_link.strip().lower())
    if m:
        kind, year, num = m.group(1), m.group(2), re.sub(r"[^a-z0-9]", "_", m.group(3))
        slug = f"{kind}_{year}_{num}"
        mod = f"{kind.capitalize()}_{year}_{num}"
        return slug, mod
    slug = f"doc_{doc_id}"
    return slug, f"Doc_{doc_id}"


def fetch_search_page(dt: int, page: int, page_size: int) -> dict:
    url = f"https://www.retsinformation.dk/api/documentsearch?dt={dt}&h=false&ps={page_size}&page={page}"
    return json.loads(http_get(url).decode("utf-8-sig"))


def discover_documents(doc_types: List[int], page_size: int = 100) -> List[Dict]:
    """Enumerate all in-force documents for the given `dt` codes."""
    seen_links: Dict[str, Dict] = {}

    for dt in doc_types:
        first = fetch_search_page(dt, 0, page_size)
        total = int(first.get("resultCount", 0))
        page_count = int(first.get("pageCount", 1))
        docs0 = first.get("documents", [])
        print(f"[index] dt={dt}: resultCount={total}, pageCount={page_count}, p0={len(docs0)}", flush=True)

        # Verify whether API pagination is 0-based or 1-based by checking page 1 overlap
        start_page = 0
        if page_count > 1:
            second = fetch_search_page(dt, 1, page_size)
            docs1 = second.get("documents", [])
            ids0 = {d.get("id") for d in docs0}
            ids1 = {d.get("id") for d in docs1}
            if ids0 and ids0 == ids1:
                # 1-based pagination (p=0 and p=1 returned same first page)
                start_page = 1
                pages_docs = [docs1]
                remaining_pages = range(2, page_count + 1)
            else:
                start_page = 0
                pages_docs = [docs0, docs1]
                remaining_pages = range(2, page_count)
        else:
            pages_docs = [docs0]
            remaining_pages = range(0)

        for p in remaining_pages:
            data = fetch_search_page(dt, p, page_size)
            pages_docs.append(data.get("documents", []))

        added = 0
        for batch in pages_docs:
            for d in batch:
                link = (d.get("retsinfoLink") or "").strip()
                if not link or link in seen_links:
                    continue
                slug, mod = eli_to_slug_and_module(link, int(d.get("id", 0)))
                seen_links[link] = {
                    "id": d.get("id"),
                    "slug": slug,
                    "module": mod,
                    "eli": "https://www.retsinformation.dk" + link,
                    "retsinfoLink": link,
                    "shortName": d.get("shortName") or "",
                    "title": (d.get("title") or "").strip(),
                    "popularTitle": (d.get("popularTitle") or "").strip(),
                    "ressortName": d.get("ressortName") or "",
                    "documentType": d.get("documentType") or "",
                    "documentTypeEliCode": d.get("documentTypeEliCode") or "",
                    "offentliggoerelsesDato": d.get("offentliggoerelsesDato") or "",
                }
                added += 1
        print(f"[index] dt={dt}: start_page={start_page}, unique_added={added} (running total={len(seen_links)})", flush=True)

    # Sort deterministically by ELI link
    return sorted(seen_links.values(), key=lambda x: x["slug"])


def download_one(entry: Dict, out_dir: Path, force: bool = False) -> Tuple[str, str, int]:
    slug = entry["slug"]
    dest = out_dir / f"{slug}.xml"
    if dest.exists() and dest.stat().st_size > 100 and not force:
        return (slug, "cached", dest.stat().st_size)

    eli = entry["eli"].rstrip("/")
    for suffix in ("/xml", "/dan/xml"):
        try:
            data = http_get(eli + suffix, timeout=30, retries=3)
            if data.lstrip().startswith(b"<"):
                dest.write_bytes(data)
                return (slug, "fetched", len(data))
        except Exception:
            continue
    return (slug, "failed", 0)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch all in-force Danish statutes (LOVH + LBKH) as LexDania XML")
    parser.add_argument(
        "--doc-types",
        type=int,
        nargs="+",
        default=DEFAULT_DOC_TYPES,
        help="Retsinformation dt codes (default: 10 30 = LOVH + LBKH)",
    )
    parser.add_argument(
        "--index-out",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "statutes_index.json",
    )
    parser.add_argument(
        "--xml-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "xml_statutes",
    )
    parser.add_argument("--workers", type=int, default=8, help="Concurrent XML fetchers (default: 8)")
    parser.add_argument("--limit", type=int, default=0, help="Optional max documents to fetch (0 = all)")
    parser.add_argument("--reuse-index", action="store_true", help="Reuse existing statutes_index.json")
    parser.add_argument("--force", action="store_true", help="Re-download cached XML files")
    args = parser.parse_args()

    args.index_out.parent.mkdir(parents=True, exist_ok=True)
    args.xml_dir.mkdir(parents=True, exist_ok=True)

    if args.reuse_index and args.index_out.exists():
        entries = json.loads(args.index_out.read_text(encoding="utf-8"))
        print(f"[index] reused {len(entries)} entries from {args.index_out}")
    else:
        entries = discover_documents(args.doc_types)
        args.index_out.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[index] saved {len(entries)} entries to {args.index_out}")

    target_entries = entries[: args.limit] if args.limit > 0 else entries
    t0 = time.time()
    counts = {"cached": 0, "fetched": 0, "failed": 0}
    total_bytes = 0
    failed_slugs: List[str] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(download_one, e, args.xml_dir, args.force) for e in target_entries]
        for idx, fut in enumerate(concurrent.futures.as_completed(futs), start=1):
            slug, status, nbytes = fut.result()
            counts[status] += 1
            total_bytes += nbytes
            if status == "failed":
                failed_slugs.append(slug)
            if idx % 100 == 0 or idx == len(target_entries):
                elapsed = time.time() - t0
                print(
                    f"[fetch] {idx}/{len(target_entries)} "
                    f"(fetched={counts['fetched']} cached={counts['cached']} failed={counts['failed']}) "
                    f"{total_bytes / 1e6:.1f} MB in {elapsed:.1f}s",
                    flush=True,
                )

    if failed_slugs:
        print(f"[ERROR] {len(failed_slugs)} failed downloads: {failed_slugs[:20]}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
