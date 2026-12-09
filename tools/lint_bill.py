#!/usr/bin/env python3
"""Phase 5 (F5 — Folketinget Draft Bill (*Lovforslag*) Linter).

Analogous to `lean-canadian-law` Unit F5 (`tools/lint_bill.py`), supercharged with
Danish + EU cross-reference verification AND consequential repeal blast-radius analysis
across all 10,279 in-force Danish statutes, BEKs, and EU Regulations/Directives.

Checks performed on any draft Danish *lovforslag* (plain text or LexDania XML):
  1. Internal cross-reference verification (checks every `§ X, stk. Y` within the draft bill).
  2. Outbound Danish & EU citation check against all 10,279 loaded instruments (catches missing
     `§§`, repealed `(Ophævet)` targets, unresolved statute aliases, and missing EU articles).
  3. Amendment & Repeal Blast-Radius Analysis: detects `"I <Act> ... foretages følgende ændringer:
     § X ophæves"` and computes EVERY live Danish statute & BEK that currently cites `§ X`
     (so drafters never create dangling/repealed citations!).
  4. Constitutional Checklist (*Grundloven* §§ 42, 43, 73): flags taxation, expropriation, and
     referendum-exemption status.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from export_faults import build_lookup, classify_ref, load_corpora
from lex_dania import (
    build_alias_table,
    clean_ws,
    expand_paragraf_range,
    extract_references,
    normalize_kapitel_id,
    normalize_paragraf_id,
)

ROOT = Path(__file__).resolve().parent.parent

_STK_SPLIT_RE = re.compile(r"(?:^|\n)\s*Stk\.\s*(\d+)\.\s*", re.IGNORECASE)
_AMEND_ACT_RE = re.compile(
    r"\bI\s+((?:lov\s+om\s+[^,.;:\n]{3,90}|[a-zæøå]{3,}loven))\b[\s\S]{0,160}?foretages\s+følgende\s+ændring",
    re.IGNORECASE,
)
# Opus R3 #13: support ALL common Danish repeal phrasings!
_REPEAL_SINGLE_RE = re.compile(
    r"§\s*(\d+(?:\s*[a-z](?![a-zæøå]))?)(?:\s*,\s*stk\.\s*(\d+))?\s*,?\s*ophæves\b",
    re.IGNORECASE,
)
_REPEAL_IN_PAR_STK_RE = re.compile(
    r"\bI\s+§\s*(\d+(?:\s*[a-z](?![a-zæøå]))?)\s+ophæves\s+stk\.\s*(\d+)\b",
    re.IGNORECASE,
)
_REPEAL_RANGE_RE = re.compile(
    r"§§\s*(\d+(?:\s*[a-z])?)\s*-\s*(\d+(?:\s*[a-z])?)\s*,?\s*ophæves\b",
    re.IGNORECASE,
)
_REPEAL_PAIR_RE = re.compile(
    r"§\s*(\d+(?:\s*[a-z])?)\s+og\s+§?\s*(\d+(?:\s*[a-z])?)\s*,?\s*ophæves\b",
    re.IGNORECASE,
)
_REPEAL_KAP_RE = re.compile(
    r"\bKapitel\s+(\d+(?:\s*[a-z])?)\s+ophæves\b",
    re.IGNORECASE,
)


def parse_draft_bill_text(text: str) -> Tuple[Dict[str, Dict[int, str]], List[Tuple[str, Optional[str], Optional[int]]]]:
    """Split a draft bill into `{paragraf_id: {stk_num: text}}` and detect proposed repeals."""
    lines = text.splitlines()
    pars: Dict[str, Dict[int, str]] = {}
    cur_par: Optional[str] = None
    cur_buf: List[str] = []

    def flush() -> None:
        if cur_par is None:
            return
        body = "\n".join(cur_buf).strip()
        stks: Dict[int, str] = {}
        parts = _STK_SPLIT_RE.split(body)
        if len(parts) == 1:
            stks[1] = clean_ws(body)
        else:
            if parts[0].strip():
                stks[1] = clean_ws(parts[0])
            for i in range(1, len(parts), 2):
                snum = int(parts[i])
                stks[snum] = clean_ws(parts[i + 1])
        pars[cur_par] = stks

    for ln in lines:
        m = re.match(r"^\s*(§\s*\d+(?:\s*[a-z](?![a-zæøå]))?\.?)\s*(.*)$", ln, re.IGNORECASE)
        if m:
            flush()
            cur_par = normalize_paragraf_id(m.group(1))
            cur_buf = [m.group(2)]
        elif cur_par is not None:
            cur_buf.append(ln)
    flush()

    # Detect proposed repeals inside amendment sections (`I <Act> ... foretages følgende ændringer: ... ophæves`)
    # Tuple: `(act_name, kind ("paragraf"|"kapitel"), target_id, stk_num)`
    proposed_repeals: List[Tuple[str, str, str, Optional[int]]] = []
    seen_rep: set[Tuple[str, str, str, Optional[int]]] = set()

    def add_rep(aname: str, kind: str, tid: str, snum: Optional[int]) -> None:
        key = (aname, kind, tid, snum)
        if key not in seen_rep:
            seen_rep.add(key)
            proposed_repeals.append(key)

    for m_act in _AMEND_ACT_RE.finditer(text):
        act_name = clean_ws(m_act.group(1)).lower()
        window = text[m_act.end() : m_act.end() + 2500]
        m_next = re.search(r"\n\s*§\s*\d+\.", window)
        if m_next:
            window = window[: m_next.start()]
        for m_r in _REPEAL_IN_PAR_STK_RE.finditer(window):
            add_rep(act_name, "paragraf", normalize_paragraf_id(m_r.group(1)), int(m_r.group(2)))
        for m_r in _REPEAL_RANGE_RE.finditer(window):
            for pid in expand_paragraf_range(normalize_paragraf_id(m_r.group(1)), normalize_paragraf_id(m_r.group(2))):
                add_rep(act_name, "paragraf", pid, None)
        for m_r in _REPEAL_PAIR_RE.finditer(window):
            add_rep(act_name, "paragraf", normalize_paragraf_id(m_r.group(1)), None)
            add_rep(act_name, "paragraf", normalize_paragraf_id(m_r.group(2)), None)
        for m_r in _REPEAL_KAP_RE.finditer(window):
            add_rep(act_name, "kapitel", normalize_kapitel_id("Kapitel " + m_r.group(1)), None)
        for m_r in _REPEAL_SINGLE_RE.finditer(window):
            pid = normalize_paragraf_id(m_r.group(1))
            snum = int(m_r.group(2)) if m_r.group(2) else None
            add_rep(act_name, "paragraf", pid, snum)

    return pars, proposed_repeals


def find_inbound_citations(
    acts: Dict[str, Dict[str, Any]],
    target_doc_id: str,
    target_par: str,
    target_stk: Optional[int] = None,
) -> List[Dict[str, str]]:
    """Scan all 10,279 loaded instruments for live inbound citations to `(target_doc_id, target_par, target_stk)`."""
    hits: List[Dict[str, str]] = []
    for did, act in acts.items():
        title = act["popularTitle"] or act["title"]
        for p in act["paragraffer"]:
            if did == target_doc_id and p["id"] == target_par and target_stk is None:
                continue  # Citations inside the repealed paragraph itself disappear with it
            for s in p["stykker"]:
                for r in s["refs"]:
                    if r["scope"] not in ("internal", "crossAct"):
                        continue
                    if r["targetDocId"] != target_doc_id:
                        continue
                    if r.get("paragraf") != target_par:
                        continue
                    if target_stk is not None and r.get("stk") not in (None, target_stk):
                        continue
                    hits.append({
                        "citingDocId": did,
                        "citingTitle": title[:70],
                        "citingLoc": f"§ {p['id']} stk.{s['num']}",
                        "raw": r["raw"],
                    })
    return hits


def lint_bill_text(
    bill_text: str,
    bill_name: str,
    acts: Dict[str, Dict[str, Any]],
    lookup: Dict[str, Dict[str, Any]],
    aliases: Dict[str, str],
) -> Dict[str, Any]:
    pars, proposed_repeals = parse_draft_bill_text(bill_text)
    draft_doc_id = "draft:bill"

    # Build temporary lookup entry for the draft bill itself
    draft_pars_lookup = {
        pid: {"repealed": False, "stks": {snum: {"repealed": False, "ups": {}} for snum in stks}}
        for pid, stks in pars.items()
    }
    temp_lookup = dict(lookup)
    temp_lookup[draft_doc_id] = {
        "hasBody": True,
        "title": bill_name,
        "docType": "Lovforslag",
        "kaps": set(),
        "pars": draft_pars_lookup,
    }

    def resolve_act_name(act_name: str) -> Optional[str]:
        did = aliases.get(act_name) or aliases.get(act_name.rstrip("."))
        if did:
            return did
        words = act_name.split()
        for n in range(min(len(words), 10), 0, -1):
            cand = " ".join(words[:n])
            if cand in aliases:
                return aliases[cand]
        return None

    findings: List[Dict[str, Any]] = []
    valid_count = 0
    for pid, stks in pars.items():
        # If this bill section amends an existing statute (`I <Act> ... foretages følgende ændringer:`),
        # bare `§ X` inside that amending block targets the amended statute (except `i denne lov` -> draft bill).
        sec_full = " ".join(stks.values())
        m_am = _AMEND_ACT_RE.search(sec_full)
        if m_am:
            raw_act_name = clean_ws(m_am.group(1)).lower()
            amended_did = resolve_act_name(raw_act_name)
            if amended_did is None:
                # Opus R3 #13: NEVER silently fall back to `draft:bill` when amended Act is unresolved!
                findings.append({
                    "severity": "ERROR",
                    "billLoc": f"§ {pid} stk.1",
                    "raw": raw_act_name,
                    "scope": "unresolvedAlias",
                    "targetDocId": raw_act_name,
                    "status": "unresolvedAlias",
                    "detail": "unresolved_amended_act",
                })
                continue
            effective_doc_id = amended_did
        else:
            effective_doc_id = draft_doc_id

        for snum, stxt in stks.items():
            refs = extract_references(stxt, effective_doc_id, pid, aliases, is_bek=False)
            for r in refs:
                ref_dict = {
                    "raw": r.raw,
                    "scope": r.scope,
                    "targetDocId": r.target_doc_id,
                    "targetKind": r.target_kind,
                    "kapitel": r.kapitel,
                    "paragraf": r.paragraf,
                    "stk": r.stk,
                    "nummer": r.nummer,
                }
                status, detail = classify_ref(ref_dict, temp_lookup)
                if status == "valid":
                    valid_count += 1
                else:
                    findings.append({
                        "severity": "ERROR" if status in ("missing", "repealed", "unresolvedAlias") else "INFO",
                        "billLoc": f"§ {pid} stk.{snum}",
                        "raw": r.raw,
                        "scope": r.scope,
                        "targetDocId": r.target_doc_id,
                        "status": status,
                        "detail": detail,
                    })

    # Consequential repeal blast-radius check
    blast_reports: List[Dict[str, Any]] = []
    for act_name, rkind, tid, snum in proposed_repeals:
        target_did = resolve_act_name(act_name)
        if not target_did:
            continue
        if rkind == "kapitel":
            # Expand all §§ belonging to the repealed chapter + direct chapter citations
            t_act = acts.get(target_did)
            kap_pars = []
            if t_act:
                for k in t_act["kapitler"]:
                    if k["id"] == tid:
                        kap_pars = k["paragrafIds"]
                        break
            inbound: List[Dict[str, str]] = []
            for kp in kap_pars:
                inbound.extend(find_inbound_citations(acts, target_did, kp, None))
            blast_reports.append({
                "amendedActName": act_name,
                "targetDocId": target_did,
                "targetTitle": lookup.get(target_did, {}).get("title", target_did),
                "repealedTarget": f"Kapitel {tid} ({len(kap_pars)} §§)",
                "brokenInboundCount": len(inbound),
                "affectedInstruments": len({h["citingDocId"] for h in inbound}),
                "sampleCitations": inbound[:10],
            })
        else:
            inbound = find_inbound_citations(acts, target_did, tid, snum)
            blast_reports.append({
                "amendedActName": act_name,
                "targetDocId": target_did,
                "targetTitle": lookup.get(target_did, {}).get("title", target_did),
                "repealedTarget": f"§ {tid}" + (f" stk.{snum}" if snum else ""),
                "brokenInboundCount": len(inbound),
                "affectedInstruments": len({h["citingDocId"] for h in inbound}),
                "sampleCitations": inbound[:10],
            })

    # Constitutional checklist (Grundloven §§ 42, 43, 73) — word-boundary regexes avoiding `skatteministeren` (Opus R3 #29)
    low = bill_text.lower()
    const_flags: List[str] = []
    if re.search(r"\b(?:skatter?|afgifter?|digitaliseringsafgift|moms|skattepligt|selskabsskat|indkomstskat)\b", low):
        const_flags.append("Grundloven § 43: Imposing/altering/repealing a tax requires direct statute (*ved lov*); Grundloven § 42, stk. 6: tax bills are EXEMPT from 1/3-MP referendum.")
    if any(k in low for k in ("ekspropriation", "afstå sin ejendom")):
        const_flags.append("Grundloven § 73: Expropriation requires common good + statute + full compensation + judicial review; § 73 stk. 2 allows 1/3 of MPs to delay until post-election re-adoption; exempt from § 42 referendum.")
    if any(k in low for k in ("statsstøtte", "teuf", "gruppefritagelsesforordning", "de minimis")):
        const_flags.append("TFEU Art. 107–108: Verify EU Commission notification / standstill obligation or GBER/de minimis safe harbor before entry into force.")

    return {
        "billName": bill_name,
        "billParagraffer": len(pars),
        "validCitations": valid_count,
        "issues": findings,
        "errorCount": sum(1 for f in findings if f["severity"] == "ERROR"),
        "repealBlastRadius": blast_reports,
        "constitutionalChecklist": const_flags,
    }


DEMO_BILL = """Forslag til Lov om ændring af forvaltningsloven, udlændingeloven og databeskyttelsesloven
(Digital sagsbehandling og datadeling)

