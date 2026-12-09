# Phase 5 (F4) — Forensic Fault-to-Amending-Act Trace Report

Traces all **1,198 live repealed-target citations** across Denmark's 10,146 statutes and executive orders back to consolidation timelines, stale BEK/statute lags, and pending `<Meta><Change>` amending acts (analogous to `lean-canadian-law` Unit F4). Full row-by-row table: [f4-traced.csv](f4-traced.csv).

## Attribution Breakdown (1,198 Repealed-Target Citations)

| Forensic Attribution Class | Count | Share |
| --- | ---: | ---: |
| `stale_citing_instrument_after_target_lbk` | **574** | 47.9% |
| `internal_repealed_with_pending_amendments` | **368** | 30.7% |
| `target_has_pending_post_lbk_amendments` | **158** | 13.2% |
| `internal_consolidation_oversight` | **73** | 6.1% |
| `source_has_pending_post_lbk_amendments` | **19** | 1.6% |
| `untraced_cross_act_repealed` | **6** | 0.5% |

## Most Frequently Cited Repealed Provisions Across Denmark (Top 15)

| Target Instrument | DocId | Repealed § | Inbound Live Citations |
| --- | --- | --- | ---: |
| Udlændingeloven | `lta:2026:953` | `§ 43a` | **68** |
| Aktivloven | `lta:2026:793` | `§ 23` | **24** |
| Friplejeboligloven | `lta:2025:1254` | `§ 10` | **24** |
| Aktivloven | `lta:2026:793` | `§ 25` | **21** |
| Bekendtgørelse af lov om kommunal udligning og generell | `lta:2021:63` | `§ 23a` | **20** |
| Aktivloven | `lta:2026:793` | `§ 22` | **19** |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | `§ 11` | **18** |
| Serviceloven | `lta:2026:641` | `§ 192` | **18** |
| Bekendtgørelse af lov om finansiel virksomhed | `lta:2026:432` | `§ 109` | **18** |
| Personskatteloven | `lta:2021:1284` | `§ 6a` | **15** |
| Bekendtgørelse af lov om institutioner for almengymnasi | `lta:2026:366` | `§ 12a` | **15** |
| Bekendtgørelse af kriminallov for Grønland | `lta:2025:1016` | `§ 120` | **14** |
| Vandforsyningsloven | `lta:2024:1149` | `§ 54` | **14** |
| Sundhedsloven | `lta:2026:896` | `§ 157` | **12** |
| Bekendtgørelse af lov om kommunal udligning og generell | `lta:2021:63` | `§ 6` | **12** |

## Repealed-Target Citations by Responsible Ministry (Top 10)

| Ministry (*Ressort*) | Repealed-Target Citations |
| --- | ---: |
| Erhvervsministeriet | 261 |
| Skatte- og Vækstministeriet | 160 |
| Beskæftigelses- og Ligestillingsministeriet | 143 |
| Justitsministeriet | 106 |
| Social- og Boligministeriet | 100 |
| Udlændinge- og Integrationsministeriet | 86 |
| Økonomi- og Indenrigsministeriet | 54 |
| Sundheds- og Kirkeministeriet | 53 |
| Klima-, Energi- og Forsyningsministeriet | 48 |
| Børne- og Undervisningsministeriet | 34 |
