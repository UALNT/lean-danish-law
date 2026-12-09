# `lean-danish-law`

A Lean 4 formalization and verification engine for **Danish legislation**, inspired by [`richardsondx/lean-canadian-law`](https://github.com/richardsondx/lean-canadian-law) and `lexifina/lean-us-law`.

Fetches official **LexDania XML** and **pre-2007 full-text HTML** directly from [Retsinformation.dk](https://www.retsinformation.dk) via European Legislation Identifier (ELI) URIs (open data under *ophavsretslovens § 9*), builds a source-namespaced JSONL corpus covering **10,146 in-force Danish legal instruments** (`1,545` primary statutes `LOVH`/`LBKH` incl. *Grundloven* 1953 & *Statsskatteloven* 1922 + `8,601` executive orders & royal decrees `BEKH`/`ANDH`), verifies **344,528 cross-references across 153,630 `§§` and 381,160 `stk.`** in **1.77 seconds** via a compiled **Lean 4 `IO` engine** (`Std.HashMap` + `Lean.Data.Json`), and encodes executable statutory & tax-policy rules (`F6` layer) proved strictly in the **pure Lean 4 kernel** (zero `native_decide`).

## Architecture & Verification Philosophy

Following two independent cross-model adversarial audits (Claude Opus), the repository strictly separates:
1. **Pure-Kernel Lean 4 Proofs (zero `native_decide`):**
   - [DanishLaw/Rules/Inhabilitet.lean](DanishLaw/Rules/Inhabilitet.lean) — *Forvaltningsloven* §§ 2–4 & § 6 (*inhabilitet*, collegial body quorum+urgency rule, elections, regional/municipal remuneration exemption under § 4, stk. 3, 2. pkt., and notification/self-recusal under § 6).
   - [DanishLaw/Rules/Straffeloven.lean](DanishLaw/Rules/Straffeloven.lean) — *Straffeloven* § 15 (*kriminel lavalder*) and §§ 93, 93 a, 93 b (*forældelsesfrister*, including `MaxPenalty.life` for *manddrab* → no limitation, month-precision fixed penalties, stk. 2–4 floors/multi-offence rules, and Kapitel 13 a vs. treaty imprescriptibility).
   - [DanishLaw/Policy/ThesisTester.lean](DanishLaw/Policy/ThesisTester.lean) — Tax Policy Thesis Tester checking *Grundloven* §§ 3, 43, 70, ECHR Art. 14, TFEU Art. 107/108 State Aid, Fundamental Freedoms, EU Pillar Two 15% floor (*Minimumsbeskatningsloven*), VAT Directive, and Energy Tax Directive.
   - [DanishLaw/VerifyProofs.lean](DanishLaw/VerifyProofs.lean) — universal target-existence soundness theorems for the verifier.
2. **Scalable Lean 4 `IO` Corpus Engine (`lake exe danish-law`):**
   - Streams `data/corpus_statutes.jsonl` (1,545 `LOVH` + `LBKH`) and `data/corpus_bekendtgorelser.jsonl` (8,601 `BEKH` + `ANDH`), resolving *hjemmelslov* enabling-statute citations (`lovens § X` in BEKs) and auditing all **10,146 instruments (141,227 `§§`, 336,034 `stk.`, 327,824 citations)** in ~1.7 seconds.
   - See [reports/audit_phase2.md](reports/audit_phase2.md) for the full Phase 1 + Phase 2 report.
3. **Fail-Closed Grounding & Non-Gameable Flywheel (`tools/verify_grounding.py --live`):**
   - Exports `SourceAnchor`s directly from Lean (`lake exe danish-law --dump-anchors`, zero regex over `.lean`).
   - Fetches **live Retsinformation.dk ELI XML** (no silent fallback to stale snapshots), verifying `Status == Valid`, `AccessionNumber`, **raw canonical `<Paragraf>` XML SHA-256** (independent of `lex_dania.py`), `<Meta><Change>` post-LBK amendment count, and per-stykke Danish exception-cue coverage (`medmindre`, `dog ikke`, `gælder ikke`, `uanset`, `i intet tilfælde`).
   - Evaluates `extract_references` Precision/Recall/F1 against `data/gold_citations.json` (`tools/eval_gold.py`) and tracks `totalExtractedRefs`, `unresolvedAliasRefs`, and `anaphoricRefs` explicitly so references can never be silently dropped or hidden as external.

## Roadmap

- [x] **Phase 1 — All 1,545 In-Force Primary Danish Statutes (`LOVH` + `LBKH`) + Hardened Adversarial Verification Flywheel**
- [x] **Phase 2 — All 8,601 In-Force Executive Orders & Royal Decrees (`BEKH` 8,471 + `ANDH` 130) + *Hjemmelslov* Cross-Linking (10,146 total instruments)**
- [x] **Phase 3a — Pre-2007 Full-Text HTML Recovery:** All 2,666 pre-2007 meta-only instruments fetched & parsed (`9,041` structured-body instruments, incl. *Grundloven* 1953 with 11 kap / 89 §§ / 0 missing refs & *Statsskatteloven* 1922; `externalOutOfCorpusRefs` cut by 73.5%)
- [ ] **Phase 3b — Deep `F6` Constitutional/Tax Rules & Lawyer-Audited FOB/UfR Case-Law Oracle**
- [ ] **Phase 4 — EU Law (`celex:` namespace):** EUR-Lex regulations & directives cross-linked from Danish law.

## Usage

```bash
# Build pure-kernel Lean 4 library & IO verifier (~4 seconds)
lake build

# Audit primary statutes (Phase 1) or all 10,146 statutes + BEKs (Phase 1 + 2)
lake exe danish-law --audit data/corpus_statutes.jsonl
lake exe danish-law --audit data/corpus_statutes.jsonl data/corpus_bekendtgorelser.jsonl

# Test a Danish tax policy thesis against Grundloven, EU law & live statutes
python3 tools/test_thesis.py --demo

# Run unit tests, gold-set precision/recall, and fail-closed LIVE grounding checks
python3 -m unittest discover -s tools -p 'test_*.py' -v
python3 tools/verify_grounding.py --live

# Re-harvest LexDania XMLs and rebuild Phase 1 + Phase 2 JSONL corpora
python3 tools/fetch_statutes.py --workers 8 --force
python3 tools/generate.py
python3 tools/generate_phase2.py --workers 8
```
