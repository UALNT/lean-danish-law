# `lean-danish-law`

A Lean 4 formalization and verification engine for **Danish legislation**, inspired by [`richardsondx/lean-canadian-law`](https://github.com/richardsondx/lean-canadian-law) and `lexifina/lean-us-law`.

Fetches official **LexDania XML** and **pre-2007 full-text HTML** directly from [Retsinformation.dk](https://www.retsinformation.dk) plus **official consolidated Danish EU legislation (ELI XHTML)** from the [EU Publications Office Cellar API](https://publications.europa.eu), builds a unified source-namespaced JSONL corpus covering **10,279 legal instruments** (`1,545` Danish primary statutes `LOVH`/`LBKH` incl. *Grundloven* 1953 + `8,601` executive orders & royal decrees `BEKH`/`ANDH` + `133` consolidated EU Regulations, Directives & Treaties under `celex:`), verifies **372,230 cross-references across 162,117 `§§`/articles and 430,677 `stk.`** in **1.85 seconds** via a compiled **Lean 4 `IO` engine** (`Std.HashMap` + `Lean.Data.Json`), and encodes executable statutory, constitutional & tax-policy rules (`F6` layer) proved strictly in the **pure Lean 4 kernel** (zero `native_decide`).

## Architecture & Verification Philosophy

Following independent cross-model adversarial audits (Claude Opus), the repository strictly separates:
1. **Pure-Kernel Lean 4 Proofs (zero `native_decide`):**
   - [DanishLaw/Rules/Grundloven.lean](DanishLaw/Rules/Grundloven.lean) — *Danmarks Riges Grundlov* (1953) §§ 3, 42, 43, 70 & 73 (separation of powers, 1/3-MP referendum & 30%-quorum rules, tax-bill referendum exemption, no taxation without statute, religious/descent non-discrimination, expropriation full compensation & judicial review).
   - [DanishLaw/Rules/Inhabilitet.lean](DanishLaw/Rules/Inhabilitet.lean) — *Forvaltningsloven* §§ 2–4 & § 6 (*inhabilitet*, collegial body quorum+urgency rule, elections, regional/municipal remuneration exemption under § 4, stk. 3, 2. pkt., and notification/self-recusal under § 6).
   - [DanishLaw/Rules/Straffeloven.lean](DanishLaw/Rules/Straffeloven.lean) — *Straffeloven* § 15 (*kriminel lavalder*) and §§ 93, 93 a, 93 b (*forældelsesfrister*, including `MaxPenalty.life` for *manddrab* → no limitation, month-precision fixed penalties, stk. 2–4 floors/multi-offence rules, and Kapitel 13 a vs. treaty imprescriptibility).
   - [DanishLaw/Policy/ThesisTester.lean](DanishLaw/Policy/ThesisTester.lean) — Tax Policy Thesis Tester checking *Grundloven* §§ 3, 43, 70, ECHR Art. 14, TFEU Art. 107/108 State Aid, Fundamental Freedoms, EU Pillar Two 15% floor (*Minimumsbeskatningsloven*), VAT Directive, and Energy Tax Directive.
   - [DanishLaw/VerifyProofs.lean](DanishLaw/VerifyProofs.lean) — universal target-existence soundness theorems for the verifier.
2. **Scalable Lean 4 `IO` Corpus Engine (`lake exe danish-law`):**
   - Streams `data/corpus_statutes.jsonl` (1,545 `LOVH` + `LBKH`), `data/corpus_bekendtgorelser.jsonl` (8,601 `BEKH` + `ANDH`), and `data/corpus_eu.jsonl` (133 `celex:` EU instruments), resolving Danish cross-act links, *hjemmelslov* enabling statutes (`5,582 / 8,601`), and EU `artikel X, stk. Y, litra Z` links in ~1.8 seconds.
   - See [reports/audit_phase2.md](reports/audit_phase2.md) for the full combined audit report.
3. **Fail-Closed Grounding & Non-Gameable Flywheel (`tools/verify_grounding.py --live`):**
   - Exports 13 `SourceAnchor`s directly from Lean (`lake exe danish-law --dump-anchors`, zero regex over `.lean`).
   - Fetches **live Retsinformation.dk ELI XML & pre-2007 HTML** (no silent fallback to stale snapshots), verifying `Status == Valid`, `AccessionNumber`, raw canonical `<Paragraf>` XML/HTML SHA-256, `<Meta><Change>` post-LBK amendment count, and per-stykke Danish exception-cue coverage.
   - Evaluates `extract_references` Precision/Recall/F1 against a 40-case benchmark (`data/gold_citations.json`, **1.0000 F1**) and bounds every audit bucket via `tools/ratchet.json`.

## Roadmap

- [x] **Phase 1 — All 1,545 In-Force Primary Danish Statutes (`LOVH` + `LBKH`) + Hardened Adversarial Verification Flywheel**
- [x] **Phase 2 — All 8,601 In-Force Executive Orders & Royal Decrees (`BEKH` 8,471 + `ANDH` 130) + *Hjemmelslov* Cross-Linking**
- [x] **Phase 3 — Pre-2007 Full-Text HTML Recovery (2,666 instruments incl. *Grundloven* 1953) + Pure-Kernel *Grundloven* F6 Rules**
- [x] **Phase 4 — EU Law (`celex:` namespace):** 133 top-cited EU Regulations, Directives & Treaties from EUR-Lex Cellar cross-linked with Danish law (`artikel X, stk. Y, litra Z`).
- [x] **Phase 5 — Forensic & Legislative Tooling Parity (`F1`–`F5`):**
  - `F1` Per-fault CSV catalog (`results/repealed-target-refs.csv`, `results/missing-refs.csv`, `results/eu-cross-links.csv`) + seeded 200-row stratified precision audit (`results/f1-precision-report.md`: **95.5% unweighted [95% CI 91.7–97.6%], 94.2% pool-weighted**, with transparent fault-list triage).
  - `F2` Danish defined-term & Act-family consistency checker (`tools/check_definitions.py`: **10,828 formal definitions**, **181 BEK-vs-*hjemmelslov* shadows**).
  - `F4` Forensic fault-to-amending-act tracer (`tools/trace_faults.py`: **1,198 repealed-target citations** traced in `results/f4-traced.csv`).
  - `F5` Folketinget draft bill (*lovforslag*) linter (`tools/lint_bill.py` & `tools/fetch_and_lint_bills.py`): linted **10 live 2026 Folketinget bills** ([Bills/](Bills/), [results/f5-bills-report.md](results/f5-bills-report.md)) against all 10,279 Danish + consolidated EU instruments with consequential repeal blast radius & *Grundloven*/TFEU checklist.
- [x] **Phase 6 — Complete Danish & EU Legal Archive + Unified SQLite/FTS5/Lean 4 Query Engine:**
  - Full-corpus Lean 4 audit ([reports/audit_full_corpus.md](reports/audit_full_corpus.md)): **13,020 instruments** (`10,146` Danish statutes & BEKs + **2,874** consolidated EU Cellar acts) verified in **4.31s** — **200,075** `§§`/articles, **626,409** `stk.`, **479,218** cross-references (**417,582** Lean-verified valid refs, **2,414** Danish→EU cross-links).
  - Expanded local archive (`tools/fetch_extra_danish.py`, `tools/fetch_skat_jv.py`, `tools/fetch_meta_only_docling.py`, `tools/law_db.py`): **49,221 official documents** (**98.6% full body text** via LexDania XML + IBM Docling HTML/PDF recovery: `1,545` statutes [`98.1%` full text], `8,601` BEKs [`97.6%`], `13,650` amending acts/treaties/circulars [`99.7%`], **9,250** sections of Skatteministeriet's live *Den Juridiske Vejledning 2026-2* [`100%`], `2,874` consolidated EU acts, `2,551` FOB Ombudsman rulings [`100%`], `10,000` administrative rulings [`100%`], `750` Folketinget bills + *bemærkninger*) indexed into SQLite + FTS5 (`823,873` provisions, `479,218` citations, `37,132` precedent & guidance links, `10,828` formal definitions).
- [x] **Phase 7 — Local Apple Silicon MLX QLoRA Legal Copilot (`tools/ask_law.py`):**
  - Generated **2,792** Lean 4 & SQLite-verified Danish/English tool-use traces (`tools/gen_training_data.py`, stratified disjoint splits: `2,337` train / `205` valid / `250` held-out eval).
  - Fine-tuned a 25 MB 4-bit MLX LoRA adapter on `mlx-community/Qwen2.5-3B-Instruct-4bit` (`6.65M` trainable params, 16 layers, rank 8, 250 iters; val loss `2.365 → 0.358`) wired directly into `LawQueryEngine` + compiled Lean 4 `--test-thesis -`.

### Local LLM Evaluation (100 Held-Out Questions, Disjoint Eval Split)

| Metric | Base `Qwen2.5-3B-Instruct-4bit` | Fine-Tuned MLX LoRA (`danish-law-lora`) | Improvement |
| --- | ---: | ---: | ---: |
| **Valid Tool Call Rate** | `73.0%` (73/100) | **`100.0%`** (100/100) | **+27.0 pp** |
| **Exact Tool Accuracy** | `49.0%` (49/100) | **`100.0%`** (100/100) | **+51.0 pp** |
| **Exact Argument Accuracy** | `47.0%` (47/100) | **`99.0%`** (99/100) | **+52.0 pp** |
| Lean 4 Tax Policy Thesis (`tax_thesis`) | `0.0%` (0/19) | **`94.7%`** (19/19 tool, 18/19 exact args) | **+94.7 pp** |
| Precedent Lookup (`precedent`) | `5.3%` (1/19) | **`100.0%`** (19/19) | **+94.7 pp** |
| Exact Provision Lookup (`get_provision`) | `41.7%` (5/12) | **`100.0%`** (12/12) | **+58.3 pp** |

Full benchmark JSONs: [results/llm_eval_base.json](results/llm_eval_base.json) and [results/llm_eval_lora.json](results/llm_eval_lora.json).

## Usage

```bash
# Build pure-kernel Lean 4 library & IO verifier (~4 seconds)
lake build

# Audit primary statutes + EU law or all 10,279 statutes + BEKs + EU law
lake exe danish-law --audit data/corpus_statutes.jsonl data/corpus_eu.jsonl
lake exe danish-law --audit data/corpus_statutes.jsonl data/corpus_bekendtgorelser.jsonl data/corpus_eu.jsonl

# Lint a draft Folketinget lovforslag (F5) or test a tax policy thesis (supports stdin via `-`)
python3 tools/lint_bill.py --demo
python3 tools/test_thesis.py --demo

# Build unified 39,971-doc SQLite/FTS5/Lean 4 database & run local MLX LoRA copilot (Apple Silicon)
python3 tools/law_db.py --build
python3 tools/gen_training_data.py
.venv-mlx/bin/python tools/ask_law.py --adapter adapters/danish-law-lora \
  --question "Hvad hvis vi sænker selskabsskatten til 10% for grønne industrivirksomheder i Nordjylland ved bekendtgørelse uden lov?"

# Launch the interactive Neuro-Symbolic Web GUI (Copilot Chat, EUR-Lex Graph, Lean 4 Blueprint & Tax Lab)
.venv-mlx/bin/python tools/web_server.py --host 127.0.0.1 --port 8765
# Then open http://127.0.0.1:8765

# Run forensic F1/F2/F4 pipelines (per-fault CSVs, 200-row audit, definitions, amendment tracing)
python3 tools/export_faults.py && python3 tools/audit_precision.py
python3 tools/check_definitions.py && python3 tools/trace_faults.py

# Run unit tests, gold-set precision/recall, and fail-closed LIVE grounding checks
python3 -m unittest discover -s tools -p 'test_*.py' -v
python3 tools/verify_grounding.py --live

# Re-harvest LexDania XMLs and rebuild Phase 1 + Phase 2 JSONL corpora
python3 tools/fetch_statutes.py --workers 8 --force
python3 tools/generate.py
python3 tools/generate_phase2.py --workers 8
```
