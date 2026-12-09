#!/usr/bin/env python3
"""Fail-closed grounding & verification checker for lean-danish-law (Post-Opus Audit).

Addresses every circularity finding from the adversarial review (C3, C4, C5, H7, M7, M8):
  1. SourceAnchor Live Verification (FAIL-CLOSED):
     - Reads anchors directly from Lean's typechecked `--dump-anchors` JSON output (NO regex over `.lean`!).
     - In `--live` mode (default in CI & daily sync), fetches the live ELI `/xml` from Retsinformation.dk
       with NO silent fallback to stale committed snapshots!
     - Fails if `Status != Valid` (superseded LBK), accession differs, raw canonical `<Paragraf>` XML
       SHA-256 differs (independent of parser!), or `<Meta><Change>` count grew (pending amendments!).
     - Enforces that EVERY Danish exception cue (`medmindre`, `jf. dog`, `jfr. dog`, `uanset`,
       `dog ikke`, `gælder ikke`) in every anchored `<Stk>` is explicitly claimed in `claimedCues`
       AND that the claimed `leanDef` exists in the Lean rule file!
  2. Independent Raw XML vs. Lean IO Audit Cross-Check (NON-CIRCULAR):
     - Uses a minimal standalone `xml.etree` counter (does NOT import `lex_dania.py`!) to verify
       structural counts directly against Lean's own `danish-law --audit-json` output.
  3. Independent Gold Evaluation Set Gate:
     - Enforces Precision, Recall, and F1 floors against `data/gold_citations.json`.
  4. Non-Gameable Ratchet Gate:
     - Enforces `min_total_extracted_refs` (prevents hiding errors by dropping refs!) and
       explicit ceilings on `unresolvedAliasRefs`, `anaphoricRefs`, and `missingRefs`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Set, Tuple

from eval_gold import evaluate_gold

ROOT = Path(__file__).resolve().parent.parent
EXE_PATH = ROOT / ".lake" / "build" / "bin" / "danish-law"
XML_STATUTES_DIR = ROOT / "data" / "xml_statutes"
STARTER_XML_DIR = ROOT / "data" / "xml"
CORPUS_JSON = ROOT / "data" / "corpus_statutes.jsonl"

EXCEPTION_CUES = (
    "medmindre",
    "jf. dog",
    "jfr. dog",
    "uanset",
    "dog ikke",
    "gælder ikke",
    "dog kun",
    "dog først",
    "dog tidligst",
    "dog mindst",
    "undtagen",
    "bortset fra",
    "i intet tilfælde",
    "uden hvor",
    "uden ved lov",
    "kan kun",
)
USER_AGENT = "lean-danish-law-verifier/0.3 (+https://github.com/UALNT/lean-danish-law)"


def fetch_live_xml(eli: str) -> ET.Element:
    url = eli.rstrip("/") + "/xml"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/xml"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    return ET.fromstring(data)


def load_local_xml_strict(doc_id: str) -> ET.Element:
    """Load local XML strictly from `data/xml_statutes/` (no silent fallback to stale starter snapshots)."""
    slug = doc_id.replace(":", "_")
    p = XML_STATUTES_DIR / f"{slug}.xml"
    if not p.exists():
        raise FileNotFoundError(
            f"Local XML cache missing for {doc_id} ({p}). Run with --live or fetch via tools/fetch_statutes.py."
        )
    return ET.parse(p).getroot()


def canonical_paragraf_sha256(par_elem: ET.Element) -> str:
    """Hash the raw canonical `<Paragraf>` XML subtree directly (independent of lex_dania.py)."""
    raw = ET.canonicalize(ET.tostring(par_elem, encoding="unicode"), strip_text=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def find_raw_paragraf(root: ET.Element, paragraf_id: str) -> ET.Element | None:
    ind = root.find("DokumentIndhold")
    if ind is None:
        return None
    for bog in ind.findall("Bog"):
        for p in bog.iter("Paragraf"):
            lid = (p.attrib.get("localId") or "").strip().lower()
            if lid == paragraf_id.lower():
                return p
    return None


def extract_raw_stk_cues(par_elem: ET.Element) -> List[Tuple[int, str]]:
    """Standalone raw XML cue scanner (does NOT use lex_dania.py)."""
    found: List[Tuple[int, str]] = []
    for idx, stk in enumerate(par_elem.findall("Stk"), start=1):
        expl = "".join(stk.find("Explicatus").itertext()).strip() if stk.find("Explicatus") is not None else ""
        m = re.search(r"(\d+)", expl)
        snum = int(m.group(1)) if m else idx
        low = " ".join("".join(stk.itertext()).split()).lower()
        for cue in EXCEPTION_CUES:
            if cue in low:
                found.append((snum, cue))
    return found


def fetch_live_pre2007_html(eli: str) -> str:
    path = eli.split("retsinformation.dk/", 1)[1].lstrip("/")
    url = f"https://www.retsinformation.dk/api/document/{path}"
    req = urllib.request.Request(
        url,
        data=json.dumps({"isRawHtml": False}).encode("utf-8"),
        method="POST",
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        doc = json.loads(resp.read().decode("utf-8"))[0]
        return doc.get("documentHtml") or ""


def load_local_pre2007_html(doc_id: str) -> str:
    """Strictly load local pre-2007 HTML for `doc_id` — NEVER silently fall back to another statute (Opus R3 #8)."""
    slug = doc_id.replace(":", "_")
    candidates = [ROOT / "data" / "html_pre2007" / f"{slug}.html"]
    if doc_id == "lta:1953:169":
        candidates.append(STARTER_XML_DIR / "grundloven.html")
    for p in candidates:
        if p.exists():
            return p.read_text(encoding="utf-8", errors="replace")
    raise FileNotFoundError(f"Missing pre-2007 HTML for {doc_id} (checked {candidates})")


def find_raw_html_paragraf(raw_html: str, paragraf_id: str) -> str | None:
    m = re.search(
        rf'<DIV\s+CLASS=(?:PARAGRAPH|PARAGRAF)\s+ID="P{re.escape(paragraf_id)}">.*?</DIV>',
        raw_html,
        re.IGNORECASE | re.S,
    )
    return m.group(0) if m else None


def extract_raw_html_stk_cues(raw_par_html: str) -> List[Tuple[int, str]]:
    """Standalone raw HTML cue scanner for pre-2007 statutes (does NOT use pre2007_html.py)."""
    found: List[Tuple[int, str]] = []
    # Split on <P ...> blocks inside the paragraph DIV
    blocks = re.findall(r"<P\b[^>]*>(.*?)</P>", raw_par_html, re.IGNORECASE | re.S)
    for idx, blk in enumerate(blocks, start=1):
        txt = re.sub(r"<[^>]+>", " ", blk)
        txt = " ".join(txt.replace("&nbsp;", " ").split())
        m = re.search(r"\bStk\.\s*(\d+)", txt, re.IGNORECASE)
        snum = int(m.group(1)) if m else idx
        low = txt.lower()
        for cue in EXCEPTION_CUES:
            if cue in low:
                found.append((snum, cue))
    return found


def rule_module_to_path(module_name: str) -> Path:
    return ROOT / (module_name.replace(".", "/") + ".lean")


def check_source_anchors(live: bool) -> List[str]:
    mode = "LIVE Retsinformation.dk ELI" if live else "LOCAL data/xml_statutes/"
    print(f"=== [1/4] Fail-Closed SourceAnchor Verification ({mode}) ===")
    errors: List[str] = []

    if not EXE_PATH.exists():
        return [f"Lean binary not built at {EXE_PATH} — run `lake build` first."]

    proc = subprocess.run([str(EXE_PATH), "--dump-anchors"], capture_output=True, text=True, check=True)
    anchors = json.loads(proc.stdout)
    if not anchors:
        return ["Lean `--dump-anchors` returned 0 anchors!"]

    # Cache fetched XML roots & pre-2007 HTML per ELI
    xml_cache: Dict[str, ET.Element] = {}
    html_cache: Dict[str, str] = {}
    for a in anchors:
        eli = a["eli"]
        doc_id = a["docId"]
        pid = a["paragraf"]
        mod = a["ruleModule"]
        try:
            if eli not in xml_cache:
                xml_cache[eli] = fetch_live_xml(eli) if live else load_local_xml_strict(doc_id)
            root = xml_cache[eli]
        except Exception as exc:
            errors.append(f"{mod} ({doc_id} § {pid}): failed to load XML ({exc})")
            continue

        meta = root.find("Meta")
        if meta is None:
            errors.append(f"{mod} ({doc_id} § {pid}): XML missing <Meta>")
            continue

        status = (meta.findtext("Status") or "").strip()
        accn = (meta.findtext("AccessionNumber") or "").strip()
        n_changes = len(meta.findall("Change"))

        if status != "Valid":
            errors.append(f"{mod} ({doc_id}): statute Status is '{status}' (no longer Valid / possibly superseded!)")
        if accn != a["accessionNumber"]:
            errors.append(f"{mod} ({doc_id}): AccessionNumber drift (pinned={a['accessionNumber']}, actual={accn})")
        if n_changes != a["expectedAmendmentsCount"]:
            errors.append(
                f"{mod} ({doc_id} § {pid}): post-LBK <Change> count changed! "
                f"(pinned={a['expectedAmendmentsCount']}, actual={n_changes}) — review new amending acts!"
            )

        par_elem = find_raw_paragraf(root, pid)
        if par_elem is not None:
            actual_sha = canonical_paragraf_sha256(par_elem)
            xml_cues: Set[Tuple[int, str]] = set(extract_raw_stk_cues(par_elem))
        elif root.find("DokumentIndhold") is None:
            # Pre-2007 metadata-only XML -> verify fail-closed against live/local pre-2007 documentHtml!
            try:
                if eli not in html_cache:
                    html_cache[eli] = fetch_live_pre2007_html(eli) if live else load_local_pre2007_html(doc_id)
                raw_par_html = find_raw_html_paragraf(html_cache[eli], pid)
            except Exception as exc:
                errors.append(f"{mod} ({doc_id} § {pid}): failed to load pre-2007 HTML ({exc})")
                continue
            if raw_par_html is None:
                errors.append(f"{mod} ({doc_id}): pre-2007 HTML missing <DIV ID='P{pid}'>")
                continue
            actual_sha = hashlib.sha256(" ".join(raw_par_html.split()).encode("utf-8")).hexdigest()
            xml_cues = set(extract_raw_html_stk_cues(raw_par_html))
        else:
            errors.append(f"{mod} ({doc_id}): raw XML missing <Paragraf localId='{pid}'>")
            continue

        if actual_sha != a["rawXmlSha256"]:
            errors.append(
                f"{mod} ({doc_id} § {pid}): RAW XML/HTML SHA-256 DRIFT! "
                f"(pinned={a['rawXmlSha256'][:12]}..., actual={actual_sha[:12]}...)"
            )

        # Enforce per-stykke exception-cue coverage BOTH ways (unclaimed cues AND stale/phantom claims — Opus R3 #15!)
        claimed: Dict[Tuple[int, str], str] = {
            (int(c["stk"]), c["cue"]): c["leanDef"] for c in a.get("claimedCues", [])
        }
        unclaimed = xml_cues - set(claimed.keys())
        if unclaimed:
            errors.append(
                f"{mod} ({doc_id} § {pid}): UNCLAIMED statutory exception cue(s) in source: {sorted(unclaimed)}"
            )
        stale_claims = set(claimed.keys()) - xml_cues
        if stale_claims:
            errors.append(
                f"{mod} ({doc_id} § {pid}): STALE/NON-EXISTENT claimed exception cue(s): {sorted(stale_claims)}"
            )

        # Verify each claimed leanDef actually exists as a `def` in non-comment Lean code (Opus R3 #15)
        rule_path = rule_module_to_path(mod)
        rule_src = rule_path.read_text(encoding="utf-8") if rule_path.exists() else ""
        rule_code = re.sub(r"/-.*?-/", "", rule_src, flags=re.DOTALL)
        rule_code = re.sub(r"--[^\n]*", "", rule_code)
        for (stk_n, cue), ldef in claimed.items():
            if not re.search(rf"\bdef\s+{re.escape(ldef)}\b", rule_code):
                errors.append(
                    f"{mod} ({doc_id} § {pid} stk.{stk_n} '{cue}'): claimed Lean def `{ldef}` not found in {rule_path.name}"
                )

        if not any(f"({doc_id} § {pid})" in e or f"({doc_id}):" in e for e in errors):
            print(
                f"  [OK] {mod:30s} {doc_id} § {pid:4s} sha256={actual_sha[:12]}... "
                f"changes={n_changes} cues={len(xml_cues)}/{len(xml_cues)} claimed"
            )

    print(f"  Checked {len(anchors)} Lean-exported SourceAnchors -> {len(errors)} error(s).")
    return errors


def check_gold_and_ratchet(lean_summary: Dict) -> List[str]:
    print("\n=== [2/4] Independent Gold Set (Precision / Recall / F1) ===")
    errors: List[str] = []
    ratchet = json.loads((ROOT / "tools" / "ratchet.json").read_text(encoding="utf-8"))
    gold = evaluate_gold()
    print(
        f"  Gold Set ({gold['cases']} cases): TP={gold['tp']} FP={gold['fp']} FN={gold['fn']} | "
        f"Precision={gold['precision']:.4f} Recall={gold['recall']:.4f} F1={gold['f1']:.4f}"
    )
    for k, rk in [("precision", "min_gold_precision"), ("recall", "min_gold_recall"), ("f1", "min_gold_f1")]:
        if gold[k] < ratchet[rk]:
            errors.append(f"Gold {k}={gold[k]:.4f} below ratchet floor {ratchet[rk]:.4f}")

    print("\n=== [3/4] Non-Gameable Corpus Ratchet (from Lean IO Engine) ===")
    checks = [
        ("totalExtractedRefs", ">=", ratchet["min_total_extracted_refs"]),
        ("validRefs", ">=", ratchet["min_valid_refs"]),
        ("unresolvedAliasRefs", "<=", ratchet["max_unresolved_alias_refs"]),
        ("anaphoricRefs", "<=", ratchet["max_anaphoric_refs"]),
        ("missingRefs", "<=", ratchet["max_missing_refs"]),
        ("targetRepealedRefs", "<=", ratchet["max_target_repealed_refs"]),
        ("externalExplicitRefs", "<=", ratchet["max_external_explicit_refs"]),
        ("externalOutOfCorpusRefs", "<=", ratchet["max_external_out_of_corpus_refs"]),
        ("historicalOrTerritorialRefs", "<=", ratchet["max_historical_or_territorial_refs"]),
    ]
    for metric, op, bound in checks:
        val = lean_summary[metric]
        ok = (val >= bound) if op == ">=" else (val <= bound)
        print(f"  [{'OK' if ok else 'FAIL'}] {metric:28s} = {val:7d}  (ratchet {op} {bound})")
        if not ok:
            errors.append(f"Ratchet violation: {metric}={val} fails {op} {bound}")

    # Enforce alias collision ceiling (fixes Opus N4)
    collisions_path = ROOT / "reports" / "alias_collisions.json"
    if collisions_path.exists():
        n_coll = len(json.loads(collisions_path.read_text(encoding="utf-8")))
        ok_c = n_coll <= ratchet["max_alias_collisions"]
        print(f"  [{'OK' if ok_c else 'FAIL'}] {'aliasCollisions':28s} = {n_coll:7d}  (ratchet <= {ratchet['max_alias_collisions']})")
        if not ok_c:
            errors.append(f"Alias collisions={n_coll} exceeds ratchet <= {ratchet['max_alias_collisions']}")
    return errors


def check_independent_xml_vs_lean(lean_per_act: List[Dict], live: bool = False) -> List[str]:
    """Independent raw XML / pre-2007 HTML structural check vs Lean's own JSON-loaded audit (fixes C5)."""
    print("\n=== [4/4] Independent Raw XML/HTML vs. Lean IO Engine Cross-Check ===")
    errors: List[str] = []
    by_doc = {a["docId"]: a for a in lean_per_act}

    # Verify the 5 iconic statutes independently directly from raw XML (or live/raw pre-2007 HTML for Grundloven)
    # without importing lex_dania.py or pre2007_html.py!
    sample_files = [
        ("lta:2014:433", "forvaltningsloven.xml"),
        ("lta:2020:145", "offentlighedsloven.xml"),
        ("lta:2025:1294", "straffeloven.xml"),
        ("lta:2024:289", "databeskyttelsesloven.xml"),
        ("lta:1953:169", "grundloven.xml"),
    ]
    for doc_id, fname in sample_files:
        xml_path = (XML_STATUTES_DIR / f"{doc_id.replace(':', '_')}.xml")
        if not xml_path.exists():
            xml_path = STARTER_XML_DIR / fname
        if not xml_path.exists():
            errors.append(f"Missing XML for independent check: {doc_id}")
            continue
        root = ET.parse(xml_path).getroot()
        ind = root.find("DokumentIndhold")
        raw_kaps = 0
        raw_pars = 0
        src_kind = "rawXML"
        if ind is not None:
            for bog in ind.findall("Bog"):
                def count_tags(el: ET.Element, target: str) -> int:
                    if el.tag in ("Aendring", "AendringNyTekst", "AendringAktion", "Ikraft", "Bilag"):
                        return 0
                    if el.tag == target:
                        return 1
                    return sum(count_tags(c, target) for c in el)
                raw_kaps += count_tags(bog, "Kapitel")
                raw_pars += count_tags(bog, "Paragraf")
        else:
            # Phase 3: pre-2007 meta-only XML -> independently verify against raw pre-2007 documentHtml!
            src_kind = "rawHTML"
            raw_html = ""
            if live:
                _, yr, num = doc_id.split(":")
                u = f"https://www.retsinformation.dk/api/document/eli/lta/{yr}/{num}"
                req = urllib.request.Request(
                    u,
                    data=json.dumps({"isRawHtml": False}).encode("utf-8"),
                    method="POST",
                    headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    doc = json.loads(resp.read().decode("utf-8"))[0]
                    raw_html = doc.get("documentHtml") or ""
            else:
                local_html = ROOT / "data" / "html_pre2007" / f"{doc_id.replace(':', '_')}.html"
                if not local_html.exists():
                    local_html = STARTER_XML_DIR / fname.replace(".xml", ".html")
                if local_html.exists():
                    raw_html = local_html.read_text(encoding="utf-8", errors="replace")
            if not raw_html:
                errors.append(f"Empty/missing pre-2007 raw HTML for independent check: {doc_id} (refusing 0==0 pass)")
                continue
            raw_kaps = len(re.findall(r"<DIV\s+CLASS=KAPITEL\b", raw_html, re.IGNORECASE))
            raw_pars = len(re.findall(r"<DIV\s+CLASS=(?:PARAGRAPH|PARAGRAF)\b", raw_html, re.IGNORECASE))

        lean_a = by_doc.get(doc_id)
        if lean_a is None:
            errors.append(f"Lean audit missing {doc_id}")
            continue
        ok = (raw_kaps == lean_a["kapitler"]) and (raw_pars == lean_a["paragraffer"])
        print(
            f"  [{'OK' if ok else 'FAIL'}] {doc_id:14s} {src_kind:7s}(kaps={raw_kaps:2d}, §§={raw_pars:3d}) "
            f"== LeanIO(kaps={lean_a['kapitler']:2d}, §§={lean_a['paragraffer']:3d})"
        )
        if not ok:
            errors.append(
                f"{src_kind} vs Lean IO mismatch on {doc_id}: "
                f"{src_kind}=({raw_kaps},{raw_pars}) vs LeanIO=({lean_a['kapitler']},{lean_a['paragraffer']})"
            )

    # Opus R3 #16: Independent EU Cellar XHTML cross-check vs Lean IO (GDPR + Pillar Two)
    eu_idx_path = ROOT / "data" / "eu_index.json"
    if eu_idx_path.exists():
        eu_by_celex = {e["celex"]: e for e in json.loads(eu_idx_path.read_text(encoding="utf-8"))}
        for celex in ("32016R0679", "32022L2523"):
            doc_id = f"celex:{celex}"
            lean_a = by_doc.get(doc_id)
            if lean_a is None:
                errors.append(f"Lean audit missing EU instrument {doc_id}")
                continue
            entry = eu_by_celex.get(celex, {})
            fetched = entry.get("fetchedCelex") or celex
            raw_xhtml = ""
            if live:
                u = f"https://publications.europa.eu/resource/celex/{fetched}"
                req = urllib.request.Request(
                    u,
                    headers={"Accept": "application/xhtml+xml, text/html", "Accept-Language": "dan", "User-Agent": USER_AGENT},
                )
                with urllib.request.urlopen(req, timeout=25) as resp:
                    raw_xhtml = resp.read().decode("utf-8", errors="replace")
            else:
                local_eu = ROOT / "data" / "xml_eu" / f"{celex.replace('/', '_')}.xhtml"
                if local_eu.exists():
                    raw_xhtml = local_eu.read_text(encoding="utf-8", errors="replace")
            if not raw_xhtml:
                errors.append(f"Missing EU XHTML for independent check: {doc_id}")
                continue
            # Standalone regex count of top-level article headings (before Annex/Bilag)
            m_bilag = re.search(r'<p[^>]*class="(?:oj-doc-ti|doc-ti|title-annex-1)"[^>]*>\s*(?:BILAG|ANNEX)\b', raw_xhtml, re.I)
            body_eu = raw_xhtml[: m_bilag.start()] if m_bilag else raw_xhtml
            raw_arts = len(
                re.findall(
                    r'<p[^>]*class="(?:oj-ti-art|ti-art|title-article-norm)"[^>]*>\s*(?:Artikel|Article)\s+\d+',
                    body_eu,
                    re.I,
                )
            )
            ok = (raw_arts == lean_a["paragraffer"]) and raw_arts > 0
            print(
                f"  [{'OK' if ok else 'FAIL'}] {doc_id:14s} euXHTML(arts={raw_arts:3d}) "
                f"== LeanIO(arts={lean_a['paragraffer']:3d}) [{fetched}]"
            )
            if not ok:
                errors.append(
                    f"EU XHTML vs Lean IO mismatch on {doc_id} ({fetched}): euXHTML={raw_arts} vs LeanIO={lean_a['paragraffer']}"
                )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail-closed grounding & flywheel verification")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Fetch anchored ELI XMLs live from Retsinformation.dk (required in CI / daily sync)",
    )
    args = parser.parse_args()

    if not EXE_PATH.exists():
        print(f"ERROR: Lean binary missing at {EXE_PATH}. Run `lake build` first.", file=sys.stderr)
        return 1
    if not CORPUS_JSON.exists():
        print(f"ERROR: {CORPUS_JSON} missing. Run `python3 tools/generate.py` first.", file=sys.stderr)
        return 1

    # Run Lean's own compiled executable once for authoritative corpus audit (statutes + EU law)
    audit_cmd = [str(EXE_PATH), "--audit-json", str(CORPUS_JSON)]
    eu_jsonl = ROOT / "data" / "corpus_eu.jsonl"
    if eu_jsonl.exists():
        audit_cmd.append(str(eu_jsonl))
    proc = subprocess.run(
        audit_cmd,
        capture_output=True,
        text=True,
        check=True,
    )
    lean_report = json.loads(proc.stdout)

    all_errors: List[str] = []
    all_errors.extend(check_source_anchors(live=args.live))
    all_errors.extend(check_gold_and_ratchet(lean_report["summary"]))
    all_errors.extend(check_independent_xml_vs_lean(lean_report["perAct"], live=args.live))

    if all_errors:
        print("\nGROUNDING CHECK FAILED:", file=sys.stderr)
        for e in all_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print("\nALL 4 FAIL-CLOSED GROUNDING & FLYWHEEL GATES PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
