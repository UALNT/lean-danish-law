#!/usr/bin/env python3
"""Diagnostic clusterer for the lean-danish-law verification flywheel.

Analyzes every `missing` and `targetRepealed` finding in `reports/audit.json`
against the raw LexDania XML to separate:
  1. Systematic parser / Danish citation grammar bugs
  2. Out-of-corpus external laws (missing aliases, EU, Phase 2 bekendtgørelser, repealed acts)
  3. Pre-LexDania / malformed legacy XML acts
  4. Genuine dangling / repealed-target drafting defects in Danish statutes
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path

from lex_dania import build_alias_table, parse_lexdania_xml

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    audit = json.loads((ROOT / "reports" / "audit.json").read_text(encoding="utf-8"))
    missing = audit["missingFindings"]
    index = json.loads((ROOT / "data" / "statutes_index.json").read_text(encoding="utf-8"))
    aliases = build_alias_table(index)
    xml_dir = ROOT / "data" / "xml_statutes"

    print(f"Total missing findings: {len(missing)}")
    print("By (scope, targetKind):", collections.Counter((m["scope"], m["targetKind"]) for m in missing).most_common())

    # Top source acts with missing findings
    top_src = collections.Counter(m["act"] for m in missing).most_common(15)
    print("\nTop 15 source acts by missing count:")
    for slug, cnt in top_src:
        title = next((m["actTitle"] for m in missing if m["act"] == slug), slug)
        print(f"  {slug:16s} {cnt:4d}  {title[:65]}")

    # Top target acts in cross_act missing findings
    cross_missing = [m for m in missing if m["scope"] == "cross_act"]
    print(f"\nCross-act missing: {len(cross_missing)}")
    for slug, cnt in collections.Counter(m["targetAct"] for m in cross_missing).most_common(12):
        print(f"  target={slug:16s} {cnt:4d}")

    # Inspect actual sentence context for top buckets by (scope, targetKind)
    act_cache = {}

    def get_stk_text(slug: str, pid: str, snum: int) -> str:
        if slug not in act_cache:
            act_cache[slug] = parse_lexdania_xml(xml_dir / f"{slug}.xml", slug, slug, "", aliases)
        act = act_cache[slug]
        for p in act.paragraffer:
            if p.id == pid:
                for s in p.stykker:
                    if s.num == snum:
                        return s.text
        return ""

    # Bucket heuristics on surrounding text
    buckets = collections.Counter()
    bucket_samples = collections.defaultdict(list)

    for m in missing:
        txt = get_stk_text(m["act"], m["paragraf"], m["stk"])
        raw = m["raw"]
        pos = txt.find(raw)
        before = txt[max(0, pos - 60) : pos] if pos >= 0 else ""
        after = txt[pos + len(raw) : pos + len(raw) + 80] if pos >= 0 else ""

        if not re.match(r"^\d", m["paragraf"]):
            b = "legacy_non_numeric_paragraf_id"
        elif m["scope"] == "cross_act":
            if m["targetKind"] == "nummer":
                b = "cross_act_missing_nummer"
            elif m["targetKind"] == "stk":
                b = "cross_act_missing_stk"
            elif m["targetKind"] == "kapitel":
                b = "cross_act_missing_kapitel"
            else:
                b = "cross_act_missing_paragraf"
        elif m["targetKind"] == "kapitel":
            b = "internal_missing_kapitel"
        elif re.search(r"\b(?:tidligere|ophævede|gamle|hidtidige|ældre)\b", before, re.I):
            b = "historical_prior_law_ref"
        elif re.search(r"\bi\s+[a-zæøå]", after, re.I) and "i denne lov" not in after.lower():
            b = "missed_trailing_external_act"
        elif re.search(r"lov(?:ens|s)?\s*$", before, re.I) or re.search(r"bekendtgørels(?:e|en|ens)\s*$", before, re.I):
            b = "missed_preceding_external_act"
        elif m["targetKind"] == "nummer":
            b = "internal_missing_nummer"
        elif m["targetKind"] == "stk":
            b = "internal_missing_stk"
        else:
            b = "internal_missing_paragraf"

        buckets[b] += 1
        if len(bucket_samples[b]) < 5:
            bucket_samples[b].append((m["act"], f"§ {m['paragraf']} stk.{m['stk']}", raw, f"...{before}[{raw}]{after}..."))

    print("\n=== Root-Cause Buckets ===")
    for b, cnt in buckets.most_common():
        print(f"\n[{b}] count={cnt}")
        for slug, loc, raw, ctx in bucket_samples[b]:
            print(f"  {slug} {loc}: {ctx[:155]}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
