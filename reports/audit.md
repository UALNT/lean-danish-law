# Danish Law — Phase 1 Primary Statute Book Audit (Lean 4 IO Engine)

Generated directly by `lake exe danish-law --audit-json data/corpus_statutes.json`.

## Corpus Totals

| Metric | Count |
| --- | ---: |
| In-force Danish primary statutes (`LOVH` + `LBKH`) | **1,545** |
| Full structured LexDania XML statutes | **1,411** |
| Pre-2007 metadata-only XML statutes *(Phase 3 HTML target)* | **134** |
| Chapters (*Kapitler*) | **8,787** |
| Paragraphs (*§§*) | **49,528** |
| Subsections (*Stk.*) | **143,338** |
| Pending post-LBK amending acts (`<Meta><Change>`) | **1,636** |
| **Total extracted references (tracked against silent drops)** | **139,281** |
| Valid references | **130,767** |
| — of which cross-act references | **15,118** |
| Repealed-target references (`(Ophævet)`) | **644** |
| Missing / dangling references | **3,874** |
| **Unresolved alias references (explicit error bucket)** | **3,013** |
| **Unresolved anaphoric references (explicit error bucket)** | **32** |
| Explicit external references (EU, `lov nr.`, repealed acts) | **623** |
| Out-of-corpus / pre-2007 meta-only target references | **54** |
| Historical / territorial override references (Færøerne/Grønland/prior law) | **274** |
| Ambiguous statute title aliases recorded (`reports/alias_collisions.json`) | **28** |

## Largest Danish Statutes (Top 15 by Paragraphs)

| Statute | DocId | §§ | Stk. | Valid | Cross-Act | Repealed | Missing | Unres. Alias | Post-LBK Amends |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Retsplejeloven | `lta:2025:1298` | 1223 | 3255 | 3241 | 412 | 29 | 67 | 48 | 3 |
| Bekendtgørelse af retsplejelov for Færøerne | `lta:2025:457` | 1110 | 2949 | 2847 | 211 | 1 | 57 | 27 | 0 |
| Retsplejelov for Færøerne | `lta:2020:964` | 1100 | 2894 | 2713 | 200 | 3 | 46 | 16 | 0 |
| Bekendtgørelse af retsplejelov for Grønland | `lta:2025:1007` | 856 | 2052 | 1492 | 33 | 0 | 38 | 132 | 0 |
| Bekendtgørelse af retsplejelov for Grønland | `lta:2023:1186` | 813 | 1891 | 1254 | 27 | 0 | 29 | 61 | 9 |
| Bekendtgørelse af retsplejelov for Grønland | `lta:2016:1581` | 748 | 1717 | 1098 | 15 | 0 | 27 | 54 | 2 |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | 593 | 1862 | 2572 | 149 | 83 | 33 | 57 | 5 |
| Søloven | `lta:2025:776` | 451 | 1068 | 793 | 25 | 1 | 4 | 2 | 5 |
| Sundhedsloven | `lta:2026:896` | 424 | 1139 | 1125 | 63 | 3 | 4 | 10 | 5 |
| Selskabsloven | `lta:2025:331` | 415 | 1185 | 1690 | 90 | 4 | 34 | 2 | 4 |
| Straffeloven | `lta:2025:1294` | 408 | 823 | 788 | 49 | 2 | 3 | 2 | 4 |
| Almenboligloven | `lta:2026:207` | 346 | 963 | 1455 | 112 | 9 | 40 | 17 | 1 |
| Bekendtgørelse af lov om forsikringsvirksomhed i tværgå | `lta:2026:461` | 343 | 934 | 1415 | 102 | 3 | 49 | 6 | 4 |
| Bekendtgørelse af lov om fondsmæglerselskaber og invest | `lta:2026:467` | 313 | 885 | 1217 | 95 | 4 | 40 | 11 | 4 |
| Konkursloven | `lta:2024:1162` | 302 | 731 | 686 | 51 | 0 | 3 | 0 | 2 |
