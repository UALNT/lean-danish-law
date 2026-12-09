#!/usr/bin/env python3
"""Build the structured JSON Danish legal corpus (`data/corpus_statutes.json`)
for Lean 4 IO verification (`lake exe danish-law --audit-json ...`), plus
`reports/audit.md` and `reports/alias_collisions.json`.

Per adversarial review Fix #5 & #3:
  - No 38 MB Lean literal shards
  - No tautological auto-generated `Proofs.lean` theorems
  - Lean's compiled executable (`danish-law --audit-json`) is the single authoritative
    source of corpus verification metrics (zero Python-checking-Python).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from lex_dania import Act, build_alias_table, parse_lexdania_xml


def act_to_lean_json(a: Act) -> Dict[str, Any]:
    """Serialize `Act` into the exact JSON schema expected by `DanishLaw.Model.Act.fromJson?`."""
    return {
        "docId": a.doc_id,
        "title": a.title,
        "popularTitle": a.popular_title,
        "docType": a.doc_type,
        "accessionNumber": a.accession_number,
        "eli": a.eli,
        "year": a.year,
        "number": a.number,
        "diesSigni": a.dies_signi,
        "ministry": a.ministry,
        "status": a.status,
        "hasBody": a.has_body,
        "ikraftCount": a.ikraft_count,
        "hjemmelslovDocId": a.hjemmelslov_doc_id,
        "duplicateParagrafIds": a.duplicate_paragraf_ids,
        "amendments": [
            {"accn": am.accn, "date": am.date, "title": am.title}
            for am in a.amendments
        ],
        "kapitler": [
            {
                "id": k.id,
                "display": k.display,
                "title": k.title,
                "afsnit": k.afsnit,
                "paragrafIds": k.paragraf_ids,
            }
            for k in a.kapitler
        ],
        "paragraffer": [
            {
                "id": p.id,
                "display": p.display,
                "kapitelId": p.kapitel_id,
                "repealed": p.repealed,
                "stykker": [
                    {
                        "num": s.num,
                        "repealed": s.repealed,
                        "underpunkter": [
                            {"kind": u.kind, "label": u.label, "repealed": u.repealed}
                            for u in s.underpunkter
                        ],
                        "refs": [
                            {
                                "raw": r.raw,
                                "scope": r.scope,
                                "targetDocId": r.target_doc_id,
                                "targetKind": r.target_kind,
                                "kapitel": r.kapitel,
                                "paragraf": r.paragraf,
                                "stk": r.stk,
                                "nummer": r.nummer,
                            }
                            for r in s.refs
                        ],
                    }
                    for s in p.stykker
                ],
            }
            for p in a.paragraffer
        ],
    }


def render_audit_markdown(lean_report: Dict[str, Any], alias_collisions_count: int) -> str:
    s = lean_report["summary"]
    per_act = lean_report["perAct"]
    lines: List[str] = [
        "# Danish Law — Phase 1 Primary Statute Book Audit (Lean 4 IO Engine)",
        "",
        "Generated directly by `lake exe danish-law --audit-json data/corpus_statutes.json`.",
        "",
        "## Corpus Totals",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
        f"| In-force Danish primary statutes (`LOVH` + `LBKH`) | **{s['totalActs']:,}** |",
        f"| Full structured LexDania XML statutes | **{s['actsWithBody']:,}** |",
        f"| Pre-2007 metadata-only XML statutes *(Phase 3 HTML target)* | **{s['metaOnlyActs']:,}** |",
        f"| Chapters (*Kapitler*) | **{s['totalKapitler']:,}** |",
        f"| Paragraphs (*§§*) | **{s['totalParagraffer']:,}** |",
        f"| Subsections (*Stk.*) | **{s['totalStykker']:,}** |",
        f"| Pending post-LBK amending acts (`<Meta><Change>`) | **{s['totalAmendments']:,}** |",
        f"| **Total extracted references (tracked against silent drops)** | **{s['totalExtractedRefs']:,}** |",
        f"| Valid references | **{s['validRefs']:,}** |",
        f"| — of which cross-act references | **{s['crossActRefs']:,}** |",
        f"| Repealed-target references (`(Ophævet)`) | **{s['targetRepealedRefs']:,}** |",
        f"| Missing / dangling references | **{s['missingRefs']:,}** |",
        f"| **Unresolved alias references (explicit error bucket)** | **{s['unresolvedAliasRefs']:,}** |",
        f"| **Unresolved anaphoric references (explicit error bucket)** | **{s['anaphoricRefs']:,}** |",
        f"| Explicit external references (EU, `lov nr.`, repealed acts) | **{s['externalExplicitRefs']:,}** |",
        f"| Out-of-corpus / pre-2007 meta-only target references | **{s['externalOutOfCorpusRefs']:,}** |",
        f"| Historical / territorial override references (Færøerne/Grønland/prior law) | **{s['historicalOrTerritorialRefs']:,}** |",
        f"| Ambiguous statute title aliases recorded (`reports/alias_collisions.json`) | **{alias_collisions_count:,}** |",
        "",
        "## Largest Danish Statutes (Top 15 by Paragraphs)",
        "",
        "| Statute | DocId | §§ | Stk. | Valid | Cross-Act | Repealed | Missing | Unres. Alias | Post-LBK Amends |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for a in sorted(per_act, key=lambda x: x["paragraffer"], reverse=True)[:15]:
        lines.append(
            f"| {a['popularTitle'][:55]} | `{a['docId']}` | {a['paragraffer']} | {a['stykker']} | "
            f"{a['validRefs']} | {a['crossActRefs']} | {a['targetRepealedRefs']} | {a['missingRefs']} | "
            f"{a['unresolvedAliasRefs']} | {a['amendments']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    index_path = root / "data" / "statutes_index.json"
    xml_dir = root / "data" / "xml_statutes"

    if not index_path.exists():
        print("Missing data/statutes_index.json — run tools/fetch_statutes.py first.", file=sys.stderr)
        return 1

    index = json.loads(index_path.read_text(encoding="utf-8"))
    aliases, collisions = build_alias_table(index)
    print(f"[parse] built {len(aliases)} aliases ({len(collisions)} ambiguous collisions recorded)", flush=True)

    acts: List[Act] = []
    missing_xml: List[str] = []
    for entry in index:
        xml_path = xml_dir / f"{entry['slug']}.xml"
        if not xml_path.exists():
            missing_xml.append(entry["slug"])
            continue
        acts.append(
            parse_lexdania_xml(
                xml_path=xml_path,
                slug=entry["slug"],
                module_name=entry["module"],
                eli=entry["eli"],
                aliases=aliases,
            )
        )
    if missing_xml:
        print(f"[ERROR] {len(missing_xml)} indexed XML files missing: {missing_xml[:10]}", file=sys.stderr)
        return 1

    # Write JSONL (one Act per line) for streaming O(1)-memory Lean IO decoding (fixes Opus N5)
    corpus_jsonl_path = root / "data" / "corpus_statutes.jsonl"
    old_json = root / "data" / "corpus_statutes.json"
    if old_json.exists():
        old_json.unlink()
    with corpus_jsonl_path.open("w", encoding="utf-8") as fh:
        for a in acts:
            fh.write(json.dumps(act_to_lean_json(a), ensure_ascii=False, separators=(",", ":")) + "\n")
    print(
        f"[gen]   wrote {corpus_jsonl_path.relative_to(root)} "
        f"({corpus_jsonl_path.stat().st_size / 1e6:.2f} MB, {len(acts)} statutes JSONL)",
        flush=True,
    )

    reports_dir = root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "alias_collisions.json").write_text(
        json.dumps(collisions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # Invoke the compiled Lean 4 executable to produce the authoritative audit!
    exe_path = root / ".lake" / "build" / "bin" / "danish-law"
    if not exe_path.exists():
        print(f"[warn]  Lean binary {exe_path} not built yet — run `lake build` then re-run generate.py", file=sys.stderr)
        return 0

    eu_jsonl_path = root / "data" / "corpus_eu.jsonl"
    audit_args = [str(exe_path), "--audit-json", str(corpus_jsonl_path)]
    if eu_jsonl_path.exists():
        audit_args.append(str(eu_jsonl_path))
    proc = subprocess.run(
        audit_args,
        capture_output=True,
        text=True,
        check=True,
    )
    lean_report = json.loads(proc.stdout)
    (reports_dir / "audit.json").write_text(
        json.dumps(lean_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (reports_dir / "audit.md").write_text(
        render_audit_markdown(lean_report, len(collisions)), encoding="utf-8"
    )
    print(f"[lean]  authoritative audit summary: {lean_report['summary']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
