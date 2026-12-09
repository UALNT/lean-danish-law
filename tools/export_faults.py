#!/usr/bin/env python3
"""Phase 5 (F1 Transparency & Fault Catalog):
Export complete machine-readable per-fault CSV tables across all 10,279 Danish + EU instruments
into `results/`, AND draw a deterministic seeded (`seed=20261209`) stratified 200-row random
sample with full verbatim stykke context for independent precision auditing.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"


def load_corpora() -> Tuple[Dict[str, Dict[str, Any]], Dict[str, str]]:
    acts: Dict[str, Dict[str, Any]] = {}
    kinds: Dict[str, str] = {}
    for fname, kind in (
        ("corpus_statutes.jsonl", "statute"),
        ("corpus_bekendtgorelser.jsonl", "bek"),
        ("corpus_eu.jsonl", "eu"),
    ):
        p = ROOT / "data" / fname
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                acts[d["docId"]] = d
                kinds[d["docId"]] = kind
    return acts, kinds


def _expand_numeric_range(range_id: str) -> List[str]:
    if "-" not in range_id:
        return []
    parts = range_id.split("-")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        lo, hi = int(parts[0]), int(parts[1])
        if lo <= hi and hi - lo <= 100:
            return [str(i) for i in range(lo, hi + 1)]
    return []


def build_lookup(acts: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Build fast O(1) lookup matching DanishLaw/Verify.lean semantics 1-to-1."""
    idx: Dict[str, Dict[str, Any]] = {}
    for did, act in acts.items():
        kaps = {k["id"] for k in act["kapitler"]}
        pars: Dict[str, Dict[str, Any]] = {}
        for p in act["paragraffer"]:
            stks: Dict[int, Dict[str, Any]] = {}
            for s in p["stykker"]:
                if s["num"] in stks:
                    continue  # Match Lean's `List.find?` (first match wins)
                ups: Dict[str, bool] = {}
                for u in s["underpunkter"]:
                    if u["label"] not in ups:
                        ups[u["label"]] = u["repealed"]
                stks[s["num"]] = {"repealed": s["repealed"], "ups": ups}
            p_entry = {"repealed": p["repealed"], "stks": stks}
            pars[p["id"]] = p_entry
            if "-" in p["id"]:
                for eid in _expand_numeric_range(p["id"]):
                    if eid not in pars:
                        pars[eid] = p_entry
        idx[did] = {
            "hasBody": act["hasBody"],
            "title": act["popularTitle"] or act["title"],
            "docType": act["docType"],
            "kaps": kaps,
            "pars": pars,
        }
    return idx


def classify_ref(ref: Dict[str, Any], lookup: Dict[str, Dict[str, Any]]) -> Tuple[str, str]:
    """Return `(status, detail)` matching Lean's `DanishLaw.Verify.verifyRef`."""
    sc = ref["scope"]
    if sc not in ("internal", "crossAct"):
        return (sc, "")
    tdid = ref["targetDocId"]
    t = lookup.get(tdid)
    if t is None or not t["hasBody"]:
        return ("externalOutOfCorpus", "target_no_body")
    tk = ref["targetKind"]
    if tk == "kapitel":
        kid = ref.get("kapitel") or ""
        return ("valid", "") if kid in t["kaps"] else ("missing", f"missing_kap:{kid}")
    pid = ref.get("paragraf")
    if not pid:
        return ("valid", "")
    pinfo = t["pars"].get(pid)
    if pinfo is None:
        return ("missing", f"missing_par:{pid}")
    if pinfo["repealed"]:
        return ("repealed", "paragraf_repealed")
    snum = ref.get("stk")
    if snum is None:
        return ("valid", "")
    sinfo = pinfo["stks"].get(snum)
    if sinfo is None:
        return ("missing", f"missing_stk:{pid}.{snum}")
    if sinfo["repealed"]:
        return ("repealed", "stk_repealed")
    nr = ref.get("nummer")
    if nr is None:
        return ("valid", "")
    u_rep = sinfo["ups"].get(nr)
    if u_rep is None:
        return ("missing", f"missing_up:{pid}.{snum}.{nr}")
    if u_rep:
        return ("repealed", "underpunkt_repealed")
    return ("valid", "")


