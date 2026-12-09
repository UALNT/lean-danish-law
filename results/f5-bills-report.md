# Phase 5 (F5) — Live 2026 Folketinget *Lovforslag* Lint Report

Linted **10 live 2026 Danish Parliamentary bills (*Lovforslag som fremsat*, `dt=400`)** fetched directly from Retsinformation.dk LexDania XML against all **10,279 Danish statutes, BEKs, and consolidated EU instruments**.

## Bill Summary

| Bill | §§ | Valid Refs | Citation Findings | Proposed Repeals | Max Blast Radius |
| --- | ---: | ---: | ---: | ---: | ---: |
| [2026/1 LSF 111](../Bills/2026_1_LSF_111.txt) — Forslag til lov om ændring af straffeloven og lov  | 3 | 1 | 2 | 0 | 0 |
| [2026/1 LSF 110](../Bills/2026_1_LSF_110.txt) — Forslag til Lov om ændring af hjemrejseloven og ud | 4 | 18 | 10 | 0 | 0 |
| [2026/1 LSF 109](../Bills/2026_1_LSF_109.txt) — Forslag til Lov om ændring af militær straffelov o | 3 | 0 | 4 | 0 | 0 |
| [2026/1 LSF 108](../Bills/2026_1_LSF_108.txt) — Forslag til Lov om ændring af lov om planlægning o | 3 | 0 | 0 | 0 | 0 |
| [2026/1 LSF 107](../Bills/2026_1_LSF_107.txt) — Forslag til Lov om ændring af momsloven (Forhøjels | 2 | 2 | 0 | 0 | 0 |
| [2026/1 LSF 106](../Bills/2026_1_LSF_106.txt) — Forslag til Lov om ændring af lov om fondsmæglerse | 12 | 29 | 22 | 2 | 2 |
| [2026/1 LSF 105](../Bills/2026_1_LSF_105.txt) — Forslag til Lov om ændring af lov om energiafgift  | 3 | 4 | 0 | 0 | 0 |
| [2026/1 LSF 104](../Bills/2026_1_LSF_104.txt) — Forslag til Lov om ændring af lov om energiafgift  | 2 | 0 | 0 | 0 | 0 |
| [2026/1 LSF 103](../Bills/2026_1_LSF_103.txt) — Forslag til Lov om ændring af lov om skibes besætn | 7 | 3 | 15 | 0 | 0 |
| [2026/1 LSF 102](../Bills/2026_1_LSF_102.txt) — Forslag til Lov om ændring af retsplejeloven og fo | 8 | 123 | 23 | 1 | 2 |

## Consequential Repeal Blast Radii Found in Live Bills

- **2026/1 LSF 106** repeals `lta:2026:432` (Bekendtgørelse af lov om finansiel virksomhed) `§ 1 stk.7` → affects **2 live citation(s)** across **2 instrument(s)**.
- **2026/1 LSF 102** repeals `lta:2026:118` (Færdselsloven) `§ 119a stk.2` → affects **2 live citation(s)** across **2 instrument(s)**.

## Constitutional & EU Checklists Triggered

- **2026/1 LSF 106:** Grundloven § 43: Imposing/altering/repealing a tax requires direct statute (*ved lov*); Grundloven § 42, stk. 6: tax bills are EXEMPT from 1/3-MP referendum. | TFEU Art. 107–108: Verify EU Commission notification / standstill obligation or GBER/de minimis safe harbor before entry into force.
