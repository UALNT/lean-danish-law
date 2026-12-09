# `lean-danish-law`

A starter formalization of **Danish legislation in Lean 4**, inspired by [`richardsondx/lean-canadian-law`](https://github.com/richardsondx/lean-canadian-law) and `lexifina/lean-us-law`.

It fetches official **LexDania XML** directly from [Retsinformation.dk](https://www.retsinformation.dk) via European Legislation Identifier (ELI) URIs (open data under *ophavsretslovens § 9*), parses the Danish statutory hierarchy (`Afsnit → Kapitel → § → stk. → nr./litra`), generates Lean 4 structural modules, verifies internal and cross-act citations in the Lean 4 kernel (`by decide`), and includes executable rule pilots (`F6`-style) with proven legal invariants.

## Starter Corpus

| Act | ELI / Accession | Scope | Notes |
| --- | --- | --- | --- |
| **Forvaltningsloven** | `LBK 433/2014` (`A20140043329`) | 11 chapters, 46 §§, 102 stk. | 2 post-LBK *ændringslove* recorded in `<Meta><Change>` |
| **Offentlighedsloven** | `LBK 145/2020` (`A20200014529`) | 6 chapters, 44 §§, 105 stk. | 1 post-LBK *ændringslov* |
| **Straffeloven** | `LBK 1294/2025` (`A20250129429`) | 30 chapters, 408 §§, 823 stk. | 4 post-LBK *ændringslove*; flags 2 real range refs over repealed `§ 221` |
| **Databeskyttelsesloven** | `LBK 289/2024` (`A20240028929`) | 13 chapters, 48 §§, 139 stk. | 15 cross-act refs to *Offentlighedsloven* |
| **Grundloven** | `Lov 169/1953` (`A19530016930`) | Metadata only | Pre-2007 Retsinformation XML omits `<DokumentIndhold>` |

See [reports/audit.md](reports/audit.md) for the full auto-generated cross-reference and pending-amendment report.

## Key Empirical Findings on Live Danish XML

1. **Zero dangling references** across all **1,092** resolved internal and cross-act citations in the 4 post-2007 acts (including 42 cross-act citations linking *Forvaltningsloven ↔ Straffeloven* and *Databeskyttelsesloven ↔ Offentlighedsloven*).
2. **Two real repealed-target range hits in *Straffeloven* (LBK 1294/2025):**
   - `§ 93 b, stk. 2` (*forældelse* for sexual offences against minors) cites `§§ 216-224`
   - `§ 225, stk. 1` cites `§§ 216-224`
   - Inside that range, **`§ 221` is `(Ophævet)`**.
3. **Danish-specific LexDania nuances handled by the parser:**
   - Excludes trailing `<Ikraft>` commencement blocks (historical amending-act transitional paragraphs) from the main `<Bog>` statutory body.
   - Tracks pending post-LBK *ændringslove* directly from LexDania `<Meta><Change>`.
   - Detects pre-2007 metadata-only XML documents (`hasBody = false`) like *Grundloven* (1953).

## Project Structure

```text
lean-danish-law/
├── lean-toolchain                  # leanprover/lean4:v4.14.0 (zero external deps)
├── lakefile.toml                   # Lean library `DanishLaw` + CLI `danish-law`
├── Main.lean                       # Prints corpus audit from Lean
├── DanishLaw/
│   ├── Model.lean                  # Danish statutory AST (Kapitel, Paragraf, Stk, Reference, AmendmentRef)
│   ├── Verify.lean                 # Decidable reference resolver & integrity checks
│   ├── Acts/*.lean                 # Auto-generated from LexDania XML
│   ├── Corpus.lean                 # Auto-generated master corpus registry
│   ├── Proofs.lean                 # Kernel-checked `by decide` theorems across the corpus
│   └── Rules/
│       ├── Inhabilitet.lean        # F6 pilot: Forvaltningsloven §§ 3–4 + theorems
│       └── Straffeloven.lean       # F6 pilot: Straffeloven § 15 & §§ 93–93 b + theorems
├── tools/
│   ├── fetch.py                    # Fetches official LexDania XML via ELI URLs
│   ├── lex_dania.py                # LexDania 2.1 parser + Danish citation grammar
│   ├── generate.py                 # Generates Lean 4 modules + reports/audit.md
│   └── test_pipeline.py            # Unit & integration tests
└── reports/
    ├── audit.md                    # Human-readable audit report
    └── audit.json                  # Machine-readable audit summary
```

## Usage

### 1. Fetch & regenerate from Retsinformation.dk (Python 3.9+, stdlib only)
```bash
python3 tools/fetch.py
python3 tools/generate.py
python3 -m unittest discover -s tools -p 'test_*.py' -v
```

### 2. Verify all theorems in the Lean 4 kernel
Install Lean 4 via [`elan`](https://github.com/leanprover/elan) if not already installed:
```bash
curl https://elan.lean-lang.org/elan-init.sh -sSf | sh
```
Then build and run the Lean 4 verifier:
```bash
lake build
lake exe danish-law
```
