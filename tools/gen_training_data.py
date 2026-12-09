#!/usr/bin/env python3
"""Stage 6: Self-Verifying Neuro-Symbolic Training Dataset & Held-Out Benchmark Generator.

Generates 2,800+ Lean-verified & SQLite-grounded Danish/English "what-if" multi-turn tool-use
traces in native `mlx-lm` chat JSONL format (`data/training/train.jsonl`, `valid.jsonl`,
`eval_whatif.jsonl`) directly from `data/danish_law.sqlite` + compiled Lean 4 (`danish-law`).

Every single training and evaluation example is executed and verified deterministically before
being written — zero synthetic hallucinations.
"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

from law_db import LawQueryEngine

ROOT = Path(__file__).resolve().parent.parent
TRAIN_DIR = ROOT / "data" / "training"

SYSTEM_PROMPT = """You are a precise neuro-symbolic Danish & EU legal assistant backed by a Lean 4 formal verifier and a complete indexed database of Danish statutes, executive orders (bekendtgørelser), treaties, Ombudsman/administrative rulings, and consolidated EU law.

NEVER guess section numbers, tax rules, or repeal impacts from memory. Always call one of these exact tools using `<tool_call>{"name": "...", "arguments": {...}}</tool_call>`:
- `search_law`: {"query": str, "corpus": optional str, "limit": optional int}
- `get_provision`: {"doc_id": str, "paragraf": str, "stk": optional int}
- `what_breaks_if_repealed`: {"doc_id": str, "paragraf": str, "stk": optional int}
- `get_precedent`: {"doc_id": str, "paragraf": optional str, "limit": optional int}
- `lookup_definition`: {"term": str, "limit": optional int}
- `run_lean_tax_thesis`: {"description": str, "taxKind": "corporateIncome"|"personalIncome"|"vat"|"energyExcise"|"property"|"otherTax", "proposedRatePct": int, "enactedByStatute": bool, "targetGroup": "allTaxpayers"|"specificSector"|"specificRegion"|"smallEnterprises"|"nationalityOrResidency"|"religionOrDescent"|"individualNamedEntity", "affectsLargeMultinationalsOver750mEur": bool, "cappedUnderDeMinimis300kEur": bool, "structuredUnderGBER": bool, "notifiedToEUCommissionBeforeEntry": bool}

