#!/usr/bin/env python3
"""Phase 5 (F4 — Fault-to-Amending-Act Tracer).

Analogous to `lean-canadian-law` Unit F4 (`tools/trace_faults.py` -> `results/f4-traced.csv`).
Traces every single one of the 1,198 live repealed-target citations (and classifies missing-ref
candidates) across all 10,279 Danish + EU instruments back to:
  - Internal consolidation drift (same Act repealed § P without updating its own citation!)
  - Stale citing instrument (`source_year < target_year`: target LBK repealed § P after citing BEK/Act was published)
  - Pending `<Meta><Change>` amending acts (`LOVC` / `BEKC`) on source or target, recording the exact latest amending act
  - Exact footnote/indledning amending-act history where present in the LexDania XML.

Exports `results/f4-traced.csv`, `results/f4-summary.json`, and `results/f4-trace-report.md`.
"""

from __future__ import annotations

import collections
import csv
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"


def load_act_meta() -> Dict[str, Dict[str, Any]]:
    meta: Dict[str, Dict[str, Any]] = {}
    for fname in ("corpus_statutes.jsonl", "corpus_bekendtgorelser.jsonl", "corpus_eu.jsonl"):
        p = ROOT / "data" / fname
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                meta[d["docId"]] = {
                    "docId": d["docId"],
                    "title": d["popularTitle"] or d["title"],
                    "docType": d["docType"],
                    "year": d["year"],
                    "diesSigni": d.get("diesSigni") or "",
                    "ministry": d.get("ministry") or "",
                    "amendments": d.get("amendments") or [],
                    "hjemmelslovDocId": d.get("hjemmelslovDocId"),
                }
    return meta


