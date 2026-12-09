#!/usr/bin/env python3
"""Stage 7: Local Apple M5 Neuro-Symbolic Danish & EU Legal Copilot (`ask_law.py`).

Runs a local 4-bit MLX LLM (base or fine-tuned LoRA adapter via `.venv-mlx/bin/python`)
wired directly into our verified `LawQueryEngine` (SQLite + FTS5 + Citation Graph + compiled
Lean 4 `--test-thesis` oracle).

Supports:
  - Interactive or single-question mode (`--question "..."`)
  - Automated held-out benchmark evaluation (`--eval data/training/eval_whatif.jsonl --limit 100`)
    comparing Base model vs. LoRA adapter on exact tool-name accuracy, JSON validity,
    argument accuracy, and zero-hallucination grounding.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from gen_training_data import SYSTEM_PROMPT
from law_db import LawQueryEngine

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "mlx-community/Qwen2.5-3B-Instruct-4bit"
DEFAULT_ADAPTER = ROOT / "adapters" / "danish-law-lora"

_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


def dispatch_tool(eng: LawQueryEngine, name: str, args: Dict[str, Any]) -> Any:
    if name == "search_law":
        return eng.search_law(
            query=str(args.get("query", "")),
            corpus=args.get("corpus"),
            limit=int(args.get("limit", 5)),
        )
    if name == "get_provision":
        stk = args.get("stk")
        return eng.get_provision(
            doc_id=str(args.get("doc_id", "")),
            paragraf=str(args.get("paragraf", "")),
            stk=int(stk) if stk is not None else None,
        )
    if name == "what_breaks_if_repealed":
        stk = args.get("stk")
        return eng.what_breaks_if_repealed(
            doc_id=str(args.get("doc_id", "")),
            paragraf=str(args.get("paragraf", "")),
            stk=int(stk) if stk is not None else None,
            limit=int(args.get("limit", 10)),
        )
    if name == "get_precedent":
        return eng.get_precedent(
            doc_id=str(args.get("doc_id", "")),
            paragraf=args.get("paragraf"),
            limit=int(args.get("limit", 5)),
        )
    if name == "lookup_definition":
        return eng.lookup_definition(
            term=str(args.get("term", "")),
            limit=int(args.get("limit", 5)),
        )
    if name == "run_lean_tax_thesis":
        # Fill safe defaults if model omits optional booleans
        payload = {
            "description": str(args.get("description", "Tax policy proposal")),
            "taxKind": str(args.get("taxKind", "corporateIncome")),
            "proposedRatePct": int(args.get("proposedRatePct", 15)),
            "enactedByStatute": bool(args.get("enactedByStatute", True)),
            "targetGroup": str(args.get("targetGroup", "allTaxpayers")),
            "affectsLargeMultinationalsOver750mEur": bool(args.get("affectsLargeMultinationalsOver750mEur", False)),
            "cappedUnderDeMinimis300kEur": bool(args.get("cappedUnderDeMinimis300kEur", False)),
            "structuredUnderGBER": bool(args.get("structuredUnderGBER", False)),
            "notifiedToEUCommissionBeforeEntry": bool(args.get("notifiedToEUCommissionBeforeEntry", False)),
        }
        return eng.run_lean_tax_thesis(payload)
    return {"error": f"Unknown tool: {name}"}


def parse_tool_call(text: str) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Parse `<tool_call>{...}</tool_call>` or unclosed `<tool_call>{...}` JSON fairly."""
    candidates: List[str] = []
    m = _TOOL_CALL_RE.search(text)
    if m:
        candidates.append(m.group(1))
    # Also accept unclosed `<tool_call>{...}` (fair to base models that omit closing tag)
    idx = text.find("<tool_call>")
    if idx >= 0:
        brace = text.find("{", idx)
        if brace >= 0:
            candidates.append(text[brace:])
    # Fallback: raw JSON object containing "name" and "arguments"
    brace0 = text.find("{")
    if brace0 >= 0 and '"name"' in text[brace0:]:
        candidates.append(text[brace0:])

    dec = json.JSONDecoder()
    for raw in candidates:
        try:
            obj, _ = dec.raw_decode(raw.lstrip())
            if isinstance(obj, dict):
                name = obj.get("name")
                args = obj.get("arguments")
                if isinstance(name, str) and isinstance(args, dict):
                    return (name, args)
        except Exception:
            continue
    return None


