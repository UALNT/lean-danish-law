/- F6 executable rule formalization:
   Straffeloven (LBK nr. 1294 af 07/11/2025):
   - § 15: Minimum age bar (*kriminel lavalder* = 15 years)
   - § 93, stk. 1–4: Limitation tiers (incl. life imprisonment -> no limitation,
     5-year floor under stk. 2, 10-year floor under stk. 3, multi-offence max under stk. 4)
   - § 93 a: International treaty-mandated imprescriptibility
   - § 93 b, stk. 1: Kapitel 13 a (*Visse internationale forbrydelser*) -> no limitation
   - § 93 b, stk. 2: Listed sexual offences (§§ 210, 216–224, 225 jf. 216–224, 226, 227 stk. 1)
     against persons under 18 -> no limitation

   Fixes from cross-model adversarial review (Claude Opus):
   - C2 FIXED: `MaxPenalty` distinguishes `.fine`, `.fixedMonths Nat` (handles 1½ år = 18 mo),
     and `.life` (manddrab § 237 -> `.noLimitation`, never 15 years!).
   - H4 FIXED: Models § 93, stk. 2, stk. 3, stk. 4, and separates § 93 a (treaty) from
     § 93 b, stk. 1 (Kapitel 13 a).
   - M9 FIXED: Renamed `isCriminallyLiable` -> `meetsCriminalAgeRequirement` (honest scope:
     § 15 is a necessary bar for age < 15, not sufficient alone for criminal liability).
-/
import DanishLaw.Model

namespace DanishLaw.Rules.Straffeloven

open DanishLaw

/-- Fail-closed provenance anchors bound to raw canonical `<Paragraf>` XML subtrees.
    Note: `expectedAmendmentsCount := 4` tracks the 4 post-LBK 2026 amending acts in `<Meta><Change>`. -/
def sourceAnchors : List SourceAnchor := [
  { ruleModule := "DanishLaw.Rules.Straffeloven"
    docId := "lta:2025:1294"
    eli := "https://www.retsinformation.dk/eli/lta/2025/1294"
    accessionNumber := "A20250129429"
    paragraf := "15"
    rawXmlSha256 := "e291bec3bbe3ccfd04be14cd94a0d0d01d74707ce63ae838f54ea1734d124beb"
    expectedAmendmentsCount := 4
    claimedCues := [] },
  { ruleModule := "DanishLaw.Rules.Straffeloven"
    docId := "lta:2025:1294"
    eli := "https://www.retsinformation.dk/eli/lta/2025/1294"
    accessionNumber := "A20250129429"
    paragraf := "93"
    rawXmlSha256 := "03aa08b854cec01804781e6b714469b36e021d1f9071cc3e2a15853e5f0efa2e"
    expectedAmendmentsCount := 4
    claimedCues := [
      { stk := 2, cue := "i intet tilfælde", leanDef := "limitationUnderPar93Stk1to3" },
      { stk := 3, cue := "i intet tilfælde", leanDef := "limitationUnderPar93Stk1to3" }
    ] },
  { ruleModule := "DanishLaw.Rules.Straffeloven"
    docId := "lta:2025:1294"
    eli := "https://www.retsinformation.dk/eli/lta/2025/1294"
    accessionNumber := "A20250129429"
    paragraf := "93a"
    rawXmlSha256 := "a6f309229601287f105506f2e68795626b55cf89faef6c08e14a8fd805aa1db8"
    expectedAmendmentsCount := 4
    claimedCues := [] },
  { ruleModule := "DanishLaw.Rules.Straffeloven"
    docId := "lta:2025:1294"
    eli := "https://www.retsinformation.dk/eli/lta/2025/1294"
    accessionNumber := "A20250129429"
    paragraf := "93b"
    rawXmlSha256 := "669750c79e9d6bb2400101c2918b20181d333f1cf19c486b6c23f3f820e2e08f"
    expectedAmendmentsCount := 4
    claimedCues := [] }
]

/-! ### Straffeloven § 15 (Kriminel lavalder) -/

def criminalAgeThreshold : Nat := 15

/-- Straffeloven § 15: Acts committed by children under 15 are not punishable.
    Returns `false` when barred by age (< 15), `true` when age does not bar punishment
    (necessary, not sufficient, for criminal liability). -/
def meetsCriminalAgeRequirement (ageAtOffence : Nat) : Bool :=
  decide (ageAtOffence ≥ criminalAgeThreshold)

theorem under_15_barred_by_par15 (age : Nat) (h : age < 15) :
    meetsCriminalAgeRequirement age = false := by
  simp [meetsCriminalAgeRequirement, criminalAgeThreshold]
  omega

/-! ### Straffeloven §§ 93, 93 a, 93 b (Forældelsesfrister) -/

