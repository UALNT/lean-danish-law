# `lean-danish-law`

A Lean 4 formalization of **Danish legislation**, inspired by [`richardsondx/lean-canadian-law`](https://github.com/richardsondx/lean-canadian-law) and `lexifina/lean-us-law`.

Fetches official **LexDania XML** directly from [Retsinformation.dk](https://www.retsinformation.dk) via European Legislation Identifier (ELI) URIs (open data under *ophavsretslovens § 9*), parses the Danish statutory hierarchy (`Afsnit → Kapitel → § → stk. → nr./litra`), generates balanced Lean 4 modules, verifies internal and cross-act citations via an $O(1)$ `Std.HashMap`-indexed Lean 4 checker, and includes executable statutory rule pilots (`F6`-style) with machine-checked theorems.

## Roadmap

- [x] **Phase 1 — Primary Danish Statutes (`LOVH` + `LBKH`):** All **1,545** in-force primary Acts (*gældende hovedlove & lovbekendtgørelser*) compiled and verified in Lean 4 (`v4.36.0`).
- [ ] **Phase 2 — Executive Orders (`BEKH` + `ANDH`):** ~8,471 in-force *bekendtgørelser* and *anordninger* cross-linked with their enabling primary statutes.
- [ ] **Phase 3 — Pre-2007 Full Text & Deep `F6` Rules:** HTML fallback for the 545 pre-2007 metadata-only statutes (including *Grundloven*) + deeper executable rule layers.
- [ ] **Phase 4 — EU Law:** EUR-Lex / Formex / Akoma Ntoso ingestion for EU regulations & directives (GDPR, etc.) cross-linked from Danish statutes.

## Phase 1 Corpus Summary (Verified in Lean 4)

| Metric | Count |
| --- | ---: |
| In-force Danish primary statutes (`LOVH` + `LBKH`) | **1,545** |
| Full structured LexDania XML statutes | **1,000** |
| Pre-2007 metadata-only XML statutes *(Phase 3 HTML target)* | **545** |
| Chapters (*Kapitler*) | **7,932** |
| Paragraphs (*§§*) | **45,955** |
| Subsections (*Stk.*) | **120,323** |
| Pending post-LBK amending acts (`<Meta><Change>`) | **1,636** |
| **Valid citations verified** | **120,445** |
| — of which cross-act citations across Denmark's statute book | **13,377** |
| External citations (EU, repealed laws, executive orders) | **3,881** |
| Citations targeting repealed provisions (`(Ophævet)`) | **585** |
| Unresolved / missing citations | **3,601** |

See [reports/audit.md](reports/audit.md) for the full breakdown (top statutes, iconic acts spot-check, repealed-target samples, and pending post-LBK amendments).

## Project Structure

```text
lean-danish-law/
├── lean-toolchain                  # leanprover/lean4:v4.36.0 (zero external deps)
├── lakefile.toml                   # Lean library `DanishLaw` + CLI `danish-law`
├── Main.lean                       # Prints full-Denmark verification summary
├── DanishLaw/
│   ├── Model.lean                  # Danish statutory AST (Kapitel, Paragraf, Stk, Reference, AmendmentRef)
│   ├── Verify.lean                 # O(1) Std.HashMap reference resolver & integrity checks
│   ├── Statutes/Batch01..64.lean   # Auto-generated shards covering all 1,545 Danish statutes
│   ├── Acts/*.lean                 # Named re-exports (Forvaltningsloven, Offentlighedsloven, Straffeloven, Databeskyttelsesloven, Grundloven)
│   ├── Corpus.lean                 # Master corpus registry combining all 64 shards
│   ├── Proofs.lean                 # Machine-checked theorems over the full Danish statute book
│   └── Rules/
│       ├── Inhabilitet.lean        # F6 pilot: Forvaltningsloven §§ 3–4 + theorems
│       └── Straffeloven.lean       # F6 pilot: Straffeloven § 15 & §§ 93–93 b + theorems
├── tools/
│   ├── fetch_statutes.py           # Enumerates & downloads all 1,545 LOVH + LBKH LexDania XMLs
│   ├── lex_dania.py                # LexDania 2.1 parser + 2,382-alias Danish citation extractor
│   ├── generate.py                 # Generates 64 balanced Lean 4 shards, Proofs.lean, and reports/
│   └── test_pipeline.py            # Unit & artifact tests
├── data/
│   └── statutes_index.json         # Full catalog of all 1,545 in-force Danish primary statutes
└── reports/
    ├── audit.md                    # Human-readable audit report
    └── audit.json                  # Full machine-readable findings
```

## Usage

### 1. Build & verify all 1,545 Danish statutes in Lean 4
Install Lean 4 via [`elan`](https://github.com/leanprover/elan):
```bash
curl -sSf https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh | sh -s -- -y --default-toolchain none
```
Then compile the entire Danish primary statute book and run the verifier CLI:
```bash
lake build
lake exe danish-law
```

### 2. Re-harvest & regenerate from Retsinformation.dk (Python 3.9+, stdlib only)
```bash
python3 tools/fetch_statutes.py --workers 8
python3 tools/generate.py --batches 64
python3 -m unittest discover -s tools -p 'test_*.py' -v
```
