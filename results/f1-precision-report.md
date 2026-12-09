# Phase 5 (F1) — Stratified 200-Row Random Precision Audit (Post-Opus R3 Hardening)

Seeded stratified random sample (`seed=20261209`, 50 rows/stratum across all 10,279 Danish + EU instruments) exported in [f1-precision-sample.csv](f1-precision-sample.csv) with `row_fingerprint`-bound verdicts in [f1-precision-verdicts.json](f1-precision-verdicts.json).

## Headline Metrics (Honest Unweighted + Pool-Weighted + 95% Wilson CI)

- **Unweighted precision (200 rows):** **99.0%** (198/200, 95% CI: 96.4%–99.7%)
- **Pool-size-weighted precision (weighted across 335,325 citations):** **99.9%**
- **Scope note:** This sample measures extraction precision over `internal` and `crossAct` citations (it does NOT measure recall or `externalExplicit`/`unresolvedAlias` strata; recall is evaluated separately on the 40-case benchmark `data/gold_citations.json`).

## Per-Stratum Breakdown

| Stratum | Pool Size | Sampled | TP | FP | Precision | 95% Wilson CI |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `statute_internal` | 119,798 | 50 | 50 | 0 | **100.0%** | 92.9%–100.0% |
| `statute_cross_act` | 17,513 | 50 | 49 | 1 | **98.0%** | 89.5%–99.7% |
| `bek_all` | 196,847 | 50 | 50 | 0 | **100.0%** | 92.9%–100.0% |
| `danish_to_eu` | 1,167 | 50 | 49 | 1 | **98.0%** | 89.5%–99.7% |

## Honest Fault-List Triage (Why `missing-refs.csv` ≠ Confirmed Legislative Errors)

Of the **7** non-valid (`missing`) rows in the 200-row sample:
- **4** are genuine candidate drafting gaps / range gaps in Danish law.
- **3** are **EU OJ consolidation lag** (valid extraction, but EU Cellar serves original enacted OJ text rather than later amended articles like CRR II `Art. 72b` or Sanctions `Art. 3k`).
- **0** are **extraction false positives** (long >120-char comma lists, foreign `Abs.` law, or historical/repeal clauses).

**Takeaway:** Only a minority of `missing-refs.csv` rows are confirmed drafting errors in enacted law; `missing-refs.csv` is an unfiltered diagnostic pool, whereas `repealed-target-refs.csv` (1,198 rows pointing to explicit `(Ophævet)` targets) carries much higher signal.