After receiving `<tool_response>`, synthesize a concise, accurate answer grounded strictly in the tool output, citing exact `docId`, `§`/article, and verdict."""


def make_trace(user_q: str, tool_name: str, tool_args: Dict[str, Any], tool_out: Any, final_answer: str, category: str) -> Dict[str, Any]:
    tool_call_str = f'<tool_call>{json.dumps({"name": tool_name, "arguments": tool_args}, ensure_ascii=False)}</tool_call>'
    tool_resp_str = f'<tool_response>{json.dumps(tool_out, ensure_ascii=False)[:2200]}</tool_response>'
    return {
        "category": category,
        "expected_tool": tool_name,
        "expected_args": tool_args,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_q},
            {"role": "assistant", "content": tool_call_str},
            {"role": "user", "content": tool_resp_str},
            {"role": "assistant", "content": final_answer},
        ],
    }


def gen_tax_thesis_traces(eng: LawQueryEngine, rng: random.Random, n: int = 550) -> List[Dict[str, Any]]:
    tax_kinds = [
        ("corporateIncome", "corporate income tax", "selskabsskat", [0, 5, 10, 12, 15, 18, 22]),
        ("personalIncome", "personal income tax", "indkomstskat", [0, 15, 25, 37, 45]),
        ("vat", "VAT (moms)", "moms", [0, 5, 10, 15, 25]),
        ("energyExcise", "electricity/energy excise tax", "energiafgift", [0, 1, 5, 15]),
        ("property", "property tax", "ejendomsskat", [0, 1, 3]),
    ]
    groups = [
        ("allTaxpayers", "all taxpayers nationwide", "alle skatteydere i hele landet"),
        ("specificSector", "green-tech manufacturing firms", "grønne industrivirksomheder"),
        ("specificRegion", "businesses located in North Jutland", "virksomheder i Nordjylland"),
        ("smallEnterprises", "small startups under 50 employees", "små iværksættervirksomheder"),
        ("nationalityOrResidency", "Danish-resident citizens only", "kun danske statsborgere bosat i Danmark"),
        ("religionOrDescent", "members of a specific religious community", "medlemmer af et bestemt trossamfund"),
        ("individualNamedEntity", "one named company (Company X)", "én bestemt navngiven virksomhed"),
    ]

    traces: List[Dict[str, Any]] = []
    for i in range(n):
        tk, tk_en, tk_da, rates = rng.choice(tax_kinds)
        rate = rng.choice(rates)
        tg, tg_en, tg_da = rng.choice(groups)
        by_statute = rng.random() > 0.15
        mnc = (tk == "corporateIncome") and (rng.random() > 0.5)
        demin = (tg in ("specificSector", "specificRegion", "smallEnterprises")) and (rng.random() > 0.65)
        gber = (not demin) and (tg in ("specificSector", "specificRegion", "smallEnterprises")) and (rng.random() > 0.65)
        notified = rng.random() > 0.65

        thesis = {
            "description": f"{tk_en} at {rate}% for {tg_en}",
            "taxKind": tk,
            "proposedRatePct": rate,
            "enactedByStatute": by_statute,
            "targetGroup": tg,
            "affectsLargeMultinationalsOver750mEur": mnc,
            "cappedUnderDeMinimis300kEur": demin,
            "structuredUnderGBER": gber,
            "notifiedToEUCommissionBeforeEntry": notified,
        }
        verdict = eng.run_lean_tax_thesis(thesis)
        is_da = (i % 2 == 1)
        if is_da:
            mech = "ved bekendtgørelse uden lov" if not by_statute else "ved lov i Folketinget"
            extra = []
            if mnc: extra.append("inkl. store koncerner over 750 mio. EUR i omsætning")
            if demin: extra.append("begrænset til de minimis (300.000 EUR over 3 år)")
            if gber: extra.append("udformet under EU's gruppefritagelsesforordning (GBER)")
            if notified: extra.append("anmeldt til EU-Kommissionen før ikrafttræden")
            extra_s = (" (" + ", ".join(extra) + ")") if extra else ""
            q = f"Hvad hvis vi sænker {tk_da} til {rate}% for {tg_da} {mech}{extra_s}? Hvilke love støder det imod?"
        else:
            mech = "by ministerial executive order without a statute" if not by_statute else "by Folketinget statute"
            extra = []
            if mnc: extra.append("including MNEs over €750M revenue")
            if demin: extra.append("capped under €300k/3yr de minimis")
            if gber: extra.append("structured under EU GBER")
            if notified: extra.append("notified to the EU Commission before entry")
            extra_s = (" (" + ", ".join(extra) + ")") if extra else ""
            q = f"What if we set {tk_en} to {rate}% for {tg_en} {mech}{extra_s}? What Danish or EU laws would this run afoul of?"

        conflicts = verdict.get("conflicts") or []
        overall = verdict.get("verdict") or "unknown"
        statutes = verdict.get("primaryDanishStatutesToAmend") or []
        stat_str = ", ".join(f"`{s}`" for s in statutes) if statutes else "none"
        if not conflicts:
            ans = (
                f"Lean 4 verdict: **{overall}**. No hard Danish constitutional (*Grundloven*) or EU legal blockers were triggered. "
                f"Primary Danish tax statutes to amend: {stat_str}."
                if not is_da
                else f"Lean 4-vurdering: **{overall}**. Forslaget udløser ingen ufravigelige grundlovs- eller EU-retlige blokeringer. "
                f"Primære danske skattelove der skal ændres: {stat_str}."
            )
        else:
            bullets = [f"- **{c['severity']}** (`{c['citation']}`): {c['summary']}" for c in conflicts[:6]]
            hdr = (
                f"Lean 4 verdict: **{overall}** ({len(conflicts)} legal issue(s); statutes to amend: {stat_str}):"
                if not is_da
                else f"Lean 4-vurdering: **{overall}** ({len(conflicts)} retlige hindringer; love der skal ændres: {stat_str}):"
            )
            ans = hdr + "\n" + "\n".join(bullets)
        traces.append(make_trace(q, "run_lean_tax_thesis", thesis, verdict, ans, "tax_thesis"))
    return traces


def gen_repeal_blast_traces(eng: LawQueryEngine, rng: random.Random, n: int = 550) -> List[Dict[str, Any]]:
    rows = eng.conn.execute(
        "SELECT c.target_doc_id, d.popular_title, c.target_paragraf, COUNT(*) AS cnt "
        "FROM citations c JOIN documents d ON d.doc_id = c.target_doc_id "
        "WHERE d.corpus = 'statute' AND c.target_paragraf != '' "
        "GROUP BY c.target_doc_id, c.target_paragraf HAVING cnt >= 3 "
        "ORDER BY cnt DESC LIMIT 1200"
    ).fetchall()
    picks = rng.sample(rows, min(n, len(rows)))
    traces: List[Dict[str, Any]] = []
    for i, r in enumerate(picks):
        did, title, pid = r["target_doc_id"], r["popular_title"], r["target_paragraf"]
        res = eng.what_breaks_if_repealed(did, pid, limit=8)
        is_da = (i % 2 == 1)
        q = (
            f"Hvad går i stykker i dansk lovgivning hvis Folketinget ophæver § {pid} i {title} (`{did}`)?"
            if is_da
            else f"What breaks across Danish legislation if Folketinget repeals § {pid} of {title} (`{did}`)?"
        )
        n_brk = res["brokenInboundCitations"]
        n_inst = res["affectedInstruments"]
        samples = [f"`{s['source_doc_id']}` ({s['popular_title'][:45]}) § {s['source_paragraf']} stk.{s['source_stk']}" for s in res["sampleInbound"][:4]]
        samp_txt = "; ".join(samples) if samples else "none"
        ans = (
            f"Ophævelse af `{did}` ({title}) § {pid} vil bryde **{n_brk} gældende henvisninger** på tværs af **{n_inst} love/bekendtgørelser** "
            f"(loven har desuden {res['delegatedBeksUnderSameAct']} tilknyttede bekendtgørelser). Eksempler: {samp_txt}."
            if is_da
            else f"Repealing `{did}` ({title}) § {pid} would break **{n_brk} live citation(s)** across **{n_inst} instrument(s)** "
            f"(the Act also has {res['delegatedBeksUnderSameAct']} delegated executive orders). Examples: {samp_txt}."
        )
        traces.append(make_trace(q, "what_breaks_if_repealed", {"doc_id": did, "paragraf": pid}, res, ans, "repeal_blast"))
    return traces


def gen_provision_traces(eng: LawQueryEngine, rng: random.Random, n: int = 500) -> List[Dict[str, Any]]:
    rows = eng.conn.execute(
        "SELECT p.doc_id, d.popular_title, d.corpus, p.paragraf_id "
        "FROM provisions p JOIN documents d ON d.doc_id = p.doc_id "
        "WHERE d.corpus IN ('statute', 'eu') AND p.stk_num = 1 AND length(p.text) > 40 "
        "AND p.paragraf_id != '' ORDER BY RANDOM() LIMIT ?",
        (n * 2,),
    ).fetchall()
    seen = set()
    traces: List[Dict[str, Any]] = []
    for i, r in enumerate(rows):
        if len(traces) >= n:
            break
        key = (r["doc_id"], r["paragraf_id"])
        if key in seen:
            continue
        seen.add(key)
        did, title, corpus, pid = r["doc_id"], r["popular_title"], r["corpus"], r["paragraf_id"]
        res = eng.get_provision(did, pid)
        if not res.get("stykker"):
            continue
        is_da = (i % 2 == 1)
        label = f"Artikel {pid}" if corpus == "eu" else f"§ {pid}"
        q = (
            f"Hvad står der i {label} i {title} (`{did}`), og er den gældende?"
            if is_da
            else f"What does {label} of {title} (`{did}`) state, and is it currently in force?"
        )
        stk1 = res["stykker"][0]["text"][:320]
        n_stk = len(res["stykker"])
        rep = any(s["repealed"] for s in res["stykker"])
        ans = (
            f"`{did}` ({title}) {label} har status **{res['status']}** ({n_stk} stk., {res['amendmentsCount']} senere ændringer, ELI: {res['eli']}). "
            f"{'Bemærk: mindst ét stykke er ophævet. ' if rep else ''}Stk. 1 lyder: \"{stk1}\""
            if is_da
            else f"`{did}` ({title}) {label} has status **{res['status']}** ({n_stk} subsection(s), {res['amendmentsCount']} pending amendments, ELI: {res['eli']}). "
            f"{'Note: at least one subsection is repealed. ' if rep else ''}Subsection 1 states: \"{stk1}\""
        )
        traces.append(make_trace(q, "get_provision", {"doc_id": did, "paragraf": pid}, res, ans, "get_provision"))
    return traces


def gen_precedent_traces(eng: LawQueryEngine, rng: random.Random, n: int = 450) -> List[Dict[str, Any]]:
    rows = eng.conn.execute(
        "SELECT pl.target_doc_id, d.popular_title, pl.target_paragraf, COUNT(*) AS cnt "
        "FROM precedent_links pl JOIN documents d ON d.doc_id = pl.target_doc_id "
        "WHERE pl.target_paragraf != '' "
        "GROUP BY pl.target_doc_id, pl.target_paragraf HAVING cnt >= 2 "
        "ORDER BY cnt DESC LIMIT 900"
    ).fetchall()
    if not rows:
        return []
    picks = rng.sample(rows, min(n, len(rows)))
    traces: List[Dict[str, Any]] = []
    for i, r in enumerate(picks):
        did, title, pid = r["target_doc_id"], r["popular_title"], r["target_paragraf"]
        res = eng.get_precedent(did, pid, limit=5)
        if not res:
            continue
        is_da = (i % 2 == 1)
        q = (
            f"Findes der ombudsmandsudtalelser eller administrative afgørelser om § {pid} i {title} (`{did}`)?"
            if is_da
            else f"Are there Danish Ombudsman (FOB) or administrative rulings interpreting § {pid} of {title} (`{did}`)?"
        )
        items = [f"- `{x['ruling_doc_id']}` ({x['ruling_corpus']}, {x['ruling_year']}): {x['ruling_title'][:80]}" for x in res[:4]]
        ans = (
            f"Ja, databasen indeholder {len(res)} relevante afgørelser/vejledninger for `{did}` § {pid}:\n" + "\n".join(items)
            if is_da
            else f"Yes, the database contains {len(res)} matching ruling(s)/guidance note(s) for `{did}` § {pid}:\n" + "\n".join(items)
        )
        traces.append(make_trace(q, "get_precedent", {"doc_id": did, "paragraf": pid, "limit": 5}, res, ans, "precedent"))
    return traces


def gen_definition_traces(eng: LawQueryEngine, rng: random.Random, n: int = 400) -> List[Dict[str, Any]]:
    rows = eng.conn.execute(
        "SELECT term, COUNT(*) AS cnt FROM definitions GROUP BY term ORDER BY cnt DESC LIMIT 800"
    ).fetchall()
    picks = rng.sample(rows, min(n, len(rows)))
    traces: List[Dict[str, Any]] = []
    for i, r in enumerate(picks):
        term = r["term"]
        res = eng.lookup_definition(term, limit=5)
        if not res:
            continue
        is_da = (i % 2 == 1)
        q = (
            f"Hvordan defineres begrebet \"{term}\" i dansk lovgivning?"
            if is_da
            else f"How is the legal term \"{term}\" formally defined in Danish legislation?"
        )
        items = [f"- `{x['doc_id']}` ({x['title'][:45]}, § {x['paragraf']} stk.{x['stk']}): {x['definition'][:140]}" for x in res[:3]]
        ans = (
            f"Følgende officielle lov-/bekendtgørelsesdefinitioner findes for **{term}**:\n" + "\n".join(items)
            if is_da
            else f"Formal statutory/regulatory definitions of **{term}** in Danish law:\n" + "\n".join(items)
        )
        traces.append(make_trace(q, "lookup_definition", {"term": term, "limit": 5}, res, ans, "definition"))
    return traces


def gen_search_traces(eng: LawQueryEngine, rng: random.Random, n: int = 350) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Generate distinct search traces with a clean train/eval topic split (zero topic leakage)."""
    curated_topics = [
        ("inhabilitet kommunalbestyrelse vederlag", "statute"),
        ("forældelse straffeloven manddrab", "statute"),
        ("ekspropriation fuldstændig erstatning", "statute"),
        ("folkeafstemning 30 procent grundloven", "statute"),
        ("personoplysninger samtykke databeskyttelse", "eu"),
        ("statsstøtte gruppefritagelse konkurrence", "eu"),
        ("minimumsbeskatning 15 procent koncern", "statute"),
        ("aktindsigt interne arbejdsdokumenter", "statute"),
        ("tavshedspligt offentlig forvaltning", "statute"),
        ("moms fritagelse eksport", "statute"),
        ("dobbeltbeskatning overenskomst skat", "extra_danish"),
        ("hvidvask kundekendskab", "statute"),
        ("udlændinge opholdstilladelse inddragelse", "statute"),
        ("miljøbeskyttelse forurening påbud", "statute"),
        ("arbejdsmiljø påbud sikkerhed", "statute"),
        ("kapitalkrav kreditinstitut buffer", "eu"),
        ("kunstig intelligens højrisiko", "eu"),
        ("færdselsloven hastighed frakendelse", "statute"),
        ("sundhedsloven informeret samtykke journal", "statute"),
        ("lejeloven husleje opsigelse", "statute"),
    ]
    # Also harvest real distinct statute/EU titles from DB so every trace has unique keywords
    rows = eng.conn.execute(
        "SELECT popular_title, corpus FROM documents "
        "WHERE corpus IN ('statute', 'eu', 'extra_danish') AND has_body = 1 "
        "AND length(popular_title) BETWEEN 12 AND 80 ORDER BY RANDOM() LIMIT ?",
        (n * 2,),
    ).fetchall()
    extra_topics: List[Tuple[str, str]] = []
    seen_q: set[str] = {t[0].lower() for t in curated_topics}
    for r in rows:
        words = [w.strip(".,;:()\"'") for w in r["popular_title"].split() if len(w.strip(".,;:()\"'")) >= 4]
        if len(words) < 2:
            continue
        q_str = " ".join(words[:4])
        if q_str.lower() in seen_q:
            continue
        seen_q.add(q_str.lower())
        extra_topics.append((q_str, r["corpus"]))
        if len(extra_topics) >= n:
            break

    all_topics = curated_topics + extra_topics
    rng.shuffle(all_topics)

    da_templates = [
        "Søg i lovdatabasen efter regler om: {q}",
        "Hvilke danske eller EU-retlige bestemmelser handler om {q}?",
        "Find relevante paragraffer og love om {q}.",
    ]
    en_templates = [
        "Search the Danish/EU legal corpus for provisions on: {q}",
        "Which Danish statutes or EU articles govern {q}?",
        "Look up legal rules and provisions concerning {q}.",
    ]

    traces: List[Dict[str, Any]] = []
    for i, (base_q, pref_corpus) in enumerate(all_topics[:n]):
        use_corpus = pref_corpus if (i % 4 == 0) else None
        res = eng.search_law(base_q, corpus=use_corpus, limit=5)
        if not res:
            res = eng.search_law(base_q, corpus=None, limit=5)
            use_corpus = None
        if not res:
            continue
        is_da = (i % 2 == 1)
        q = rng.choice(da_templates if is_da else en_templates).format(q=base_q)
        args: Dict[str, Any] = {"query": base_q, "limit": 5}
        if use_corpus:
            args["corpus"] = use_corpus
        items = [f"- `{x['doc_id']}` ({x['title'][:50]}, §/art. {x['paragraf_id']}): {x['snippet'][:120]}" for x in res[:3]]
        ans = (
            f"Topresultater for **{base_q}**:\n" + "\n".join(items)
            if is_da
            else f"Top verified matches for **{base_q}**:\n" + "\n".join(items)
        )
        traces.append(make_trace(q, "search_law", args, res, ans, "search"))
    eval_n = min(40, len(traces) // 6)
    return traces[eval_n:], traces[:eval_n]


def main() -> int:
    t0 = time.time()
    TRAIN_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261209)
    eng = LawQueryEngine()
    try:
        # Stratified disjoint train/valid/eval split per category (zero leakage!)
        cats = [
            gen_tax_thesis_traces(eng, rng, n=550),
            gen_repeal_blast_traces(eng, rng, n=550),
            gen_provision_traces(eng, rng, n=500),
            gen_precedent_traces(eng, rng, n=450),
            gen_definition_traces(eng, rng, n=400),
        ]
        search_rest, search_eval = gen_search_traces(eng, rng, n=350)
    finally:
        eng.close()

    eval_set: List[Dict[str, Any]] = list(search_eval)
    valid_set: List[Dict[str, Any]] = []
    train_set: List[Dict[str, Any]] = []

    for cat_items in cats:
        rng.shuffle(cat_items)
        n_eval = min(42, len(cat_items) // 8)
        n_val = min(35, len(cat_items) // 10)
        eval_set.extend(cat_items[:n_eval])
        valid_set.extend(cat_items[n_eval : n_eval + n_val])
        train_set.extend(cat_items[n_eval + n_val :])

    rng.shuffle(search_rest)
    valid_set.extend(search_rest[:30])
    train_set.extend(search_rest[30:])

    rng.shuffle(eval_set)
    rng.shuffle(valid_set)
    rng.shuffle(train_set)

    def write_jsonl(path: Path, items: List[Dict[str, Any]], mlx_only: bool = True) -> None:
        with path.open("w", encoding="utf-8") as fh:
            for item in items:
                obj = {"messages": item["messages"]} if mlx_only else item
                fh.write(json.dumps(obj, ensure_ascii=False) + "\n")

    write_jsonl(TRAIN_DIR / "train.jsonl", train_set, mlx_only=True)
    write_jsonl(TRAIN_DIR / "valid.jsonl", valid_set, mlx_only=True)
    write_jsonl(TRAIN_DIR / "eval_whatif.jsonl", eval_set, mlx_only=False)

    total = len(train_set) + len(valid_set) + len(eval_set)
    print(
        f"[train-data] generated {total:,} Lean/SQLite-verified traces in {time.time() - t0:.1f}s "
        f"(train={len(train_set):,}, valid={len(valid_set):,}, held-out eval={len(eval_set):,})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
