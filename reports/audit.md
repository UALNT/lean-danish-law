# Danish Law — Phase 1 Full Primary Statute Book Audit

Auto-generated from official Retsinformation.dk LexDania XML for **all in-force Danish primary statutes** (*gældende hovedlove* `LOVH` + *lovbekendtgørelser* `LBKH`) via `tools/generate.py`.

## Corpus Totals (Verified in Lean 4)

| Metric | Count |
| --- | ---: |
| In-force Danish primary statutes (`LOVH` + `LBKH`) | **1,545** |
| Full structured LexDania XML statutes | **999** |
| Pre-2007 metadata-only XML statutes (Phase 3 HTML target) | **546** |
| Chapters (*Kapitler*) | **7,932** |
| Paragraphs (*§§*) | **45,949** |
| Subsections (*Stk.*) | **120,394** |
| Pending post-LBK amending acts (`<Meta><Change>`) | **1,636** |
| **Valid references** | **120,421** |
| — of which cross-act citations resolved across Denmark's statute book | **13,930** |
| External references (EU, repealed laws, executive orders) | **3,846** |
| References targeting repealed provisions (`(Ophævet)`) | **594** |
| Missing / unresolved references | **2,941** |

## Largest Danish Statutes in Lean 4 (Top 15 by Paragraphs)