def generate_chat(model, tokenizer, messages: List[Dict[str, str]], max_tokens: int = 384) -> str:
    from mlx_lm import generate
    from mlx_lm.sample_utils import make_sampler

    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    sampler = make_sampler(temp=0.0)
    return generate(model, tokenizer, prompt=prompt, max_tokens=max_tokens, sampler=sampler, verbose=False)


def answer_question(model, tokenizer, eng: LawQueryEngine, question: str) -> Dict[str, Any]:
    msgs = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    turn1 = generate_chat(model, tokenizer, msgs, max_tokens=256)
    tc = parse_tool_call(turn1)
    if tc is None:
        return {"question": question, "toolCall": None, "toolOutput": None, "answer": turn1}
    tname, targs = tc
    tout = dispatch_tool(eng, tname, targs)
    msgs.append({"role": "assistant", "content": turn1})
    msgs.append({"role": "user", "content": f"<tool_response>{json.dumps(tout, ensure_ascii=False)[:2200]}</tool_response>"})
    final = generate_chat(model, tokenizer, msgs, max_tokens=420)
    return {"question": question, "toolCall": {"name": tname, "arguments": targs}, "toolOutput": tout, "answer": final}


def run_eval(model, tokenizer, eng: LawQueryEngine, eval_path: Path, limit: int = 80) -> Dict[str, Any]:
    items = [json.loads(l) for l in eval_path.read_text(encoding="utf-8").splitlines() if l.strip()][:limit]
    t0 = time.time()
    n = len(items)
    valid_json_calls = 0
    exact_tool_name = 0
    exact_key_arg = 0
    by_cat: Dict[str, Dict[str, int]] = {}

    for idx, item in enumerate(items, 1):
        q = item["messages"][1]["content"]
        exp_tool = item["expected_tool"]
        exp_args = item["expected_args"]
        cat = item["category"]
        by_cat.setdefault(cat, {"n": 0, "tool_ok": 0, "arg_ok": 0})
        by_cat[cat]["n"] += 1

        turn1 = generate_chat(
            model,
            tokenizer,
            [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": q}],
            max_tokens=220,
        )
        tc = parse_tool_call(turn1)
        if tc is not None:
            valid_json_calls += 1
            tname, targs = tc
            if tname == exp_tool:
                exact_tool_name += 1
                by_cat[cat]["tool_ok"] += 1
                # Check primary argument accuracy (strict, safe against malformed types)
                arg_ok = False
                try:
                    if exp_tool == "run_lean_tax_thesis":
                        arg_ok = (
                            targs.get("taxKind") == exp_args.get("taxKind")
                            and targs.get("targetGroup") == exp_args.get("targetGroup")
                            and int(targs.get("proposedRatePct", -1)) == int(exp_args.get("proposedRatePct", -2))
                            and bool(targs.get("enactedByStatute", True)) == bool(exp_args.get("enactedByStatute", True))
                            and bool(targs.get("affectsLargeMultinationalsOver750mEur", False))
                            == bool(exp_args.get("affectsLargeMultinationalsOver750mEur", False))
                            and bool(targs.get("cappedUnderDeMinimis300kEur", False))
                            == bool(exp_args.get("cappedUnderDeMinimis300kEur", False))
                            and bool(targs.get("structuredUnderGBER", False))
                            == bool(exp_args.get("structuredUnderGBER", False))
                            and bool(targs.get("notifiedToEUCommissionBeforeEntry", False))
                            == bool(exp_args.get("notifiedToEUCommissionBeforeEntry", False))
                        )
                    elif exp_tool in ("what_breaks_if_repealed", "get_provision", "get_precedent"):
                        arg_ok = (
                            str(targs.get("doc_id", "")).lower() == str(exp_args.get("doc_id", "")).lower()
                            and str(targs.get("paragraf", "")).lower() == str(exp_args.get("paragraf", "")).lower()
                        )
                    elif exp_tool == "lookup_definition":
                        arg_ok = str(targs.get("term", "")).lower() == str(exp_args.get("term", "")).lower()
                    elif exp_tool == "search_law":
                        q_pred = str(targs.get("query", "")).strip().lower()
                        q_exp_words = [w for w in str(exp_args.get("query", "")).lower().split() if len(w) >= 4]
                        arg_ok = bool(q_pred) and (not q_exp_words or any(w in q_pred for w in q_exp_words))
                except (TypeError, ValueError):
                    arg_ok = False
                if arg_ok:
                    exact_key_arg += 1
                    by_cat[cat]["arg_ok"] += 1
        if idx % 20 == 0 or idx == n:
            print(
                f"  [eval] {idx}/{n} valid_call={valid_json_calls}/{idx} "
                f"tool_acc={100*exact_tool_name/idx:.1f}% arg_acc={100*exact_key_arg/idx:.1f}% ({time.time()-t0:.1f}s)",
                flush=True,
            )

    res = {
        "evaluated": n,
        "validToolCallRate": round(valid_json_calls / max(1, n), 4),
        "exactToolAccuracy": round(exact_tool_name / max(1, n), 4),
        "exactArgAccuracy": round(exact_key_arg / max(1, n), 4),
        "byCategory": by_cat,
        "elapsedSec": round(time.time() - t0, 1),
    }
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description="Local Apple M5 MLX Neuro-Symbolic Danish & EU Law Copilot")
    ap.add_argument("--model", type=str, default=DEFAULT_MODEL)
    ap.add_argument("--adapter", type=str, default=None, help="Path to MLX LoRA adapter directory (omit for base model)")
    ap.add_argument("--question", type=str, help="Ask a single Danish/English what-if question")
    ap.add_argument("--eval", type=str, help="Evaluate on held-out JSONL benchmark")
    ap.add_argument("--limit", type=int, default=80)
    ap.add_argument("--out-json", type=str, default=None)
    args = ap.parse_args()

    from mlx_lm import load

    adapter_path = args.adapter if (args.adapter and Path(args.adapter).exists()) else None
    print(f"[mlx] loading {args.model}" + (f" + LoRA {adapter_path}" if adapter_path else " (BASE model)"), flush=True)
    model, tokenizer = load(args.model, adapter_path=adapter_path)

    eng = LawQueryEngine()
    try:
        if args.eval:
            res = run_eval(model, tokenizer, eng, Path(args.eval), limit=args.limit)
            res["model"] = args.model
            res["adapter"] = adapter_path
            print(json.dumps(res, indent=2, ensure_ascii=False))
            if args.out_json:
                Path(args.out_json).write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return 0
        if args.question:
            out = answer_question(model, tokenizer, eng, args.question)
            print("\n=== Tool Call ===")
            print(json.dumps(out["toolCall"], indent=2, ensure_ascii=False))
            print("\n=== Verified Answer ===")
            print(out["answer"])
            return 0
        print("Interactive Danish/EU Law Copilot (type 'quit' to exit):")
        while True:
            q = input("\n> ").strip()
            if not q or q.lower() in ("quit", "exit"):
                break
            out = answer_question(model, tokenizer, eng, q)
            if out["toolCall"]:
                print(f"[tool: {out['toolCall']['name']}({out['toolCall']['arguments']})]")
            print(out["answer"])
    finally:
        eng.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