/-- Exact statutory maximum penalty representation (fixes C2 & H4):
    handles fines, fractional-year fixed prison sentences (in months, e.g. 1½ år = 18),
    and life imprisonment (`life`, e.g. manddrab § 237). -/
inductive MaxPenalty where
  | fine
  | fixedMonths (months : Nat)
  | life
  deriving Repr, DecidableEq, BEq

inductive LimitationPeriod where
  | years (n : Nat)
  | noLimitation
  deriving Repr, DecidableEq, BEq

/-- Total ordering on `LimitationPeriod` where `.noLimitation` dominates every finite duration. -/
def maxLimitation (a b : LimitationPeriod) : LimitationPeriod :=
  match a, b with
  | .noLimitation, _ => .noLimitation
  | _, .noLimitation => .noLimitation
  | .years x, .years y => .years (Nat.max x y)

/-- Straffeloven § 93, stk. 1, nr. 1–4:
    - ≤ 1 year (12 months) or fine -> 2 years (nr. 1)
    - ≤ 4 years (48 months) -> 5 years (nr. 2)
    - ≤ 10 years (120 months) -> 10 years (nr. 3)
    - fixed imprisonment > 10 years -> 15 years (nr. 4: "fængsel på bestemt tid")
    - life imprisonment -> no limitation (outside § 93, stk. 1) -/
def baseLimitationStk1 : MaxPenalty → LimitationPeriod
  | .fine => .years 2
  | .fixedMonths m =>
    if m ≤ 12 then .years 2
    else if m ≤ 48 then .years 5
    else if m ≤ 120 then .years 10
    else .years 15
  | .life => .noLimitation

/-- Statutory profile of a single charged offence for §§ 93, 93 a, 93 b evaluation. -/
structure OffenceProfile where
  maxPenalty : MaxPenalty
  /-- § 93, stk. 2, nr. 1: Straffeloven § 296 stk. 3, § 297 stk. 2, or § 302 stk. 2. -/
  isPar296_297_302 : Bool := false
  /-- § 93, stk. 2, nr. 2: Tax, customs, levy, or subsidy offence with potential unjust enrichment. -/
  isTaxCustomsLevySubsidyWithGain : Bool := false
  /-- § 93, stk. 3: Straffeloven § 290 b. -/
  isPar290b : Bool := false
  /-- § 93 a: Covered by an international convention acceded to by Denmark under which
      criminal liability is imprescriptible. -/
  coveredByTreatyPar93a : Bool := false
  /-- § 93 b, stk. 1: Covered by Straffeloven Kapitel 13 a (*Visse internationale forbrydelser*). -/
  coveredByKapitel13a : Bool := false
  /-- § 93 b, stk. 2: Listed sexual offence (§§ 210, 216–224, 225 jf. 216–224, 226, 227 stk. 1)
      committed against a person under 18. -/
  coveredByPar93bStk2Minor : Bool := false
  deriving Repr, DecidableEq, BEq

/-- § 93, stk. 1–3 ONLY (excludes §§ 93 a and 93 b): used as the basis for § 93, stk. 4
    harmonization across multiple offences committed by a single act (fixes Opus N2). -/
def limitationUnderPar93Stk1to3 (o : OffenceProfile) : LimitationPeriod :=
  let base := baseLimitationStk1 o.maxPenalty
  let withStk2 :=
    if o.isPar296_297_302 || o.isTaxCustomsLevySubsidyWithGain then
      maxLimitation base (.years 5)
    else
      base
  if o.isPar290b then
    maxLimitation withStk2 (.years 10)
  else
    withStk2

/-- Compute statutory limitation period for a single offence under §§ 93 (stk. 1–3), 93 a, 93 b. -/
def limitationForOffence (o : OffenceProfile) : LimitationPeriod :=
  if o.coveredByTreatyPar93a || o.coveredByKapitel13a || o.coveredByPar93bStk2Minor then
    .noLimitation
  else
    limitationUnderPar93Stk1to3 o

/-- § 93, stk. 4 (N2 FIX): Harmonized period under **stk. 1–3** when one act commits
    multiple offences. Returns `none` for an empty offence list. Does NOT leak § 93 a / § 93 b
    imprescriptibility onto companion ordinary offences. -/
def harmonizedStk1to3ForSingleAct : List OffenceProfile → Option LimitationPeriod
  | [] => none
  | o :: os =>
    some (os.foldl (fun acc x => maxLimitation acc (limitationUnderPar93Stk1to3 x))
                   (limitationUnderPar93Stk1to3 o))

/-- Effective limitation period for a specific offence `o` committed as part of a single act
    alongside `allInAct` (§ 93, stk. 1–4 + §§ 93 a–93 b):
    - If `o` itself is imprescriptible under § 93 a or § 93 b -> `.noLimitation`
    - Otherwise -> longest period under **stk. 1–3** across all offences in the act. -/