| Statute | ELI Slug | Year | Chapters | §§ | Stk. | Valid Refs | Cross-Act | Repealed Target | Missing | Post-LBK Amends |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Retsplejeloven](https://www.retsinformation.dk/eli/lta/2025/1298) | `lta_2025_1298` | 2025 | 118 | 1223 | 3255 | 3130 | 382 | 29 | 67 | 3 |
| [Bekendtgørelse af retsplejelov for Færøerne](https://www.retsinformation.dk/eli/lta/2025/457) | `lta_2025_457` | 2025 | 113 | 1110 | 2949 | 2730 | 209 | 1 | 50 | 0 |
| [Retsplejelov for Færøerne](https://www.retsinformation.dk/eli/lta/2020/964) | `lta_2020_964` | 2020 | 113 | 1100 | 2894 | 2609 | 198 | 3 | 43 | 0 |
| [Bekendtgørelse af retsplejelov for Grønland](https://www.retsinformation.dk/eli/lta/2025/1007) | `lta_2025_1007` | 2025 | 70 | 856 | 2052 | 1465 | 33 | 0 | 35 | 0 |
| [Bekendtgørelse af retsplejelov for Grønland](https://www.retsinformation.dk/eli/lta/2023/1186) | `lta_2023_1186` | 2023 | 68 | 813 | 1891 | 1234 | 27 | 0 | 28 | 9 |
| [Bekendtgørelse af retsplejelov for Grønland](https://www.retsinformation.dk/eli/lta/2016/1581) | `lta_2016_1581` | 2016 | 63 | 748 | 1717 | 1083 | 15 | 0 | 26 | 2 |
| [Bekendtgørelse af lov om finansiel virksomhed](https://www.retsinformation.dk/eli/lta/2026/432) | `lta_2026_432` | 2026 | 38 | 593 | 1862 | 2425 | 150 | 83 | 25 | 5 |
| [Søloven](https://www.retsinformation.dk/eli/lta/2025/776) | `lta_2025_776` | 2025 | 33 | 451 | 1068 | 768 | 25 | 1 | 4 | 5 |
| [Sundhedsloven](https://www.retsinformation.dk/eli/lta/2026/896) | `lta_2026_896` | 2026 | 103 | 424 | 1139 | 1101 | 63 | 3 | 4 | 5 |
| [Selskabsloven](https://www.retsinformation.dk/eli/lta/2025/331) | `lta_2025_331` | 2025 | 28 | 415 | 1185 | 1597 | 91 | 4 | 23 | 4 |
| [Straffeloven](https://www.retsinformation.dk/eli/lta/2025/1294) | `lta_2025_1294` | 2025 | 30 | 408 | 823 | 774 | 43 | 2 | 3 | 4 |
| [Almenboligloven](https://www.retsinformation.dk/eli/lta/2026/207) | `lta_2026_207` | 2026 | 24 | 346 | 963 | 1393 | 107 | 9 | 37 | 1 |
| [Bekendtgørelse af lov om forsikringsvirksomhed i tværgå](https://www.retsinformation.dk/eli/lta/2026/461) | `lta_2026_461` | 2026 | 32 | 343 | 934 | 1334 | 100 | 3 | 47 | 4 |
| [Bekendtgørelse af lov om fondsmæglerselskaber og invest](https://www.retsinformation.dk/eli/lta/2026/467) | `lta_2026_467` | 2026 | 31 | 313 | 885 | 1156 | 95 | 4 | 39 | 4 |
| [Konkursloven](https://www.retsinformation.dk/eli/lta/2024/1162) | `lta_2024_1162` | 2024 | 43 | 302 | 731 | 677 | 51 | 0 | 3 | 2 |

## Iconic Core Acts Spot-Check

| Statute | ELI Slug | §§ | Stk. | Valid Refs | Cross-Act | Repealed Target | Missing | Post-LBK Amends |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Grundloven](https://www.retsinformation.dk/eli/lta/1953/169) *(pre-2007 meta-only)* | `lta_1953_169` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| [Forvaltningsloven](https://www.retsinformation.dk/eli/lta/2014/433) | `lta_2014_433` | 46 | 102 | 100 | 25 | 0 | 0 | 2 |
| [Offentlighedsloven](https://www.retsinformation.dk/eli/lta/2020/145) | `lta_2020_145` | 44 | 105 | 174 | 1 | 0 | 0 | 1 |
| [Straffeloven](https://www.retsinformation.dk/eli/lta/2025/1294) | `lta_2025_1294` | 408 | 823 | 774 | 43 | 2 | 3 | 4 |
| [Databeskyttelsesloven](https://www.retsinformation.dk/eli/lta/2024/289) | `lta_2024_289` | 48 | 139 | 85 | 18 | 0 | 0 | 0 |

## Sample Repealed-Target Citations (`(Ophævet)` — Top 25 of 594)

| Source Statute | Provision | Target Statute | Target § | Raw Citation |
| --- | --- | --- | --- | --- |
| `lta_2007_1240` (Studielånsloven) | `§ 8a, stk. 1` | `lta_2025_1228` | `§ 41` | `§§ 40-46` |
| `lta_2007_1240` (Studielånsloven) | `§ 8a, stk. 1` | `lta_2025_1228` | `§ 42` | `§§ 40-46` |
| `lta_2007_1240` (Studielånsloven) | `§ 8a, stk. 1` | `lta_2025_1228` | `§ 43` | `§§ 40-46` |
| `lta_2007_1240` (Studielånsloven) | `§ 8a, stk. 1` | `lta_2025_1228` | `§ 46` | `§§ 40-46` |
| `lta_2009_995` (Bekendtgørelse af færdselslov for G) | `§ 33, stk. 2` | `lta_2025_1298` | `§ 21` | `§§ 19-23` |
| `lta_2009_995` (Bekendtgørelse af færdselslov for G) | `§ 51, stk. 2` | `lta_2025_1298` | `§ 21` | `§§ 19-23` |
| `lta_2009_995` (Bekendtgørelse af færdselslov for G) | `§ 57, stk. 2` | `lta_2025_1298` | `§ 21` | `§ 21, stk. 2` |
| `lta_2010_666` (Ældreboligloven) | `§ 11a, stk. 1` | `lta_2010_666` | `§ 5` | `§ 5` |
| `lta_2010_666` (Ældreboligloven) | `§ 18, stk. 1` | `lta_2010_666` | `§ 7` | `§§ 7` |
| `lta_2010_666` (Ældreboligloven) | `§ 18, stk. 1` | `lta_2010_666` | `§ 6` | `§ 6` |
| `lta_2010_666` (Ældreboligloven) | `§ 18, stk. 1` | `lta_2010_666` | `§ 7` | `§ 7, stk. 1` |
| `lta_2010_666` (Ældreboligloven) | `§ 18, stk. 1` | `lta_2010_666` | `§ 7` | `§ 7, stk. 3` |
| `lta_2010_666` (Ældreboligloven) | `§ 18, stk. 1` | `lta_2010_666` | `§ 6` | `stk. 1` |
| `lta_2010_666` (Ældreboligloven) | `§ 25, stk. 1` | `lta_2010_666` | `§ 5` | `§ 5` |
| `lta_2010_666` (Ældreboligloven) | `§ 27, stk. 1` | `lta_2010_666` | `§ 7` | `§§ 7` |
| `lta_2010_666` (Ældreboligloven) | `§ 28, stk. 4` | `lta_2010_666` | `§ 12` | `§ 12` |
| `lta_2011_456` (Lov om investeringsforeninger m.v.) | `§ 205, stk. 1` | `lta_2024_1420` | `§ 23` | `§ 23, stk. 1` |
| `lta_2011_903` (Boligbyggeriloven) | `§ 67, stk. 7` | `lta_2011_903` | `§ 67` | `stk. 6` |
| `lta_2011_903` (Boligbyggeriloven) | `§ 73, stk. 1` | `lta_2011_903` | `§ 13` | `§ 13, stk. 2` |
| `lta_2011_903` (Boligbyggeriloven) | `§ 75, stk. 3` | `lta_2011_903` | `§ 17` | `§ 17` |
| `lta_2011_903` (Boligbyggeriloven) | `§ 76, stk. 1` | `lta_2011_903` | `§ 18` | `§ 18, stk. 2` |
| `lta_2011_903` (Boligbyggeriloven) | `§ 77, stk. 1` | `lta_2011_903` | `§ 73a` | `§§ 73 a` |
| `lta_2011_903` (Boligbyggeriloven) | `§ 77, stk. 2` | `lta_2011_903` | `§ 2` | `§ 2` |
| `lta_2011_903` (Boligbyggeriloven) | `§ 93, stk. 1` | `lta_2011_903` | `§ 12` | `§ 12, stk. 4` |
| `lta_2011_903` (Boligbyggeriloven) | `§ 93, stk. 1` | `lta_2011_903` | `§ 12` | `stk. 3` |

## Most-Cited Statutes with Pending Post-LBK Amendments (Top 10)

| Statute | ELI Slug | Year | Pending `<Change>` Amendments |
| --- | --- | ---: | ---: |
| [Statsskatteloven](https://www.retsinformation.dk/eli/lta/1922/149) | `lta_1922_149` | 1922 | 32 |
| [Almenlejeloven](https://www.retsinformation.dk/eli/lta/2019/928) | `lta_2019_928` | 2019 | 18 |
| [Dødsboskatteloven](https://www.retsinformation.dk/eli/lta/2019/426) | `lta_2019_426` | 2019 | 16 |
| [Ligningsloven](https://www.retsinformation.dk/eli/lta/2025/1500) | `lta_2025_1500` | 2025 | 13 |
| [Lov om Miljø- og Fødevareklagenævnet](https://www.retsinformation.dk/eli/lta/2016/1715) | `lta_2016_1715` | 2016 | 12 |
| [Forbrugsafgiftsloven](https://www.retsinformation.dk/eli/lta/2021/1445) | `lta_2021_1445` | 2021 | 12 |
| [Sygedagpengeloven](https://www.retsinformation.dk/eli/lta/2004/1047) | `lta_2004_1047` | 2004 | 11 |
| [CO2-afgiftsloven](https://www.retsinformation.dk/eli/lta/2020/1353) | `lta_2020_1353` | 2020 | 11 |
| [Momsloven](https://www.retsinformation.dk/eli/lta/2024/209) | `lta_2024_209` | 2024 | 11 |
| [Kildeskatteloven](https://www.retsinformation.dk/eli/lta/2024/460) | `lta_2024_460` | 2024 | 11 |

_Full machine-readable findings (`594` repealed-target, `2941` missing) are saved in `reports/audit.json`._
