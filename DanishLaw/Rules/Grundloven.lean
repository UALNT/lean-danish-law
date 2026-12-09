/- F6 executable rule formalization:
   Danmarks Riges Grundlov (LOV nr. 169 af 05/06/1953), §§ 3, 42, 43, 70 & 73.

   Every clause is aligned line-by-line against official Retsinformation.dk pre-2007 HTML
   (`data/xml/grundloven.html` / live `POST /api/document/eli/lta/1953/169`) and anchored
   to canonical `<DIV CLASS=PARAGRAPH ID="P...">` SHA-256 hashes + exception-cue claims
   verified fail-closed by `tools/verify_grounding.py --live`.

   Pure Lean 4 kernel proofs only (zero `native_decide`).
-/
import DanishLaw.Model

namespace DanishLaw.Rules.Grundloven

open DanishLaw

/-- Fail-closed provenance anchors bound to canonical `<DIV CLASS=PARAGRAPH>` HTML blocks
    from official Retsinformation.dk (`lta:1953:169`). -/
def sourceAnchors : List SourceAnchor := [
  { ruleModule := "DanishLaw.Rules.Grundloven"
    docId := "lta:1953:169"
    eli := "https://www.retsinformation.dk/eli/lta/1953/169"
    accessionNumber := "A19530016930"
    paragraf := "3"
    rawXmlSha256 := "59c6b1cc6e8d57c9575283593bbb19d54cbecee4f83a80f345b38e1f8a8bc0a4"
    expectedAmendmentsCount := 0
    claimedCues := [] },
  { ruleModule := "DanishLaw.Rules.Grundloven"
    docId := "lta:1953:169"
    eli := "https://www.retsinformation.dk/eli/lta/1953/169"
    accessionNumber := "A19530016930"
    paragraf := "42"
    rawXmlSha256 := "e6020774da2e4846079fa9eba1e75a7c6822409cbc97b65aade0cff831c11229"
    expectedAmendmentsCount := 0
    claimedCues := [
      { stk := 6, cue := "medmindre", leanDef := "billSubjectToReferendumPar42" }
    ] },
  { ruleModule := "DanishLaw.Rules.Grundloven"
    docId := "lta:1953:169"
    eli := "https://www.retsinformation.dk/eli/lta/1953/169"
    accessionNumber := "A19530016930"
    paragraf := "43"
    rawXmlSha256 := "f5065f623886204209dc990426b5a4ccb40fbd46f4dfdac2d0219fd2484de4b1"
    expectedAmendmentsCount := 0
    claimedCues := [] },
  { ruleModule := "DanishLaw.Rules.Grundloven"
    docId := "lta:1953:169"
    eli := "https://www.retsinformation.dk/eli/lta/1953/169"
    accessionNumber := "A19530016930"
    paragraf := "70"
    rawXmlSha256 := "b50ee9c008568c576afb10374a59093a599b055fe784c127439dbb45f2d8a249"
    expectedAmendmentsCount := 0
    claimedCues := [] },
  { ruleModule := "DanishLaw.Rules.Grundloven"
    docId := "lta:1953:169"
    eli := "https://www.retsinformation.dk/eli/lta/1953/169"
    accessionNumber := "A19530016930"
    paragraf := "73"
    rawXmlSha256 := "8242c64b715152bbd6d70b007c45471eb5f6e33a8ba21d5b459893b249fd33fe"
    expectedAmendmentsCount := 0
    claimedCues := [] }
]

/-! ### § 3 — Separation of Powers (*Magtens tredeling*) -/

inductive StateBranch where
  | kingAndFolketingJointly  -- Den lovgivende magt
  | kingExecutive            -- Den udøvende magt
  | courts                   -- Den dømmende magt
  deriving Repr, DecidableEq, BEq

inductive StatePower where
  | legislative
  | executive
  | judicial
  deriving Repr, DecidableEq, BEq

/-- Grundloven § 3: constitutional bearer of each state power. -/
def constitutionalBearerPar3 : StatePower → StateBranch
  | .legislative => .kingAndFolketingJointly
  | .executive => .kingExecutive
  | .judicial => .courts

/-! ### § 42 — Popular Referendum on Adopted Bills (*Folkeafstemning*) -/

inductive BillCategory where
  | ordinaryBill
  | financeOrAppropriationAct     -- finanslove, tillægsbevillingslove, midlertidige bevillingslove
  | stateLoanAct                  -- statslånslove
  | staffingSalaryOrPensionAct    -- normeringslove, lønnings- og pensionslove
  | citizenshipAct                -- love om meddelelse af indfødsret
  | expropriationAct              -- love om ekspropriation
  | directOrIndirectTaxAct        -- love om direkte og indirekte skatter
  | treatyImplementationAct       -- love til gennemførelse af bestående traktatmæssige forpligtelser
  | royalHouseholdPar8to11Act     -- love omhandlet i §§ 8, 9, 10 og 11
  | foreignPolicyPar19Act         -- beslutninger efter § 19 i lovs form
  | constitutionalAmendmentPar88  -- grundlovsændringer (§ 88)
  deriving Repr, DecidableEq, BEq

/-- Grundloven § 42, stk. 6: Whether an adopted bill can be subjected to a § 42 referendum.
    Handles the explicit `medmindre` exception for § 19 acts when authorized by special statute. -/
def billSubjectToReferendumPar42
    (cat : BillCategory)
    (specialStatuteAuthorizesPar19Referendum : Bool := false) : Bool :=
  match cat with
  | .ordinaryBill => true
  | .foreignPolicyPar19Act => specialStatuteAuthorizesPar19Referendum
  | _ => false