def limitationForOffenceInSingleAct (o : OffenceProfile) (allInAct : List OffenceProfile) : LimitationPeriod :=
  if o.coveredByTreatyPar93a || o.coveredByKapitel13a || o.coveredByPar93bStk2Minor then
    .noLimitation
  else
    match harmonizedStk1to3ForSingleAct (o :: allInAct) with
    | some p => p
    | none => limitationUnderPar93Stk1to3 o

/-! ### Pure Lean 4 Kernel Theorems (Zero `native_decide`) -/

/-- C2 proof: Offences punishable by life imprisonment (e.g. manddrab § 237) NEVER expire. -/
theorem life_imprisonment_no_limitation (o : OffenceProfile)
    (h : o.maxPenalty = .life) :
    limitationForOffence o = .noLimitation := by
  unfold limitationForOffence limitationUnderPar93Stk1to3
  by_cases h1 : (o.coveredByTreatyPar93a || o.coveredByKapitel13a || o.coveredByPar93bStk2Minor) = true
  · simp [h1]
  · simp [h1, h, baseLimitationStk1, maxLimitation]

/-- N2 proof: A companion § 93 b, stk. 2 offence (4-year max) committed in the same act
    as an ordinary assault (3-year max) does NOT make the ordinary assault imprescriptible —
    the assault receives the harmonized stk. 1–3 period (5 years), while the § 93 b offence
    itself remains imprescriptible. -/
theorem par93b_does_not_leak_to_companion_assault :
    let sexOffence : OffenceProfile := { maxPenalty := .fixedMonths 48, coveredByPar93bStk2Minor := true }
    let assault : OffenceProfile := { maxPenalty := .fixedMonths 36 }
    limitationForOffenceInSingleAct sexOffence [assault] = .noLimitation ∧
    limitationForOffenceInSingleAct assault [sexOffence] = .years 5 := by
  decide

/-- H4 proof: 1½ years maximum imprisonment (18 months) maps to 5-year limitation, not 2-year. -/
theorem eighteen_months_gives_five_years :
    baseLimitationStk1 (.fixedMonths 18) = .years 5 := by
  decide

/-- H4 proof: § 93, stk. 2 guarantees at least 5 years for tax/customs/subsidy offences with gain. -/
theorem tax_offence_at_least_five_years (m : Nat) :
    let o : OffenceProfile := { maxPenalty := .fixedMonths m, isTaxCustomsLevySubsidyWithGain := true }
    ∃ n, limitationForOffence o = .years n ∧ 5 ≤ n := by
  unfold limitationForOffence limitationUnderPar93Stk1to3 baseLimitationStk1 maxLimitation
  by_cases h12 : m ≤ 12 <;> by_cases h48 : m ≤ 48 <;> by_cases h120 : m ≤ 120 <;>
  simp [h12, h48, h120]

/-- H4 proof: § 93, stk. 3 guarantees at least 10 years for § 290 b. -/
theorem par290b_at_least_ten_years (m : Nat) :
    let o : OffenceProfile := { maxPenalty := .fixedMonths m, isPar290b := true }
    ∃ n, limitationForOffence o = .years n ∧ 10 ≤ n := by
  unfold limitationForOffence limitationUnderPar93Stk1to3 baseLimitationStk1 maxLimitation
  by_cases h12 : m ≤ 12 <;> by_cases h48 : m ≤ 48 <;> by_cases h120 : m ≤ 120 <;>
  simp [h12, h48, h120]

/-- H4 proof: § 93 b, stk. 1 (Kapitel 13 a international crimes) is distinct from § 93 a (treaties)
    and independently yields no limitation. -/
theorem kapitel13a_no_limitation (o : OffenceProfile) (h : o.coveredByKapitel13a = true) :
    limitationForOffence o = .noLimitation := by
  simp [limitationForOffence, h]

/-- Monotonicity of `baseLimitationStk1` across fixed imprisonment lengths. -/
theorem baseLimitationStk1_monotone (a b : Nat) (h : a ≤ b) :
    ∃ x y, baseLimitationStk1 (.fixedMonths a) = .years x ∧
           baseLimitationStk1 (.fixedMonths b) = .years y ∧ x ≤ y := by
  unfold baseLimitationStk1
  by_cases ha12 : a ≤ 12 <;> by_cases ha48 : a ≤ 48 <;> by_cases ha120 : a ≤ 120 <;>
  by_cases hb12 : b ≤ 12 <;> by_cases hb48 : b ≤ 48 <;> by_cases hb120 : b ≤ 120 <;>
  simp [ha12, ha48, ha120, hb12, hb48, hb120] <;> omega

end DanishLaw.Rules.Straffeloven
