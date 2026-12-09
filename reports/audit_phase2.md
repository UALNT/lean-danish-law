# Danish Law — Phase 1 + Phase 2 Combined Legal Corpus Audit (Lean 4 IO Engine)

Generated directly by `lake exe danish-law --audit-json data/corpus_statutes.jsonl data/corpus_bekendtgorelser.jsonl`.

## Combined Corpus Totals (Primary Statutes `LOVH`/`LBKH` + Executive Orders `BEKH`/`ANDH`)

| Metric | Count |
| --- | ---: |
| Total in-force Danish legal instruments | **10,146** |
| Full structured LexDania XML instruments | **9,041** |
| Pre-2007 metadata-only XML instruments *(Phase 3 HTML target)* | **1,105** |
| Chapters (*Kapitler*) | **37,163** |
| Paragraphs (*§§*) | **153,630** |
| Subsections (*Stk.*) | **381,160** |
| Pending post-LBK/BEK amending acts (`<Meta><Change>`) | **12,559** |
| BEKs/ANDs with resolved enabling statute (*hjemmelslov*) | **4,974 / 8,601** (57.8%) |
| **Total extracted references** | **344,528** |
| **Valid references** | **313,600** |
| — of which cross-instrument citations (incl. BEK → *hjemmelslov*) | **48,855** |
| Repealed-target references (`(Ophævet)`) | **1,057** |
| Missing / dangling references | **14,123** |
| Unresolved alias references (explicit error bucket) | **10,997** |
| Unresolved anaphoric references (explicit error bucket) | **83** |
| Explicit external references (EU, `lov nr.`, repealed acts) | **3,102** |
| Out-of-corpus / pre-2007 meta-only target references | **83** |
| Historical / territorial override references | **1,483** |

## Top 20 Most-Delegated Danish Enabling Statutes (*Hjemmelslove* by BEK Count)

| Enabling Statute (*Hjemmelslov*) | DocId | Executive Orders (*BEK/AND*) |
| --- | --- | ---: |
| Luftfartsloven | `lta:2025:570` | 173 |
| Sundhedsloven | `lta:2026:896` | 142 |
| Færdselsloven | `lta:2026:118` | 140 |
| Erhvervsuddannelsesloven | `lta:2026:381` | 125 |
| Miljøbeskyttelsesloven | `lta:2026:842` | 116 |
| Bekendtgørelse af lov om sikkerhed til søs | `lta:2022:221` | 116 |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | 113 |
| Retsplejeloven | `lta:2025:1298` | 101 |
| Bekendtgørelse af lov om hold af dyr | `lta:2024:62` | 84 |
| Bekendtgørelse af lov om erhvervsfremme | `lta:2024:230` | 82 |
| Fiskeriloven | `lta:2023:205` | 81 |
| Jagt- og vildtforvaltningsloven | `lta:2023:639` | 79 |
| Arbejdsmiljøloven | `lta:2026:442` | 75 |
| Fødevareloven | `lta:2025:32` | 71 |
| Elforsyningsloven | `lta:2026:544` | 65 |
| Autorisationsloven | `lta:2024:1008` | 62 |
| Lægemiddelloven | `lta:2023:339` | 60 |
| Ligningsloven | `lta:2025:1500` | 58 |
| Udlændingeloven | `lta:2026:953` | 57 |
| Jernbaneloven | `lta:2023:1091` | 57 |

## Instruments with Most Repealed-Target Citations (Top 15)

| Instrument | DocId | §§ | Valid | Cross-Act | Repealed Target | Missing | Unres. Alias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | 593 | 2572 | 149 | **83** | 33 | 57 |
| Årsregnskabsloven | `lta:2026:402` | 253 | 1130 | 37 | **31** | 5 | 1 |
| Retsplejeloven | `lta:2025:1298` | 1223 | 3241 | 412 | **29** | 67 | 48 |
| Aktivloven | `lta:2026:793` | 156 | 1046 | 205 | **28** | 62 | 41 |
| Lov om et midlertidigt børnetilskud til visse forsørger | `lta:2019:1550` | 20 | 81 | 61 | **26** | 17 | 0 |
| Friplejeboligloven | `lta:2025:1254` | 119 | 451 | 101 | **26** | 36 | 25 |
| Fusionsskatteloven | `lta:2025:447` | 34 | 250 | 147 | **22** | 10 | 7 |
| Kursgevinstloven | `lta:2025:1176` | 51 | 396 | 100 | **15** | 6 | 2 |
| Dødsboskatteloven | `lta:2019:426` | 104 | 1091 | 236 | **14** | 6 | 11 |
| Ikrafttrædelsesloven | `lta:1986:608` | 19 | 49 | 15 | **13** | 27 | 1 |
| Kildeskatteloven | `lta:2024:460` | 146 | 857 | 259 | **12** | 10 | 6 |
| Bekendtgørelse for Færøerne om iværksættelse af fængsel | `lta:2024:784` | 29 | 173 | 153 | **12** | 25 | 2 |
| Bekendtgørelse om adgang til og registrering m.v. af læ | `lta:2024:191` | 18 | 47 | 13 | **11** | 2 | 0 |
| Ligningsloven | `lta:2025:1500` | 171 | 1017 | 446 | **10** | 53 | 48 |
| Bekendtgørelse om anmeldelse og godkendelse af almene v | `lta:2024:1537` | 20 | 96 | 44 | **10** | 6 | 0 |