def _row_fingerprint(row: Dict[str, Any]) -> str:
    key = "|".join([
        str(row.get("source_doc_id", "")),
        str(row.get("source_paragraf", "")),
        str(row.get("source_stk", "")),
        str(row.get("raw_citation", "")),
        str(row.get("scope", "")),
        str(row.get("target_doc_id", "")),
        str(row.get("target_paragraf", "")),
        str(row.get("target_stk", "")),
    ])
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _load_verbatim_text_for_sample(sample_rows: List[Dict[str, Any]]) -> None:
    """Attach full verbatim stykke text from raw XML or pre-2007 HTML for each sampled citation (Opus R3 #30)."""
    from lex_dania import build_alias_table, parse_lexdania_xml

    stat_idx = json.loads((ROOT / "data" / "statutes_index.json").read_text(encoding="utf-8"))
    aliases, _ = build_alias_table(stat_idx)
    bek_idx_p = ROOT / "data" / "bekendtgorelser_index.json"
    bek_idx = json.loads(bek_idx_p.read_text(encoding="utf-8")) if bek_idx_p.exists() else []
    meta_by_did = {}
    for e in stat_idx:
        did = e["slug"].replace("_", ":", 2)
        meta_by_did[did] = (ROOT / "data" / "xml_statutes" / f"{e['slug']}.xml", e)
    for e in bek_idx:
        did = e["slug"].replace("_", ":", 2)
        meta_by_did[did] = (ROOT / "data" / "xml_bekendtgorelser" / f"{e['slug']}.xml", e)

    parsed_cache: Dict[str, Dict[Tuple[str, int], str]] = {}
    for row in sample_rows:
        did = row["source_doc_id"]
        if did not in parsed_cache:
            txt_map: Dict[Tuple[str, int], str] = {}
            info = meta_by_did.get(did)
            if info and info[0].exists():
                act = parse_lexdania_xml(
                    xml_path=info[0],
                    slug=info[1]["slug"],
                    module_name=info[1]["module"],
                    eli=info[1]["eli"],
                    aliases=aliases,
                )
                for p in act.paragraffer:
                    for s in p.stykker:
                        txt_map[(p.id, s.num)] = s.text
            parsed_cache[did] = txt_map
        row["verbatim_stk_text"] = parsed_cache[did].get(
            (row["source_paragraf"], int(row["source_stk"])), ""
        )[:1800]
        row["row_fingerprint"] = _row_fingerprint(row)


