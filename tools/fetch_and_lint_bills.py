#!/usr/bin/env python3
"""Phase 5 (F5 Live Parliamentary Demo):
Fetch the 10 most recent live Folketinget *lovforslag som fremsat* (`dt=400`, LSF)
directly from Retsinformation.dk LexDania XML (`/eli/ft/.../xml`), save their enacted-text
`<DokumentIndhold>` into `Bills/`, and lint EVERY bill live with `tools/lint_bill.py`
against all 10,279 Danish statutes, BEKs, and consolidated EU instruments!
"""

from __future__ import annotations

import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List

from export_faults import build_lookup, load_corpora
from lex_dania import build_alias_table, clean_ws
from lint_bill import lint_bill_text

ROOT = Path(__file__).resolve().parent.parent
BILLS_DIR = ROOT / "Bills"
RESULTS_DIR = ROOT / "results"
UA = "lean-danish-law/0.5 (+https://github.com/UALNT/lean-danish-law)"


def extract_bill_indhold_text(xml_bytes: bytes) -> str:
    """Convert a Folketinget LexDania XML bill's `<DokumentIndhold>` into clean paragraph-per-line bill text."""
    root = ET.fromstring(xml_bytes)
    title = clean_ws(root.findtext(".//Meta/DocumentTitle") or "")
    ind = root.find("DokumentIndhold")
    if ind is None:
        return ""

    lines: List[str] = [title, ""] if title else []

    def emit_paragraf_block(elem: ET.Element) -> None:
        expl = clean_ws(elem.findtext("Explicatus") or "")
        if expl:
            lines.append(expl)
        # Collect text of direct child blocks (AendringsNummer, Stk, Paragraf, Aendring, etc.)
        for ch in elem:
            if ch.tag == "Explicatus":
                continue
            if ch.tag in ("Paragraf", "AendringsNummer"):
                sub_expl = clean_ws(ch.findtext("Explicatus") or "")
                sub_txt = clean_ws(" ".join(t for t in ch.itertext()))
                if sub_txt:
                    lines.append(sub_txt)
            else:
                txt = clean_ws(" ".join(t for t in ch.itertext()))
                if txt:
                    lines.append(txt)
        lines.append("")

    for child in ind:
        if child.tag in ("AendringCentreretParagraf", "IkraftCentreretParagraf", "Paragraf"):
            emit_paragraf_block(child)
        else:
            # Handle new standalone bills with `<Bog><Kapitel><Paragraf>`
            pars = child.findall(".//Paragraf")
            if pars:
                for p in pars:
                    emit_paragraf_block(p)
            else:
                txt = clean_ws(" ".join(t for t in child.itertext()))
                if txt:
                    lines.append(txt)
                    lines.append("")

    return "\n".join(lines).strip() + "\n"


def main() -> int:
    t0 = time.time()
    BILLS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # Fetch 10 most recent Folketinget lovforslag som fremsat (dt=400, sorted newest first s=1)
    search_url = "https://www.retsinformation.dk/api/documentsearch?dt=400&ps=10&page=0&s=1"
    req = urllib.request.Request(search_url, headers={"User-Agent": UA, "Accept": "application/json"})
    docs = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8")).get("documents", [])

    stat_idx = json.loads((ROOT / "data" / "statutes_index.json").read_text(encoding="utf-8"))
    aliases, _ = build_alias_table(stat_idx)
    acts, _ = load_corpora()
    lookup = build_lookup(acts)

    reports: List[Dict[str, Any]] = []
    for doc in docs[:10]:
        short = doc.get("shortName") or "LSF"
        lnk = doc.get("retsinfoLink") or ""
        title = doc.get("title") or short
        if not lnk:
            continue
        slug = re.sub(r"[^A-Za-z0-9]+", "_", short).strip("_")
        bill_path = BILLS_DIR / f"{slug}.txt"
        xml_url = f"https://www.retsinformation.dk{lnk}/xml"
        try:
            xml_bytes = urllib.request.urlopen(
                urllib.request.Request(xml_url, headers={"User-Agent": UA}), timeout=20
            ).read()
            bill_txt = extract_bill_indhold_text(xml_bytes)
            bill_path.write_text(bill_txt, encoding="utf-8")
            rep = lint_bill_text(bill_txt, f"{short}: {title}", acts, lookup, aliases)
            rep["shortName"] = short
            rep["eli"] = f"https://www.retsinformation.dk{lnk}"
            rep["file"] = str(bill_path.relative_to(ROOT))
            reports.append(rep)
            print(
                f"  [bill] {short:16s} §§={rep['billParagraffer']:2d} valid={rep['validCitations']:3d} "
                f"errs={rep['errorCount']:2d} repeals={len(rep['repealBlastRadius']):2d}  {title[:55]}",
                flush=True,
            )
        except Exception as exc:
            print(f"  [warn] failed {short} ({xml_url}): {exc}", flush=True)

    (RESULTS_DIR / "f5-bills-summary.json").write_text(
        json.dumps({"lintedBills": len(reports), "reports": reports}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    md = [
        "# Phase 5 (F5) — Live 2026 Folketinget *Lovforslag* Lint Report",
        "",
        f"Linted **{len(reports)} live 2026 Danish Parliamentary bills (*Lovforslag som fremsat*, `dt=400`)** fetched directly from Retsinformation.dk LexDania XML against all **{len(acts):,} Danish statutes, BEKs, and consolidated EU instruments**.",
        "",
        "## Bill Summary",
        "",
        "| Bill | §§ | Valid Refs | Citation Findings | Proposed Repeals | Max Blast Radius |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in reports:
        max_blast = max((b["brokenInboundCount"] for b in r["repealBlastRadius"]), default=0)
        md.append(
            f"| [{r['shortName']}](../{r['file']}) — {r['billName'].split(':', 1)[-1].strip()[:50]} | "
            f"{r['billParagraffer']} | {r['validCitations']} | {r['errorCount']} | "
            f"{len(r['repealBlastRadius'])} | {max_blast} |"
        )

    md.extend(["", "## Consequential Repeal Blast Radii Found in Live Bills", ""])
    any_blast = False
    for r in reports:
        for b in r["repealBlastRadius"]:
            if b["brokenInboundCount"] > 0:
                any_blast = True
                md.append(
                    f"- **{r['shortName']}** repeals `{b['targetDocId']}` ({b['targetTitle'][:45]}) `{b['repealedTarget']}` "
                    f"→ affects **{b['brokenInboundCount']} live citation(s)** across **{b['affectedInstruments']} instrument(s)**."
                )
    if not any_blast:
        md.append("- None of the 10 sampled bills propose repealing a provision with live inbound citations in the current corpus.")

    md.extend(["", "## Constitutional & EU Checklists Triggered", ""])
    for r in reports:
        if r["constitutionalChecklist"]:
            md.append(f"- **{r['shortName']}:** " + " | ".join(r["constitutionalChecklist"]))
    md.append("")

    (RESULTS_DIR / "f5-bills-report.md").write_text("\n".join(md), encoding="utf-8")
    print(f"[f5] linted {len(reports)} live Folketinget bills in {time.time() - t0:.2f}s -> results/f5-bills-report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
