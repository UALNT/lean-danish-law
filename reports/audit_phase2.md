# Danish Law — Phase 1 + Phase 2 Combined Legal Corpus Audit (Lean 4 IO Engine)

Generated directly by `lake exe danish-law --audit-json data/corpus_statutes.jsonl data/corpus_bekendtgorelser.jsonl`.

## Combined Corpus Totals (Primary Statutes `LOVH`/`LBKH` + Executive Orders `BEKH`/`ANDH`)

| Metric | Count |
| --- | ---: |
| Total in-force Danish legal instruments | **10,279** |
| Full structured LexDania XML instruments | **9,166** |
| Pre-2007 metadata-only XML instruments *(Phase 3 HTML target)* | **1,113** |
| Chapters (*Kapitler*) | **38,006** |
| Paragraphs (*§§*) | **162,117** |
| Subsections (*Stk.*) | **430,677** |
| Pending post-LBK/BEK amending acts (`<Meta><Change>`) | **12,559** |
| BEKs/ANDs with resolved enabling statute (*hjemmelslov*) | **5,582 / 8,601** (64.9%) |
| **Total extracted references** | **372,230** |
| **Valid references** | **340,949** |
| — of which cross-instrument citations (incl. BEK → *hjemmelslov*) | **58,712** |
| Repealed-target references (`(Ophævet)`) | **1,198** |
| Missing / dangling references | **17,467** |
| Unresolved alias references (explicit error bucket) | **5,536** |
| Unresolved anaphoric references (explicit error bucket) | **83** |
| Explicit external references (EU, `lov nr.`, repealed acts) | **5,319** |
| Out-of-corpus / pre-2007 meta-only target references | **192** |
| Historical / territorial override references | **1,486** |

## Top 20 Most-Delegated Danish Enabling Statutes (*Hjemmelslove* by BEK Count)

| Enabling Statute (*Hjemmelslov*) | DocId | Executive Orders (*BEK/AND*) |
| --- | --- | ---: |
| Luftfartsloven | `lta:2025:570` | 173 |
| Sundhedsloven | `lta:2026:896` | 142 |
| Færdselsloven | `lta:2026:118` | 139 |
| Erhvervsuddannelsesloven | `lta:2026:381` | 124 |
| Miljøbeskyttelsesloven | `lta:2026:842` | 112 |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | 110 |
| Bekendtgørelse af lov om sikkerhed til søs | `lta:2022:221` | 103 |
| Bekendtgørelse af lov om hold af dyr | `lta:2024:62` | 84 |
| Bekendtgørelse af lov om erhvervsfremme | `lta:2024:230` | 82 |
| Fiskeriloven | `lta:2023:205` | 81 |
| Retsplejeloven | `lta:2025:1298` | 78 |
| Jagt- og vildtforvaltningsloven | `lta:2023:639` | 78 |
| CAP-loven | `lta:2023:407` | 76 |
| Arbejdsmiljøloven | `lta:2026:442` | 72 |
| Fødevareloven | `lta:2025:32` | 71 |
| Elforsyningsloven | `lta:2026:544` | 65 |
| Autorisationsloven | `lta:2024:1008` | 62 |
| Lægemiddelloven | `lta:2023:339` | 60 |
| Ligningsloven | `lta:2025:1500` | 58 |
| Udlændingeloven | `lta:2026:953` | 57 |

## Instruments with Most Repealed-Target Citations (Top 15)

| Instrument | DocId | §§ | Valid | Cross-Act | Repealed Target | Missing | Unres. Alias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | 593 | 2687 | 283 | **83** | 47 | 14 |
| Årsregnskabsloven | `lta:2026:402` | 253 | 1130 | 41 | **31** | 6 | 0 |
| Retsplejeloven | `lta:2025:1298` | 1223 | 3262 | 433 | **29** | 67 | 27 |
| Aktivloven | `lta:2026:793` | 156 | 1079 | 254 | **28** | 65 | 5 |
| Lov om et midlertidigt børnetilskud til visse forsørger | `lta:2019:1550` | 20 | 81 | 61 | **26** | 17 | 0 |
| Friplejeboligloven | `lta:2025:1254` | 119 | 472 | 139 | **26** | 36 | 4 |
| Fusionsskatteloven | `lta:2025:447` | 34 | 252 | 161 | **23** | 11 | 7 |
| Bekendtgørelse om lønpolitik og aflønning i pengeinstit | `lta:2021:1242` | 27 | 84 | 52 | **17** | 39 | 1 |
| Kursgevinstloven | `lta:2025:1176` | 51 | 396 | 102 | **15** | 7 | 2 |
| Ikrafttrædelsesloven | `lta:1986:608` | 19 | 49 | 15 | **14** | 27 | 0 |
| Dødsboskatteloven | `lta:2019:426` | 104 | 1093 | 248 | **14** | 11 | 4 |
| Kildeskatteloven | `lta:2024:460` | 146 | 858 | 262 | **12** | 11 | 5 |
| Ligningsloven | `lta:2025:1500` | 171 | 1029 | 466 | **12** | 54 | 37 |
| Bekendtgørelse for Færøerne om iværksættelse af fængsel | `lta:2024:784` | 29 | 173 | 153 | **12** | 25 | 2 |
| Bekendtgørelse om adgang til og registrering m.v. af læ | `lta:2024:191` | 18 | 47 | 13 | **11** | 2 | 0 |
