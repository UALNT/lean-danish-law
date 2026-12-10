# `lean-danish-law`

A Lean 4 formalization and verification engine for **Danish legislation**, inspired by [`richardsondx/lean-canadian-law`](https://github.com/richardsondx/lean-canadian-law) and `lexifina/lean-us-law`.

Fetches official **LexDania XML** and **pre-2007 full-text HTML** directly from [Retsinformation.dk](https://www.retsinformation.dk) plus **official consolidated Danish EU legislation (ELI XHTML)** from the [EU Publications Office Cellar API](https://publications.europa.eu), builds a unified source-namespaced JSONL corpus covering **10,279 legal instruments** (`1,545` Danish primary statutes `LOVH`/`LBKH` incl. *Grundloven* 1953 + `8,601` executive orders & royal decrees `BEKH`/`ANDH` + `133` consolidated EU Regulations, Directives & Treaties under `celex:`), verifies **372,230 cross-references across 162,117 `§§`/articles and 430,677 `stk.`** in **1.85 seconds** via a compiled **Lean 4 `IO` engine** (`Std.HashMap` + `Lean.Data.Json`), and encodes executable statutory, constitutional & tax-policy rules (`F6` layer) proved strictly in the **pure Lean 4 kernel** (zero `native_decide`).

## Architecture & Verification Philosophy

Following independent cross-model adversarial audits (Claude Opus), the repository strictly separates:
1. **Pure-Kernel Lean 4 Proofs (zero `native_decide`):**
   - [DanishLaw/Rules/Grundloven.lean](DanishLaw/Rules/Grundloven.lean) — *Danmarks Riges Grundlov* (1953) §§ 3, 42, 43, 70 & 73 (separation of powers, 1/3-MP referendum & 30%-quorum rules, tax-bill referendum exemption, no taxation without statute, religious/descent non-discrimination, expropriation full compensation & judicial review).
   - [DanishLaw/Rules/Inhabilitet.lean](DanishLaw/Rules/Inhabilitet.lean) — *Forvaltningsloven* §§ 2–4 & § 6 (*inhabilitet*, collegial body quorum+urgency rule, elections, regional/municipal remuneration exemption under § 4, stk. 3, 2. pkt., and notification/self-recusal under § 6).
   - [DanishLaw/Rules/Straffeloven.lean](DanishLaw/Rules/Straffeloven.lean) — *Straffeloven* § 15 (*kriminel lavalder*) and §§ 93, 93 a, 93 b (*forældelsesfrister*, including `MaxPenalty.life` for *manddrab* → no limitation, month-precision fixed penalties, stk. 2–4 floors/multi-offence rules, and Kapitel 13 a vs. treaty imprescriptibility).
   - [DanishLaw/Rules/Told.lean](DanishLaw/Rules/Told.lean) — **Speditør-repræsentation & Toldhæftelse (All 14 Corners):** EU Customs Code (EUTK `celex:32013R0952` arts. 15, 18, 19, 51, 77–84, 103, 170, 182), *Toldloven* (`lta:2022:29` §§ 30a, 39, 81), *Momsloven* §§ 46–47, CBAM 2026 (`celex:32023R0956`), EUDR (`celex:32023R1115`), Dual-Use/Sanctions, H7 IOSS/Courier e-commerce, and sub-agent substitution traps — **12 universal `∀` pure-kernel theorems** & **3 live SHA-256 anchors**.
   - [DanishLaw/Policy/ThesisTester.lean](DanishLaw/Policy/ThesisTester.lean) — Tax Policy Thesis Tester checking *Grundloven* §§ 3, 43, 70, ECHR Art. 14, TFEU Art. 107/108 State Aid, Fundamental Freedoms, EU Pillar Two 15% floor (*Minimumsbeskatningsloven*), VAT Directive, and Energy Tax Directive.
   - [DanishLaw/VerifyProofs.lean](DanishLaw/VerifyProofs.lean) — universal target-existence soundness theorems for the verifier.
2. **Scalable Lean 4 `IO` Corpus Engine (`lake exe danish-law`):**
   - Streams `data/corpus_statutes.jsonl` (1,545 `LOVH` + `LBKH`), `data/corpus_bekendtgorelser.jsonl` (8,601 `BEKH` + `ANDH`), and `data/corpus_eu.jsonl` (133 `celex:` EU instruments), resolving Danish cross-act links, *hjemmelslov* enabling statutes (`5,582 / 8,601`), and EU `artikel X, stk. Y, litra Z` links in ~1.8 seconds.
   - See [reports/audit_phase2.md](reports/audit_phase2.md) for the full combined audit report.
3. **Fail-Closed Grounding & Non-Gameable Flywheel (`tools/verify_grounding.py --live`):**
   - Exports **16 `SourceAnchor`s** directly from Lean (`lake exe danish-law --dump-anchors`, zero regex over `.lean`).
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
  - Expanded local archive (`tools/fetch_extra_danish.py`, `tools/fetch_skat_jv.py`, `tools/fetch_meta_only_docling.py`, `tools/fetch_skm_cases.py`, `tools/law_db.py`): **54,706 official documents** (**98.7% full body text** via LexDania XML + IBM Docling HTML/PDF recovery across **9 corpora**: `1,545` statutes, `8,601` BEKs, `13,650` amending acts/treaties/circulars, **9,250** sections of Skatteministeriet's live *Den Juridiske Vejledning 2026-2*, **5,485** Danish `SKM` court & tribunal rulings [`HR`, `ØLR`, `VLR`, `LR`, `BR` + customs/VAT `LSR`/`SR`], `2,874` consolidated EU acts, `2,551` FOB Ombudsman rulings, `10,000` administrative rulings, `750` Folketinget bills + *bemærkninger*) indexed into SQLite + FTS5 (`862,359` provisions, `479,218` citations, `40,914` precedent & guidance links, `10,828` formal definitions).
- [x] **Phase 7 — Local Apple Silicon MLX QLoRA Legal Copilots (`3B` + Compact `1.5B` Edge Model):**
  - Generated **3,300** Lean 4 & SQLite-verified Danish/English tool-use traces (`tools/gen_training_data.py`, stratified disjoint splits: `2,768` train / `240` valid / `292` held-out eval) covering statutes, `skat_jv`, `skm_case`, tax theses, and all 14 speditør-repræsentation corners (`run_lean_customs_rep`).
  - Fine-tuned both `Qwen2.5-3B-Instruct-4bit` (`adapters/danish-law-lora`, 25 MB adapter) and an ultra-compact **`Qwen2.5-1.5B-Instruct-4bit` (`adapters/danish-law-1.5b-lora`, 880 MB base + 20 MB adapter; val loss `2.613 → 0.258`)** running at ~1.0s/query on Apple M5.
- [x] **Phase 8 — Verifiable EU & Danish Legal Logic MCP Server + Live Export/Sanctions Trade Intel:**
  - **MCP Server (`tools/mcp_server.py` + `tools/a2a_specialist.py` + `tools/legal_researcher.py`):** Zero-dependency JSON-RPC 2.0 `stdio` & Streamable HTTP (`/mcp`, `/health`) server exposing **13 read-only (`readOnlyHint: true`) proof-carrying tools** — led by three Agent-to-Agent specialist endpoints:
    1. **`assess_customs_case`** (structured customs/CBAM/EUDR/sanctions → pure-kernel Lean 4 + counterfactual `missingCriticalFacts` + DB-verified SKM/JV + clean `out_of_scope` abstention)
    2. **`research_danish_law`** (behind-the-MCP 4-hop graph researcher & Context Firewall across 54,706 docs with optional local `1.5B` MLX distillation — **74.1% context compression** before handing verified evidence to frontier agents)
    3. **`triage_customs_document`** (on-prem unstructured email/POA/invoice → Lean 4 + EU FSF/OFAC SDN returning `AUTO_CLEAR`, `ESCALATE_BLOCKED`, or `ESCALATE_NEEDS_CLARIFICATION`)
    alongside `search_law`, `get_provision`, `what_breaks_if_repealed`, `get_precedent`, `lookup_definition`, `get_legal_graph`, `run_lean_customs_rep`, `run_lean_tax_thesis`, `screen_sanctions`, `lookup_destination_tariff` + `lean://danish-law/blueprint`.
  - **A2A Contract & Context Firewall Benchmarks ([results/a2a_contract_eval.json](results/a2a_contract_eval.json), [results/research_firewall_eval.json](results/research_firewall_eval.json)):**
    - 30-case A2A contract: **100.0% Hard-Blocker Recall (12/12)**, **100.0% Counterfactual Missing-Fact Detection (7/7)**, **100.0% Liability Precision (5/5)**, **100.0% Out-of-Scope Abstention (6/6)**, **100.0% Citation Integrity (149/149)** at **120.6 ms p50**.
    - Behind-MCP Context Firewall & On-Prem Triage (live `1.5B` MLX on M5): **100.0% 4-Hop Discovery Recall (8/8)**, **74.1% Context Compression** (`263,187 → 68,201` chars), **100.0% Triage Routing Accuracy (8/8)**, **100.0% Citation Integrity (140/140)**.
  - **Live Trade & Sanctions Intelligence (`tools/trade_intel.py`):** Official **EU Financial Sanctions File (`EU FSF`)** + **US Treasury `OFAC SDN`** (**50,859** records cached locally with SHA-256 audit digests) plus live destination tariff APIs (**UK Gov Trade Tariff API v2**, **USITC HTS REST API**, **EU Access2Markets**) & deterministic CBAM/EUDR HS triggers.

### Local LLM Evaluation (100 Held-Out Questions, Disjoint Eval Splits)

#### Compact Edge Model: `Qwen2.5-1.5B-Instruct-4bit` (880 MB + 20 MB LoRA, 7 Categories incl. 14-Corner Speditør & SKM)

| Metric | Base `Qwen2.5-1.5B-Instruct-4bit` | Fine-Tuned MLX LoRA (`danish-law-1.5b-lora`) | Improvement |
| --- | ---: | ---: | ---: |
| **Valid Tool Call Rate** | `0.0%` (0/100) | **`100.0%`** (100/100) | **+100.0 pp** |
| **Exact Tool Accuracy** | `0.0%` (0/100) | **`100.0%`** (100/100) | **+100.0 pp** |
| **Exact Argument Accuracy** | `0.0%` (0/100) | **`94.0%`** (94/100) | **+94.0 pp** |
| Lean 4 Tax Policy (`tax_thesis`) | `0.0%` (0/15) | **`100.0%`** (15/15) | **+100.0 pp** |
| Lean 4 Speditør 14-Corner (`customs_rep`) | `0.0%` (0/11) | **`100.0%` tool** (11/11), `45.5%` all-27-keys (5/11) | **+100.0 pp tool** |
| SKM/FOB Precedent (`precedent`) | `0.0%` (0/8) | **`100.0%`** (8/8) | **+100.0 pp** |
| Exact Provision (`get_provision`) | `0.0%` (0/21) | **`100.0%`** (21/21) | **+100.0 pp** |
| Repeal Blast Radius (`repeal_blast`) | `0.0%` (0/16) | **`100.0%`** (16/16) | **+100.0 pp** |
| Legal Definitions (`definition`) | `0.0%` (0/12) | **`100.0%`** (12/12) | **+100.0 pp** |
| Multi-Corpus Search (`search`) | `0.0%` (0/17) | **`100.0%`** (17/17) | **+100.0 pp** |

Full `1.5B` benchmark JSONs: [results/llm_eval_1.5b_base.json](results/llm_eval_1.5b_base.json) and [results/llm_eval_1.5b_lora.json](results/llm_eval_1.5b_lora.json).

#### `Qwen2.5-3B-Instruct-4bit` (1.8 GB + 25 MB LoRA, 6 Categories)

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

# Run the Verifiable EU & Danish Legal Logic MCP Server (stdio or Streamable HTTP)
python3 tools/mcp_server.py                        # stdio (for Claude Desktop / Cursor / Antigravity)
python3 tools/mcp_server.py --http --port 8766     # Streamable HTTP at http://127.0.0.1:8766/mcp

# Screen live EU FSF + US OFAC SDN sanctions & check UK/US/EU destination tariffs + CBAM/EUDR
python3 tools/trade_intel.py --refresh
python3 tools/trade_intel.py --sanctions "Gazprom"
python3 tools/trade_intel.py --tariff 7208100000 --dest GB

# Build unified 54,706-doc SQLite/FTS5/Lean 4 database & run compact 1.5B MLX LoRA copilot (Apple Silicon)
python3 tools/law_db.py --build
python3 tools/gen_training_data.py
.venv-mlx/bin/python tools/ask_law.py \
  --model mlx-community/Qwen2.5-1.5B-Instruct-4bit \
  --adapter adapters/danish-law-1.5b-lora \
  --question "Vurdér speditørens toldhæftelse ved direkte repræsentation for en ikke-EU-kunde med CBAM-varer."

# Launch the interactive Neuro-Symbolic Web GUI (Copilot, 5-Tier Constellation, Lean Blueprint, Tax & Speditør Labs)
.venv-mlx/bin/python tools/web_server.py --host 127.0.0.1 --port 8765 \
  --model mlx-community/Qwen2.5-1.5B-Instruct-4bit --adapter adapters/danish-law-1.5b-lora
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