§ 1.
I forvaltningsloven, jf. lovbekendtgørelse nr. 433 af 22. april 2014, foretages følgende ændringer:
1. § 27 ophæves.
2. Efter § 32 indsættes krav om, at sager efter § 99, stk. 1, i denne lov afgøres digitalt.

§ 2.
Ved videregivelse af personoplysninger efter § 1 finder databeskyttelsesforordningens artikel 6, stk. 1, litra e, og artikel 999, stk. 1, anvendelse.
Stk. 2. Reglerne berører ikke sager omfattet af udlændingelovens § 43 a eller straffelovens § 152.

§ 3.
Loven træder i kraft den 1. juli 2027. Der pålægges samtidig en særlig digitaliseringsafgift efter regler fastsat af ministeren.
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint a draft Danish Folketinget bill (*lovforslag*) against all 10,279 Danish + EU instruments.")
    ap.add_argument("--file", type=str, help="Path to draft bill text file")
    ap.add_argument("--demo", action="store_true", help="Run on a realistic sample Folketinget lovforslag")
    ap.add_argument("--json", action="store_true", help="Output raw JSON")
    args = ap.parse_args()

    if not args.file and not args.demo:
        ap.print_help()
        return 1

    t0 = time.time()
    stat_idx = json.loads((ROOT / "data" / "statutes_index.json").read_text(encoding="utf-8"))
    aliases, _ = build_alias_table(stat_idx)
    acts, _ = load_corpora()
    lookup = build_lookup(acts)

    if args.demo:
        bill_text = DEMO_BILL
        bill_name = "Demo Lovforslag (Digital sagsbehandling og datadeling)"
    else:
        p = Path(args.file)
        bill_text = p.read_text(encoding="utf-8")
        bill_name = p.name

    report = lint_bill_text(bill_text, bill_name, acts, lookup, aliases)
    report["elapsedSeconds"] = round(time.time() - t0, 2)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    print(f"=== Danish Law F5 Bill Linter ({len(acts):,} instruments loaded in {report['elapsedSeconds']}s) ===")
    print(f"Bill: {report['billName']} ({report['billParagraffer']} §§)")
    print(f"Valid citations verified: {report['validCitations']} | Citation ERRORs: {report['errorCount']}")
    if report["issues"]:
        print("\n--- Citation Findings ---")
        for f in report["issues"]:
            print(f"  [{f['severity']:5s}] {f['billLoc']:12s} {f['raw']:30s} -> {f['targetDocId']} ({f['status']} {f['detail']})")
    if report["repealBlastRadius"]:
        print("\n--- Consequential Repeal Blast Radius (ALL 10,279 Danish + EU Instruments!) ---")
        for b in report["repealBlastRadius"]:
            print(
                f"  [WARN] Repealing {b['targetTitle']} ({b['targetDocId']}) {b['repealedTarget']} "
                f"would BREAK {b['brokenInboundCount']} live citation(s) across {b['affectedInstruments']} instrument(s)!"
            )
            for s in b["sampleCitations"][:5]:
                print(f"         -> {s['citingDocId']} ({s['citingTitle']}) {s['citingLoc']}: {s['raw']}")
    if report["constitutionalChecklist"]:
        print("\n--- Constitutional & EU Checklist (Grundloven / TFEU) ---")
        for c in report["constitutionalChecklist"]:
            print(f"  * {c}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
