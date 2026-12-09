# Danish Law — Phase 1 Primary Statute Book Audit (Lean 4 IO Engine)

Generated directly by `lake exe danish-law --audit-json data/corpus_statutes.json`.

## Corpus Totals

| Metric | Count |
| --- | ---: |
| In-force Danish primary statutes (`LOVH` + `LBKH`) | **1,678** |
| Full structured LexDania XML statutes | **1,536** |
| Pre-2007 metadata-only XML statutes *(Phase 3 HTML target)* | **142** |
| Chapters (*Kapitler*) | **9,630** |
| Paragraphs (*§§*) | **58,015** |
| Subsections (*Stk.*) | **192,855** |
| Pending post-LBK amending acts (`<Meta><Change>`) | **1,636** |
| **Total extracted references (tracked against silent drops)** | **165,298** |
| Valid references | **154,336** |
| — of which cross-act references | **20,003** |
| Repealed-target references (`(Ophævet)`) | **675** |
| Missing / dangling references | **7,043** |
| **Unresolved alias references (explicit error bucket)** | **999** |
| **Unresolved anaphoric references (explicit error bucket)** | **32** |
| Explicit external references (EU, `lov nr.`, repealed acts) | **1,779** |
| Out-of-corpus / pre-2007 meta-only target references | **158** |
| Historical / territorial override references (Færøerne/Grønland/prior law) | **276** |
| Ambiguous statute title aliases recorded (`reports/alias_collisions.json`) | **32** |

## Largest Danish Statutes (Top 15 by Paragraphs)

| Statute | DocId | §§ | Stk. | Valid | Cross-Act | Repealed | Missing | Unres. Alias | Post-LBK Amends |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Retsplejeloven | `lta:2025:1298` | 1223 | 3255 | 3262 | 433 | 29 | 67 | 27 | 3 |
| Bekendtgørelse af retsplejelov for Færøerne | `lta:2025:457` | 1110 | 2949 | 2860 | 238 | 1 | 55 | 12 | 0 |
| Retsplejelov for Færøerne | `lta:2020:964` | 1100 | 2894 | 2713 | 200 | 3 | 46 | 15 | 0 |
| Bekendtgørelse af retsplejelov for Grønland | `lta:2025:1007` | 856 | 2052 | 1607 | 154 | 0 | 39 | 12 | 0 |
| Bekendtgørelse af retsplejelov for Grønland | `lta:2023:1186` | 813 | 1891 | 1303 | 78 | 0 | 30 | 11 | 9 |
| Bekendtgørelse af retsplejelov for Grønland | `lta:2016:1581` | 748 | 1717 | 1141 | 60 | 0 | 28 | 10 | 2 |
| Kapitalkravsforordningen (CRR) | `celex:32013R0575` | 682 | 5358 | 2493 | 212 | 0 | 441 | 0 | 0 |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | 593 | 1862 | 2687 | 283 | 83 | 47 | 14 | 5 |
| Søloven | `lta:2025:776` | 451 | 1068 | 790 | 25 | 1 | 4 | 5 | 5 |
| Momsdirektivet (EU VAT Directive) | `celex:32006L0112` | 445 | 1281 | 592 | 15 | 0 | 80 | 0 | 0 |
| Sundhedsloven | `lta:2026:896` | 424 | 1139 | 1131 | 70 | 3 | 4 | 6 | 5 |
| Selskabsloven | `lta:2025:331` | 415 | 1185 | 1688 | 100 | 4 | 38 | 2 | 4 |
| Straffeloven | `lta:2025:1294` | 408 | 823 | 792 | 53 | 2 | 3 | 0 | 4 |
| EUROPA-PARLAMENTETS OG RÅDETS DIREKTIV 2009/138/EF — af | `celex:32009L0138` | 360 | 2107 | 1132 | 41 | 0 | 107 | 0 | 0 |
| Traktaten om Den Europæiske Unions funktionsmåde (TEUF) | `celex:12016E/TXT` | 358 | 1137 | 276 | 38 | 0 | 7 | 0 | 0 |
