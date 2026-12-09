# Danish Law — Phase 1 + Phase 2 Combined Legal Corpus Audit (Lean 4 IO Engine)

Generated directly by `lake exe danish-law --audit-json data/corpus_statutes.jsonl data/corpus_bekendtgorelser.jsonl`.

## Combined Corpus Totals (Primary Statutes `LOVH`/`LBKH` + Executive Orders `BEKH`/`ANDH`)

| Metric | Count |
| --- | ---: |
| Total in-force Danish legal instruments | **10,146** |
| Full structured LexDania XML instruments | **7,480** |
| Pre-2007 metadata-only XML instruments *(Phase 3 HTML target)* | **2,666** |
| Chapters (*Kapitler*) | **33,757** |
| Paragraphs (*§§*) | **141,227** |
| Subsections (*Stk.*) | **336,034** |
| Pending post-LBK/BEK amending acts (`<Meta><Change>`) | **12,559** |
| BEKs/ANDs with resolved enabling statute (*hjemmelslov*) | **4,198 / 8,601** (48.8%) |
| **Total extracted references** | **327,824** |
| **Valid references** | **299,741** |
| — of which cross-instrument citations (incl. BEK → *hjemmelslov*) | **46,219** |
| Repealed-target references (`(Ophævet)`) | **928** |
| Missing / dangling references | **12,401** |
| Unresolved alias references (explicit error bucket) | **10,259** |
| Unresolved anaphoric references (explicit error bucket) | **47** |
| Explicit external references (EU, `lov nr.`, repealed acts) | **2,655** |
| Out-of-corpus / pre-2007 meta-only target references | **313** |
| Historical / territorial override references | **1,480** |

## Top 20 Most-Delegated Danish Enabling Statutes (*Hjemmelslove* by BEK Count)

| Enabling Statute (*Hjemmelslov*) | DocId | Executive Orders (*BEK/AND*) |
| --- | --- | ---: |
| Sundhedsloven | `lta:2026:896` | 134 |
| Erhvervsuddannelsesloven | `lta:2026:381` | 122 |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | 108 |
| Miljøbeskyttelsesloven | `lta:2026:842` | 108 |
| Færdselsloven | `lta:2026:118` | 104 |
| Bekendtgørelse af lov om sikkerhed til søs | `lta:2022:221` | 92 |
| Bekendtgørelse af lov om hold af dyr | `lta:2024:62` | 82 |
| Bekendtgørelse af lov om erhvervsfremme | `lta:2024:230` | 80 |
| Retsplejeloven | `lta:2025:1298` | 79 |
| Luftfartsloven | `lta:2025:570` | 79 |
| Fiskeriloven | `lta:2023:205` | 68 |
| Fødevareloven | `lta:2025:32` | 63 |
| Autorisationsloven | `lta:2024:1008` | 62 |
| Elforsyningsloven | `lta:2026:544` | 57 |
| Jernbaneloven | `lta:2023:1091` | 57 |
| Arbejdsmiljøloven | `lta:2026:442` | 56 |
| Udlodningsloven | `lta:2017:1532` | 56 |
| Bekendtgørelse af lov om regionernes finansiering | `lta:2021:64` | 48 |
| LEP-loven | `lta:2024:396` | 48 |
| Ligningsloven | `lta:2025:1500` | 47 |

## Instruments with Most Repealed-Target Citations (Top 15)

| Instrument | DocId | §§ | Valid | Cross-Act | Repealed Target | Missing | Unres. Alias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | 593 | 2572 | 149 | **83** | 32 | 57 |
| Årsregnskabsloven | `lta:2026:402` | 253 | 1130 | 37 | **31** | 5 | 1 |
| Retsplejeloven | `lta:2025:1298` | 1223 | 3240 | 412 | **29** | 67 | 48 |
| Aktivloven | `lta:2026:793` | 156 | 1046 | 205 | **28** | 62 | 41 |
| Lov om et midlertidigt børnetilskud til visse forsørger | `lta:2019:1550` | 20 | 81 | 61 | **26** | 17 | 0 |
| Friplejeboligloven | `lta:2025:1254` | 119 | 451 | 101 | **26** | 36 | 25 |
| Fusionsskatteloven | `lta:2025:447` | 34 | 250 | 147 | **22** | 10 | 7 |
| Kursgevinstloven | `lta:2025:1176` | 51 | 395 | 100 | **15** | 5 | 2 |
| Dødsboskatteloven | `lta:2019:426` | 104 | 1090 | 236 | **14** | 6 | 11 |
| Kildeskatteloven | `lta:2024:460` | 146 | 853 | 259 | **12** | 10 | 6 |
| Bekendtgørelse for Færøerne om iværksættelse af fængsel | `lta:2024:784` | 29 | 173 | 153 | **12** | 25 | 2 |
| Bekendtgørelse om adgang til og registrering m.v. af læ | `lta:2024:191` | 18 | 47 | 13 | **11** | 2 | 0 |
| Ligningsloven | `lta:2025:1500` | 171 | 1002 | 446 | **10** | 51 | 48 |
| Bekendtgørelse om anmeldelse og godkendelse af almene v | `lta:2024:1537` | 20 | 96 | 44 | **10** | 6 | 0 |
| Bekendtgørelse om delegation af uddannelses- og forskni | `lta:2026:341` | 34 | 186 | 223 | **10** | 82 | 2 |
