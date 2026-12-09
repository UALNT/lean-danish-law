#!/usr/bin/env python3
"""Fetch official Danish legislation in LexDania XML format from Retsinformation.dk.

Uses European Legislation Identifier (ELI) URLs with `/xml` (open data under
ophavsretslovens § 9). Respects polite request pacing.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List

DEFAULT_ACTS: List[Dict[str, str]] = [
    {
        "slug": "grundloven",
        "module": "Grundloven",
        "name": "Danmarks Riges Grundlov",
        "eli": "https://www.retsinformation.dk/eli/lta/1953/169",
        "kind": "LOV",
    },
    {
        "slug": "forvaltningsloven",
        "module": "Forvaltningsloven",
        "name": "Forvaltningsloven",
        "eli": "https://www.retsinformation.dk/eli/lta/2014/433",
        "kind": "LBK",
    },
    {
        "slug": "offentlighedsloven",
        "module": "Offentlighedsloven",
        "name": "Offentlighedsloven",
        "eli": "https://www.retsinformation.dk/eli/lta/2020/145",
        "kind": "LBK",
    },
    {
        "slug": "straffeloven",
        "module": "Straffeloven",
        "name": "Straffeloven",
        "eli": "https://www.retsinformation.dk/eli/lta/2025/1294",
        "fallback_eli": "https://www.retsinformation.dk/eli/lta/2024/1145",
        "kind": "LBK",
    },
    {
        "slug": "databeskyttelsesloven",
        "module": "Databeskyttelsesloven",
        "name": "Databeskyttelsesloven",
        "eli": "https://www.retsinformation.dk/eli/lta/2024/289",
        "kind": "LBK",
    },
]

USER_AGENT = "lean-danish-law/0.1 (+https://github.com/UALNT/lean-danish-law; open-data LexDania fetcher)"


def fetch_xml(eli_url: str, timeout: int = 30) -> bytes:
    """Download XML for a given ELI URI, trying `/xml` then `/dan/xml`."""
    candidates = [
        eli_url.rstrip("/") + "/xml",
        eli_url.rstrip("/") + "/dan/xml",
    ]
    last_err: Exception = RuntimeError("No URL candidates tried")
    for url in candidates:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/xml, text/xml;q=0.9, */*;q=0.1",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                if data.lstrip().startswith(b"<"):
                    return data
                last_err = RuntimeError(f"Non-XML response from {url}")
        except urllib.error.URLError as exc:
            last_err = exc
    raise last_err


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch LexDania XML from Retsinformation.dk")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "xml",
        help="Output directory for downloaded XML files",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Polite delay in seconds between requests (default: 1.0)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download even if XML file already exists",
    )
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    manifest = []
    for idx, act in enumerate(DEFAULT_ACTS):
        dest = args.out_dir / f"{act['slug']}.xml"
        used_eli = act["eli"]

        if dest.exists() and not args.force:
            print(f"[cached] {act['slug']} -> {dest}")
            manifest.append({**act, "file": dest.name, "eli_used": used_eli})
            continue

        if idx > 0 and args.delay > 0:
            time.sleep(args.delay)

        print(f"[fetch]  {act['slug']} from {used_eli}/xml ...", flush=True)
        try:
            xml_bytes = fetch_xml(used_eli)
        except Exception as primary_err:
            fallback = act.get("fallback_eli")
            if not fallback:
                print(f"[ERROR]  {act['slug']}: {primary_err}", file=sys.stderr)
                return 1
            print(f"         primary failed ({primary_err}), trying fallback {fallback}/xml ...", flush=True)
            used_eli = fallback
            xml_bytes = fetch_xml(used_eli)

        dest.write_bytes(xml_bytes)
        print(f"[saved]  {dest} ({len(xml_bytes):,} bytes)")
        manifest.append({**act, "file": dest.name, "eli_used": used_eli})

    manifest_path = args.out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[done]   wrote manifest to {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