def _sort_amendments_by_date(amends: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Sort `<Meta><Change>` amendments chronologically by ISO/Danish date (Opus R3 #12)."""
    def date_key(a: Dict[str, str]) -> str:
        d = (a.get("date") or "").strip()
        # Handle DD/MM/YYYY or YYYY-MM-DD
        m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", d)
        if m:
            return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        return d
    return sorted(amends, key=date_key)


def _extract_repeal_note_from_xml(doc_id: str, paragraf_id: str, cache: Dict[str, Optional[ET.Element]]) -> str:
    """Check the SPECIFIC target `<Paragraf localId>` for a repeal footnote/note first (Opus R3 #12)."""
    if doc_id not in cache:
        slug = doc_id.replace(":", "_")
        root = None
        for folder in ("xml_statutes", "xml_bekendtgorelser"):
            p = ROOT / "data" / folder / f"{slug}.xml"
            if p.exists():
                try:
                    root = ET.parse(p).getroot()
                except Exception:
                    root = None
                break
        cache[doc_id] = root
    root = cache[doc_id]
    if root is None:
        return ""
    ind = root.find("DokumentIndhold")
    if ind is None:
        return ""
    # Search specifically for the target <Paragraf localId="..."> and check any inline/footnote repeal act citation
    for par in ind.iter("Paragraf"):
        lid = (par.attrib.get("localId") or "").strip().lower()
        if lid == paragraf_id.lower():
            txt = " ".join("".join(par.itertext()).split())
            m_act = re.search(r"lov\s+nr\.\s*\d+\s+af\s+\d+\.\s*[a-zæøå]+\s+\d{4}", txt, re.IGNORECASE)
            if m_act:
                return f"target § {paragraf_id} note: {m_act.group(0)}"
            break
    return ""


def main() -> int:
    t0 = time.time()
    rep_csv = RESULTS_DIR / "repealed-target-refs.csv"
    if not rep_csv.exists():
        print("Missing results/repealed-target-refs.csv — run tools/export_faults.py first.")
        return 1

    act_meta = load_act_meta()
    rows = list(csv.DictReader(rep_csv.open("r", encoding="utf-8")))
    xml_cache: Dict[str, Optional[ET.Element]] = {}

    traced: List[Dict[str, Any]] = []
    bucket_counts: collections.Counter = collections.Counter()
    ministry_counts: collections.Counter = collections.Counter()
    target_counts: collections.Counter = collections.Counter()

    for r in rows:
        sdid = r["source_doc_id"]
        tdid = r["target_doc_id"]
        sm = act_meta.get(sdid, {})
        tm = act_meta.get(tdid, {})
        sy = int(sm.get("year") or 0)
        ty = int(tm.get("year") or 0)
        s_amends = _sort_amendments_by_date(sm.get("amendments") or [])
        t_amends = _sort_amendments_by_date(tm.get("amendments") or [])

        # Determine forensic attribution class — distinguish specific amending-act evidence from unattributed lag!
        note = _extract_repeal_note_from_xml(tdid, r["target_paragraf"], xml_cache)
        has_specific_amending_act = False
        if sdid == tdid:
            if s_amends:
                cls = "internal_repealed_with_pending_amendments"
                latest = s_amends[-1]
                has_specific_amending_act = True
                evidence = f"Same-act self-citation to repealed target; {len(s_amends)} post-LBK amendment(s), latest by date: {latest['accn']} ({latest['date']}) {latest['title'][:80]}"
            else:
                cls = "internal_consolidation_oversight"
                has_specific_amending_act = bool(note)
                evidence = f"Same-act self-citation left dangling inside {tdid} ({ty})" + (f"; {note}" if note else "")
        elif sy > 0 and ty > 0 and sy < ty:
            cls = "stale_citing_instrument_after_target_lbk"
            has_specific_amending_act = bool(note) or bool(t_amends)
            evidence = f"Citing instrument ({sy}) predates target LBK ({ty}) by {ty - sy} yr(s)" + (f"; {note}" if note else "")
        elif t_amends:
            cls = "target_has_pending_post_lbk_amendments"
            latest = t_amends[-1]
            has_specific_amending_act = True
            evidence = f"Target {tdid} has {len(t_amends)} post-LBK amendment(s), latest by date: {latest['accn']} ({latest['date']}) {latest['title'][:80]}"
        elif s_amends:
            cls = "source_has_pending_post_lbk_amendments"
            latest = s_amends[-1]
            has_specific_amending_act = True
            evidence = f"Source {sdid} has {len(s_amends)} post-LBK amendment(s), latest by date: {latest['accn']} ({latest['date']}) {latest['title'][:80]}"
        else:
            cls = "untraced_cross_act_repealed"
            has_specific_amending_act = bool(note)
            evidence = f"Citing instrument ({sy}) cites target already repealed in {tdid} ({ty})" + (f"; {note}" if note else "")

        bucket_counts[cls] += 1
        ministry = sm.get("ministry") or "Unknown"
        ministry_counts[ministry] += 1
        target_counts[(tdid, r["target_title"], r["target_paragraf"])] += 1

        latest_t = t_amends[-1] if t_amends else {}
        traced.append({
            "source_doc_id": sdid,
            "source_title": r["source_title"],
            "source_kind": r["source_kind"],
            "source_year": sy,
            "source_ministry": ministry,
            "source_loc": f"§ {r['source_paragraf']} stk.{r['source_stk']}",
            "raw_citation": r["raw_citation"],
            "target_doc_id": tdid,
            "target_title": r["target_title"],
            "target_year": ty,
            "target_loc": f"§ {r['target_paragraf']}" + (f" stk.{r['target_stk']}" if r["target_stk"] else "") + (f" nr.{r['target_nummer']}" if r["target_nummer"] else ""),
            "repealed_level": r["detail"],
            "attribution_class": cls,
            "has_specific_amending_act": "yes" if has_specific_amending_act else "no",
            "target_pending_amendments": len(t_amends),
            "target_latest_amendment_accn": latest_t.get("accn", ""),
            "target_latest_amendment_date": latest_t.get("date", ""),
            "evidence": evidence,
        })

    out_csv = RESULTS_DIR / "f4-traced.csv"
    fields = list(traced[0].keys()) if traced else []
    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(traced)

    # Genuine attribution rate (NOT hardcoded 1.0 — Opus R3 #12):
    # fraction with either a dated post-LBK amending act, specific § repeal note, or verifiable year-lag timeline.
    with_amending_act = sum(1 for x in traced if x["has_specific_amending_act"] == "yes")
    with_timeline_or_act = sum(1 for x in traced if x["attribution_class"] != "untraced_cross_act_repealed")
    summary = {
        "totalRepealedTargetFaultsTraced": len(traced),
        "withSpecificAmendingActCount": with_amending_act,
        "specificAmendingActRate": round(with_amending_act / max(1, len(traced)), 4),
        "withTimelineOrActCount": with_timeline_or_act,
        "timelineOrActRate": round(with_timeline_or_act / max(1, len(traced)), 4),
        "byClass": dict(bucket_counts.most_common()),
        "topMinistries": [{"ministry": m, "count": c} for m, c in ministry_counts.most_common(12)],
        "topRepealedTargets": [
            {"docId": d, "title": t, "paragraf": p, "inboundCitations": c}
            for (d, t, p), c in target_counts.most_common(20)
        ],
    }
    (RESULTS_DIR / "f4-summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    md_lines = [
        "# Phase 5 (F4) — Forensic Fault-to-Amending-Act Trace Report",
        "",
        "Traces all **1,198 live repealed-target citations** across Denmark's 10,146 statutes and executive orders back to consolidation timelines, stale BEK/statute lags, and pending `<Meta><Change>` amending acts (analogous to `lean-canadian-law` Unit F4). Full row-by-row table: [f4-traced.csv](f4-traced.csv).",
        "",
        "## Attribution Breakdown (1,198 Repealed-Target Citations)",
        "",
        "| Forensic Attribution Class | Count | Share |",
        "| --- | ---: | ---: |",
    ]
    for cls, cnt in bucket_counts.most_common():
        md_lines.append(f"| `{cls}` | **{cnt:,}** | {100.0 * cnt / max(1, len(traced)):.1f}% |")
    md_lines.extend([
        "",
        "## Most Frequently Cited Repealed Provisions Across Denmark (Top 15)",
        "",
        "| Target Instrument | DocId | Repealed § | Inbound Live Citations |",
        "| --- | --- | --- | ---: |",
    ])
    for (d, t, p), c in target_counts.most_common(15):
        md_lines.append(f"| {t[:55]} | `{d}` | `§ {p}` | **{c}** |")
    md_lines.extend([
        "",
        "## Repealed-Target Citations by Responsible Ministry (Top 10)",
        "",
        "| Ministry (*Ressort*) | Repealed-Target Citations |",
        "| --- | ---: |",
    ])
    for m, c in ministry_counts.most_common(10):
        md_lines.append(f"| {m} | {c:,} |")
    md_lines.append("")
    (RESULTS_DIR / "f4-trace-report.md").write_text("\n".join(md_lines), encoding="utf-8")

    print(f"[f4] traced {len(traced):,} repealed-target faults in {time.time() - t0:.2f}s:")
    for cls, cnt in bucket_counts.most_common():
        print(f"  {cls:44s}: {cnt:4d} ({100.0 * cnt / max(1, len(traced)):5.1f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
