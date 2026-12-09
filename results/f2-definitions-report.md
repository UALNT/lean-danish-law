# Phase 5 (F2) — Danish Defined-Term & Act-Family Consistency Report

Executable definition-consistency audit across all post-2007 structured LexDania XML Danish statutes and executive orders (`7,480` XML instruments with `<DokumentIndhold>`; pre-2007 HTML-only instruments are excluded from F2 scanning and stated explicitly here per adversarial audit R3 #23).

## Totals

| Metric | Count |
| --- | ---: |
| Total formal statutory definitions extracted | **10,828** |
| — in primary statutes (`LOVH`/`LBKH`) | **1,732** |
| — in executive orders (`BEKH`/`ANDH`) | **9,096** |
| Unique defined terms | **6,165** |
| Instruments containing formal definitions | **2,014** |
| Same-instrument duplicate definitions | **29** |
| BEK definitions shadowing their enabling *hjemmelslov* | **181** (128 divergent text, 53 verbatim) |

## Most Frequently Redefined Legal Terms Across Primary Statutes (Top 20)

| Term | Distinct Primary Statutes Defining It |
| --- | ---: |
| `forbruger` | 12 |
| `øvrige ledelsesniveauer` | 11 |
| `bestemmende indflydelse` | 7 |
| `distributør` | 7 |
| `importør` | 7 |
| `koncern` | 7 |
| `erhvervsdrivende` | 6 |
| `kompetente myndigheder` | 6 |
| `modervirksomhed` | 6 |
| `variable løndele` | 6 |
| `dattervirksomhed` | 5 |
| `fabrikant` | 5 |
| `finansielle instrumenter` | 5 |
| `kompetent myndighed` | 5 |
| `kreditinstitut` | 5 |
| `kvalificeret andel` | 5 |
| `leverandør` | 5 |
| `lønmodtager` | 5 |
| `multilateral handelsfacilitet (mhf` | 5 |
| `outsourcingvirksomhed` | 5 |

## Sample Divergent BEK-vs-*Hjemmelslov* Definition Shadows (First 15)

| Term | BEK | Enabling *Hjemmelslov* |
| --- | --- | --- |
| `beskyttelsesfiksering` | `lta:2009:960` (§ 21 stk.1) | `lta:2024:1045` Psykiatriloven (§ 18 stk.1) |
| `ved valutatransaktioner` | `lta:2012:258` (§ 2 stk.1) | `lta:2026:432` Bekendtgørelse af lov om finansiel virks (§ 5 stk.1) |
| `passagerskib` | `lta:2014:391` (§ 1 stk.1) | `lta:2025:1001` Skibsbesætningsloven (§ 2 stk.1) |
| `detailinvestor` | `lta:2014:799` (§ 2 stk.1) | `lta:2026:468` Bekendtgørelse af lov om forvaltere af a (§ 3 stk.1) |
| `forvalter af alternativ investeringsfond` | `lta:2014:799` (§ 2 stk.1) | `lta:2026:468` Bekendtgørelse af lov om forvaltere af a (§ 3 stk.1) |
| `professionel investor` | `lta:2014:799` (§ 2 stk.1) | `lta:2026:468` Bekendtgørelse af lov om forvaltere af a (§ 3 stk.1) |
| `tredjeland` | `lta:2014:799` (§ 2 stk.1) | `lta:2026:468` Bekendtgørelse af lov om forvaltere af a (§ 3 stk.1) |
| `jernbanevirksomhed` | `lta:2015:1312` (§ 2 stk.1) | `lta:2023:1091` Jernbaneloven (§ 3 stk.1) |
| `virksomhed` | `lta:2015:822` (§ 3 stk.1) | `lta:2019:24` Bekendtgørelse af lov om restrukturering (§ 2 stk.1) |
| `vævscenter` | `lta:2015:827` (§ 1 stk.1) | `lta:2014:955` Vævsloven (§ 3 stk.1) |
| `udtagningssted` | `lta:2015:827` (§ 1 stk.1) | `lta:2014:955` Vævsloven (§ 3 stk.1) |
| `celler` | `lta:2015:827` (§ 1 stk.1) | `lta:2014:955` Vævsloven (§ 3 stk.1) |
| `væv` | `lta:2015:827` (§ 1 stk.1) | `lta:2014:955` Vævsloven (§ 3 stk.1) |
| `udgrøftning og dræning` | `lta:2016:877` (§ 1 stk.2) | `lta:2015:1581` Okkerloven (§ 2 stk.2) |
| `fondsaktiv` | `lta:2017:1175` (§ 2 stk.1) | `lta:2026:464` Bekendtgørelse af lov om kapitalmarkeder (§ 3 stk.1) |
