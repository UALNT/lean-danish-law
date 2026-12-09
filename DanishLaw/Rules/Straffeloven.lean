/- F6-style executable rule formalization:
   Straffeloven (LBK nr. 1294 af 07/11/2025):
   - § 15: Minimum age of criminal responsibility (*kriminel lavalder* = 15 years)
   - §§ 93, 93 a, 93 b: Statutory limitation periods (*forældelsesfrister*)

   Pinned via `SourceAnchor` SHA-256 hashes to official Retsinformation.dk LexDania XML.
-/
import DanishLaw.Model

namespace DanishLaw.Rules.Straffeloven

open DanishLaw

/-- Cryptographic provenance anchors verified against official LexDania XML by `tools/verify_grounding.py`. -/
def sourceAnchors : List SourceAnchor := [
  { actSlug := "lta_2025_1294"
    accessionNumber := "A20250129429"
    paragraf := "15"
    xmlSha256 := "bf97bcbd05e0ded34a8244075061391bf7424a8f5d6953de3d340b1f4ff690a4" },
  { actSlug := "lta_2025_1294"
    accessionNumber := "A20250129429"
    paragraf := "93"
    xmlSha256 := "c880a90d9517545bc3f033870370ac05010875c799c486f9caa8451df9675c5b" },
  { actSlug := "lta_2025_1294"
    accessionNumber := "A20250129429"
    paragraf := "93a"
    xmlSha256 := "765e2e815ae985be457bd4f8ea9093c0b7e6bbee61737a8c21f11777cf09ca3b" },
  { actSlug := "lta_2025_1294"
    accessionNumber := "A20250129429"
    paragraf := "93b"
    xmlSha256 := "e766222153c371fdc7348d3911c4b26848868a97de655aa87c311ddad4739901" }
]

/-- Straffeloven § 15: Acts committed by children under 15 are not punishable. -/
def criminalLiabilityAge : Nat := 15

def isCriminallyLiable (ageAtOffence : Nat) : Bool :=
  decide (ageAtOffence ≥ criminalLiabilityAge)

theorem age_14_not_liable : isCriminallyLiable 14 = false := by decide

theorem age_15_liable : isCriminallyLiable 15 = true := by decide

theorem under_15_never_liable (age : Nat) (h : age < 15) :
    isCriminallyLiable age = false := by
  simp [isCriminallyLiable, criminalLiabilityAge]
  omega

/-- Result of calculating a statutory limitation period under Straffeloven §§ 93–93 b. -/
inductive LimitationPeriod where
  | years (n : Nat)
  | noLimitation
  deriving Repr, DecidableEq, BEq

/-- Straffeloven § 93, stk. 1, nr. 1–4:
    Base limitation period in years as a function of the maximum statutory
    imprisonment penalty (`maxPenaltyYears`). -/
def baseLimitationYears (maxPenaltyYears : Nat) : Nat :=
  if maxPenaltyYears ≤ 1 then 2
  else if maxPenaltyYears ≤ 4 then 5
  else if maxPenaltyYears ≤ 10 then 10
  else 15

/-- Combined limitation rule incorporating:
    - § 93, stk. 1 (general penalty-tier schedule)
    - § 93 a (no limitation for certain international / treaty crimes)
    - § 93 b, stk. 2 (no limitation for listed sexual offences against minors under 18) -/
def limitationPeriod
    (maxPenaltyYears : Nat)
    (coveredBy93a : Bool := false)
    (coveredBy93bMinor : Bool := false) : LimitationPeriod :=
  if coveredBy93a || coveredBy93bMinor then
    .noLimitation
  else
    .years (baseLimitationYears maxPenaltyYears)

/-! ### Statutory Theorems -/

/-- Straffeloven § 93, stk. 1 is monotone: a higher statutory maximum penalty
    never produces a shorter base limitation period. -/
theorem baseLimitation_monotone (a b : Nat) (h : a ≤ b) :
    baseLimitationYears a ≤ baseLimitationYears b := by
  unfold baseLimitationYears
  by_cases ha1 : a ≤ 1 <;> by_cases ha4 : a ≤ 4 <;> by_cases ha10 : a ≤ 10 <;>
  by_cases hb1 : b ≤ 1 <;> by_cases hb4 : b ≤ 4 <;> by_cases hb10 : b ≤ 10 <;>
  simp [ha1, ha4, ha10, hb1, hb4, hb10] <;> omega

/-- Every offence has a base limitation period of at least 2 years (§ 93, stk. 1, nr. 1). -/
theorem baseLimitation_at_least_two (maxPenaltyYears : Nat) :
    2 ≤ baseLimitationYears maxPenaltyYears := by
  unfold baseLimitationYears
  by_cases h1 : maxPenaltyYears ≤ 1 <;>
  by_cases h4 : maxPenaltyYears ≤ 4 <;>
  by_cases h10 : maxPenaltyYears ≤ 10 <;>
  simp [h1, h4, h10]

/-- Offences covered by § 93 b, stk. 2 (against a person under 18) never expire. -/
theorem minor_sexual_offence_no_limitation (maxPenaltyYears : Nat) (c93a : Bool) :
    limitationPeriod maxPenaltyYears c93a true = .noLimitation := by
  simp [limitationPeriod]

/-- Boundary check: a 4-year maximum penalty yields a 5-year limitation (§ 93, stk. 1, nr. 2),
    whereas a 5-year maximum penalty jumps to a 10-year limitation (§ 93, stk. 1, nr. 3). -/
theorem tier_boundary_4_vs_5 :
    baseLimitationYears 4 = 5 ∧ baseLimitationYears 5 = 10 := by
  decide

end DanishLaw.Rules.Straffeloven