structure ReferendumRequest where
  billCategory : BillCategory
  specialStatuteAuthorizesPar19 : Bool := false
  requestingMPs : Nat
  totalMPs : Nat := 179
  weekdaysSinceAdoption : Nat
  writtenAndSigned : Bool
  deriving Repr, DecidableEq

/-- Grundloven § 42, stk. 1 & stk. 6: Valid 1/3-MP referendum request.
    Exact integer arithmetic: `requestingMPs * 3 >= totalMPs` (for 179 MPs, requires >= 60 MPs)
    within 3 weekdays (`<= 3`), written and signed, on a referendum-eligible bill. -/
def isValidReferendumRequestPar42 (req : ReferendumRequest) : Bool :=
  billSubjectToReferendumPar42 req.billCategory req.specialStatuteAuthorizesPar19 &&
  req.totalMPs > 0 &&
  req.requestingMPs * 3 >= req.totalMPs &&
  req.weekdaysSinceAdoption <= 3 &&
  req.writtenAndSigned

structure ReferendumOutcome where
  yesVotes : Nat
  noVotes : Nat
  eligibleVoters : Nat
  deriving Repr, DecidableEq

/-- Grundloven § 42, stk. 5: Bill falls iff majority of voting electors (`noVotes > yesVotes`)
    AND at least 30% of all eligible voters (`noVotes * 10 >= eligibleVoters * 3`) vote No. -/
def billRejectedAtReferendumPar42Stk5 (out : ReferendumOutcome) : Bool :=
  out.eligibleVoters > 0 &&
  out.noVotes > out.yesVotes &&
  out.noVotes * 10 >= out.eligibleVoters * 3

/-! ### § 43 — Taxation, Conscription, and State Loans Require Statute -/

inductive FiscalOrMilitaryMeasure where
  | imposeAlterOrRepealTax
  | conscriptPersonnel
  | raiseStateLoan
  deriving Repr, DecidableEq, BEq

/-- Grundloven § 43: None of these measures may occur without statutory enactment (`byStatute`). -/
def lawfulUnderPar43 (_m : FiscalOrMilitaryMeasure) (byStatute : Bool) : Bool :=
  byStatute

/-! ### § 70 — Freedom from Religious / Descent-Based Discrimination -/

structure Par70Action where
  basedOnReligiousBeliefOrDescent : Bool
  deprivesCivilOrPoliticalRights : Bool := false
  exemptsFromGeneralCivicDuty : Bool := false
  deriving Repr, DecidableEq

/-- Grundloven § 70: Unlawful if religious belief or descent is used to deprive full
    civil/political rights OR to escape a general civic duty. -/
def violatesPar70 (a : Par70Action) : Bool :=
  a.basedOnReligiousBeliefOrDescent &&
  (a.deprivesCivilOrPoliticalRights || a.exemptsFromGeneralCivicDuty)

/-! ### § 73 — Inviolability of Property & Expropriation (*Ekspropriation*) -/

structure ExpropriationProfile where
  servesCommonGood : Bool         -- hvor almenvellet kræver det
  authorizedByStatute : Bool      -- ifølge lov
  fullCompensation : Bool         -- mod fuldstændig erstatning
  judicialReviewAvailable : Bool  -- stk. 3: prøvelse af lovlighed og erstatningens størrelse
  deriving Repr, DecidableEq

/-- Grundloven § 73, stk. 1 & stk. 3: Compulsory expropriation is constitutionally valid
    iff it serves the common good, has statutory authority, grants full compensation, and
    remains open to judicial review of both legality and compensation amount. -/
def isLawfulExpropriationPar73 (e : ExpropriationProfile) : Bool :=
  e.servesCommonGood &&
  e.authorizedByStatute &&
  e.fullCompensation &&
  e.judicialReviewAvailable

/-- Grundloven § 73, stk. 2: 1/3 of Folketinget MPs within 3 weekdays may force an
    expropriation bill to await a new parliamentary election and re-adoption. -/
def canDelayExpropriationUntilElectionPar73Stk2
    (requestingMPs totalMPs weekdaysSinceAdoption : Nat) : Bool :=
  totalMPs > 0 &&
  requestingMPs * 3 >= totalMPs &&
  weekdaysSinceAdoption <= 3

/-! ### Pure-Kernel Constitutional Meta-Theorems (zero `native_decide`) -/

/-- Tax bills (`directOrIndirectTaxAct`) can NEVER be forced to a § 42 referendum. -/
theorem tax_bills_exempt_from_referendum (auth : Bool) :
    billSubjectToReferendumPar42 .directOrIndirectTaxAct auth = false := by
  rfl

/-- Under § 43, imposing, altering, or repealing a tax without a statute is ALWAYS unlawful. -/
theorem no_tax_change_without_statute (m : FiscalOrMilitaryMeasure) :
    lawfulUnderPar43 m false = false := by
  rfl

/-- Under § 73, expropriation without full compensation is ALWAYS unconstitutional. -/
theorem expropriation_without_full_compensation_unlawful
    (cg stat jr : Bool) :
    isLawfulExpropriationPar73
      { servesCommonGood := cg, authorizedByStatute := stat,
        fullCompensation := false, judicialReviewAvailable := jr } = false := by
  cases cg <;> cases stat <;> cases jr <;> rfl

/-- Under § 42, stk. 5, even a unanimous No vote cannot reject a bill if fewer than 30%
    of eligible voters voted No. -/
theorem referendum_requires_30_percent_quorum (out : ReferendumOutcome)
    (h : out.noVotes * 10 < out.eligibleVoters * 3) :
    billRejectedAtReferendumPar42Stk5 out = false := by
  unfold billRejectedAtReferendumPar42Stk5
  have hge : ¬ (out.noVotes * 10 >= out.eligibleVoters * 3) := Nat.not_le.mpr h
  simp [hge]

end DanishLaw.Rules.Grundloven