def main() -> int:
    t0 = time.time()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    acts, kinds = load_corpora()
    lookup = build_lookup(acts)

    repealed_rows: List[Dict[str, Any]] = []
    missing_rows: List[Dict[str, Any]] = []
    unres_rows: List[Dict[str, Any]] = []
    eu_link_rows: List[Dict[str, Any]] = []

    # Pools for stratified 200-row random precision sample (50 per stratum)
    strata_pools: Dict[str, List[Dict[str, Any]]] = {
        "statute_internal": [],
        "statute_cross_act": [],
        "bek_all": [],
        "danish_to_eu": [],
    }

    for did, act in acts.items():
        src_title = act["popularTitle"] or act["title"]
        src_kind = kinds[did]

        for p in act["paragraffer"]:
            for s in p["stykker"]:
                for r in s["refs"]:
                    status, detail = classify_ref(r, lookup)
                    tdid = r["targetDocId"]
                    tinfo = lookup.get(tdid)
                    ttitle = tinfo["title"] if tinfo else ""

                    base_row = {
                        "source_doc_id": did,
                        "source_title": src_title[:90],
                        "source_kind": src_kind,
                        "source_paragraf": p["id"],
                        "source_stk": s["num"],
                        "raw_citation": r["raw"],
                        "scope": r["scope"],
                        "target_doc_id": tdid,
                        "target_title": ttitle[:90],
                        "target_kind": r["targetKind"],
                        "target_kapitel": r.get("kapitel") or "",
                        "target_paragraf": r.get("paragraf") or "",
                        "target_stk": "" if r.get("stk") is None else r["stk"],
                        "target_nummer": r.get("nummer") or "",
                        "status": status,
                        "detail": detail,
                    }

                    if status == "repealed":
                        repealed_rows.append(base_row)
                    elif status == "missing":
                        missing_rows.append(base_row)
                    elif status == "unresolvedAlias":
                        unres_rows.append(base_row)

                    if src_kind in ("statute", "bek") and tdid.startswith("celex:"):
                        eu_link_rows.append(base_row)

                    # Populate stratified sample pools (Danish sources only)
                    if src_kind == "statute" and r["scope"] == "internal":
                        strata_pools["statute_internal"].append(base_row)
                    elif src_kind == "statute" and r["scope"] == "crossAct" and not tdid.startswith("celex:"):
                        strata_pools["statute_cross_act"].append(base_row)
                    elif src_kind == "bek" and r["scope"] in ("internal", "crossAct") and not tdid.startswith("celex:"):
                        strata_pools["bek_all"].append(base_row)
                    elif src_kind in ("statute", "bek") and tdid.startswith("celex:") and r["scope"] == "crossAct":
                        strata_pools["danish_to_eu"].append(base_row)

    def write_csv(path: Path, rows: List[Dict[str, Any]], fields: List[str]) -> None:
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    core_fields = [
        "source_doc_id", "source_title", "source_kind", "source_paragraf", "source_stk",
        "raw_citation", "scope", "target_doc_id", "target_title", "target_kind",
        "target_kapitel", "target_paragraf", "target_stk", "target_nummer", "status", "detail",
    ]

    write_csv(RESULTS_DIR / "repealed-target-refs.csv", repealed_rows, core_fields)
    write_csv(RESULTS_DIR / "missing-refs.csv", missing_rows, core_fields)
    write_csv(RESULTS_DIR / "unresolved-aliases.csv", unres_rows, core_fields)
    write_csv(RESULTS_DIR / "eu-cross-links.csv", eu_link_rows, core_fields)

    # Deterministic seeded stratified 200-row sample (50 per stratum)
    rng = random.Random(20261209)
    sample_rows: List[Dict[str, Any]] = []
    for stratum, pool in strata_pools.items():
        k = min(50, len(pool))
        picks = rng.sample(pool, k)
        for idx_p, row in enumerate(picks, start=1):
            r_copy = dict(row)
            r_copy["sample_id"] = f"{stratum}_{idx_p:02d}"
            r_copy["stratum"] = stratum
            sample_rows.append(r_copy)

    _load_verbatim_text_for_sample(sample_rows)
    sample_fields = ["sample_id", "row_fingerprint", "stratum"] + core_fields + ["verbatim_stk_text"]
    write_csv(RESULTS_DIR / "f1-precision-sample.csv", sample_rows, sample_fields)

    summary = {
        "totalInstruments": len(acts),
        "repealedTargetRows": len(repealed_rows),
        "missingRefRows": len(missing_rows),
        "unresolvedAliasRows": len(unres_rows),
        "danishToEuLinks": len(eu_link_rows),
        "danishToEuValid": sum(1 for r in eu_link_rows if r["status"] == "valid"),
        "danishToEuMissing": sum(1 for r in eu_link_rows if r["status"] == "missing"),
        "danishToEuExternal": sum(1 for r in eu_link_rows if r["status"] == "externalExplicit"),
        "stratifiedSampleSize": len(sample_rows),
        "strataCounts": {k: len(v) for k, v in strata_pools.items()},
    }
    (RESULTS_DIR / "fault_export_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"[results] exported fault CSVs in {time.time() - t0:.2f}s:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
