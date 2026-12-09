#!/usr/bin/env python3
"""Evaluate `lex_dania.extract_references` precision, recall, and F1 against
the annotated gold set (`data/gold_citations.json`).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Set, Tuple

from lex_dania import DEFAULT_ACT_ALIASES, build_alias_table, extract_references

ROOT = Path(__file__).resolve().parent.parent


def ref_tuple(d: Dict) -> Tuple:
    # Enforce exact `targetDocId` for all resolved scopes (`internal`, `crossAct`, including `celex:` EU targets),
    # and scope+coordinates (avoiding overfitting to display-string truncation) for non-resolved scopes.
    tdoc = d["targetDocId"] if d["scope"] in ("internal", "crossAct") else d["scope"]
    return (
        d["scope"],
        tdoc,
        d["targetKind"],
        d.get("kapitel"),
        d.get("paragraf"),
        d.get("stk"),
        d.get("nummer"),
    )


def evaluate_gold() -> Dict[str, float]:
    gold = json.loads((ROOT / "data" / "gold_citations.json").read_text(encoding="utf-8"))
    index_path = ROOT / "data" / "statutes_index.json"
    if index_path.exists():
        aliases, _ = build_alias_table(json.loads(index_path.read_text(encoding="utf-8")))
    else:
        aliases = DEFAULT_ACT_ALIASES

    tp = fp = fn = 0
    mismatches = []

    for item in gold:
        predicted_objs = extract_references(
            item["text"],
            item["currentDocId"],
            item["currentParagraf"],
            aliases,
            is_bek=bool(item.get("isBek", False)),
            hjemmelslov_doc_id=item.get("hjemmelslovDocId"),
        )
        pred_set: Set[Tuple] = {
            (
                r.scope,
                r.target_doc_id if r.scope in ("internal", "crossAct") else r.scope,
                r.target_kind,
                r.kapitel,
                r.paragraf,
                r.stk,
                r.nummer,
            )
            for r in predicted_objs
        }
        exp_set: Set[Tuple] = {ref_tuple(e) for e in item["expected"]}

        case_tp = len(pred_set & exp_set)
        case_fp = len(pred_set - exp_set)
        case_fn = len(exp_set - pred_set)
        tp += case_tp
        fp += case_fp
        fn += case_fn
        if case_fp or case_fn:
            mismatches.append((item["id"], sorted(pred_set - exp_set), sorted(exp_set - pred_set)))

    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "cases": len(gold),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "mismatches": mismatches,
    }


def main() -> int:
    res = evaluate_gold()
    print(
        f"Gold Set ({res['cases']} cases): "
        f"TP={res['tp']} FP={res['fp']} FN={res['fn']} | "
        f"Precision={res['precision']:.4f} Recall={res['recall']:.4f} F1={res['f1']:.4f}"
    )
    for cid, extra, missed in res["mismatches"]:
        print(f"  [DIFF] {cid}:")
        if extra:
            print(f"    FP (extra) : {extra}")
        if missed:
            print(f"    FN (missed): {missed}")
    return 0 if res["f1"] >= 0.95 else 1


if __name__ == "__main__":
    raise SystemExit(main())
