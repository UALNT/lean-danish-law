# `lean-danish-law`

A Lean 4 formalization and verification engine for **Danish legislation**, inspired by [`richardsondx/lean-canadian-law`](https://github.com/richardsondx/lean-canadian-law) and `lexifina/lean-us-law`.

Fetches official **LexDania XML** directly from [Retsinformation.dk](https://www.retsinformation.dk) via European Legislation Identifier (ELI) URIs (open data under *ophavsretslovens § 9*), builds a source-namespaced corpus (`lta:YYYY:NNN`, ready for `bek:` and `celex:`), verifies citations across all **1,545 in-force Danish primary statutes** via a compiled **Lean 4 `IO` engine** (`Std.HashMap` + `Lean.Data.Json`), and encodes executable statutory rules (`F6` layer) proved strictly in the **pure Lean 4 kernel** (zero `native_decide`).

## Architecture & Verification Philosophy

Following an independent cross-model adversarial audit (Claude Opus), the repository strictly separates:
1. **Pure-Kernel Lean 4 Proofs (zero `native_decide`):**
   - [DanishLaw/Rules/Inhabilitet.lean](DanishLaw/Rules/Inhabilitet.lean) — *Forvaltningsloven* §§ 2–4 & § 6 (*inhabilitet*, collegial body quorum+urgency rule, elections, regional/municipal remuneration exemption under § 4, stk. 3, 2. pkt., and notification/self-recusal under § 6).
   - [DanishLaw/Rules/Straffeloven.lean](DanishLaw/Rules/Straffeloven.lean) — *Straffeloven* § 15 (*kriminel lavalder*) and §§ 93, 93 a, 93 b (*forældelsesfrister*, including `MaxPenalty.life` for *manddrab* → no limitation, month-precision fixed penalties, stk. 2–4 floors/multi-offence rules, and Kapitel 13 a vs. treaty imprescriptibility).
   - [DanishLaw/VerifyProofs.lean](DanishLaw/VerifyProofs.lean) — universal algebraic soundness properties of the verifier.
2. **Scalable Lean 4 `IO` Corpus Engine (`lake exe danish-law`):**
   - Loads `data/corpus_statutes.json` (all 1,545 in-force `LOVH` + `LBKH` statutes, 37 MB JSON) in ~2 seconds instead of compiling hundreds of megabytes of Lean source literals — ready to scale cleanly to Phase 2 (~8,471 *bekendtgørelser*) and Phase 4 (EU CELEX law).
3. **Fail-Closed Grounding & Non-Gameable Flywheel (`tools/verify_grounding.py --live`):**
   - Exports `SourceAnchor`s directly from Lean (`lake exe danish-law --dump-anchors`, zero regex over `.lean`).
   - Fetches **live Retsinformation.dk ELI XML** (no silent fallback to stale snapshots), verifying `Status == Valid`, `AccessionNumber`, **raw canonical `<Paragraf>` XML SHA-256** (independent of `lex_dania.py`), `<Meta><Change>` post-LBK amendment count, and per-stykke Danish exception-cue coverage (`medmindre`, `dog ikke`, `gælder ikke`, `uanset`).
   - Evaluates `extract_references` Precision/Recall/F1 against `data/gold_citations.json` (`tools/eval_gold.py`) and tracks `totalExtractedRefs`, `unresolvedAliasRefs`, and `anaphoricRefs` explicitly so references can never be silently dropped or hidden as external.

## Roadmap

- [x] **Phase 1 — All 1,545 In-Force Primary Danish Statutes (`LOVH` + `LBKH`) + Hardened Adversarial Verification Flywheel**
- [ ] **Phase 2 — Executive Orders (`BEKH` + `ANDH`):** ~8,471 in-force *bekendtgørelser* and *anordninger* (`bek:` namespace).
- [ ] **Phase 3 — Pre-2007 HTML Fallback (incl. *Grundloven*) + Lawyer-Audited FOB/UfR Case-Law Oracle & Deep `F6` Rules**
- [ ] **Phase 4 — EU Law (`celex:` namespace):** EUR-Lex regulations & directives cross-linked from Danish law.

## Usage

```bash
# Build pure-kernel Lean 4 library & IO verifier (~5 seconds)
lake build

# Run full-Denmark statutory verification via Lean 4 IO engine
lake exe danish-law --audit data/corpus_statutes.json

# Run unit tests, gold-set precision/recall, and fail-closed LIVE grounding checks
python3 -m unittest discover -s tools -p 'test_*.py' -v
python3 tools/verify_grounding.py --live

# Re-harvest fresh LexDania XML from Retsinformation.dk and regenerate JSON + reports
python3 tools/fetch_statutes.py --workers 8 --force
python3 tools/generate.py
```
