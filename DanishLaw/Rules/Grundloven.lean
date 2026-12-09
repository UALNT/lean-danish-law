/- F6 executable rule formalization:
   Danmarks Riges Grundlov (LOV nr. 169 af 05/06/1953), §§ 3, 42 (stk. 1–3, 5–7), 43, 70 & 73 (stk. 1–3).

   Scope note (transparent per adversarial audit Round 3):
   - Modeled: § 3 (separation of powers), § 42 stk. 1–3 & 5–7 (1/3-MP request to the Speaker within
     3 søgnedage, bar on premature royal assent / stk. 7 urgency override, 5-søgnedage Folketinget
     withdrawal, 30%-quorum rejection, stk. 6 non-referendum categories + mandatory § 19 special-statute
     referendum), § 43 (*ved lov* direct-statute standard for taxes vs. *ifølge lov* standard for
     conscription and state loans), § 70 (religious/descent non-discrimination), and § 73 stk. 1–3
     (substantive expropriation conditions, 1/3-MP election delay, general vs. special compensation courts).
   - Not modeled (left to implementing statutes / judicial doctrine): § 42 stk. 4 (12–18 søgnedage
     scheduling), § 42 stk. 8 (Færøerne/Grønland statutory rules), and the doctrinal boundary between
     compensable expropriation (*ekspropriation*) and compensation-free general regulation (*erstatningsfri regulering*).

   Provenance anchors bind each paragraph to the whitespace-normalized `<DIV CLASS=PARAGRAPH ID="P...">`
   HTML block fetched live from Retsinformation.dk (`POST /api/document/eli/lta/1953/169`), verified
   fail-closed by `tools/verify_grounding.py --live`. Pure Lean 4 kernel proofs only (zero `native_decide`).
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
      { stk := 2, cue := "kan kun", leanDef := "mayRoyalAssentBeforeReferendumPar42Stk2And7" },
      { stk := 5, cue := "dog mindst", leanDef := "billRejectedAtReferendumPar42Stk5" },
      { stk := 6, cue := "medmindre", leanDef := "referendumEligibilityPar42Stk6" }
    ] },
  { ruleModule := "DanishLaw.Rules.Grundloven"
    docId := "lta:1953:169"
    eli := "https://www.retsinformation.dk/eli/lta/1953/169"
    accessionNumber := "A19530016930"
    paragraf := "43"
    rawXmlSha256 := "f5065f623886204209dc990426b5a4ccb40fbd46f4dfdac2d0219fd2484de4b1"
    expectedAmendmentsCount := 0
    claimedCues := [
      { stk := 1, cue := "uden ved lov", leanDef := "lawfulUnderPar43" }
    ] },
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
    claimedCues := [
      { stk := 1, cue := "uden hvor", leanDef := "isSubstantivelyLawfulExpropriationPar73Stk1" },
      { stk := 1, cue := "kan kun", leanDef := "isSubstantivelyLawfulExpropriationPar73Stk1" }
    ] }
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

/-- Grundloven § 42, stk. 6 eligibility outcome.
    Fixes Opus R3 #21: Under § 42, stk. 6 `medmindre`, a special statute for a § 19 act mandates
    a referendum ("skal finde sted") rather than merely permitting a 1/3-MP request. -/
inductive ReferendumEligibility where
  | subjectToOneThirdMPRequest
  | exemptFromPar42Referendum
  | mandatoryBySpecialStatutePar19
  deriving Repr, DecidableEq, BEq

/-- Grundloven § 42, stk. 6: Determines referendum status for any adopted bill category. -/
def referendumEligibilityPar42Stk6
    (cat : BillCategory)
    (specialStatuteMandatesPar19Referendum : Bool := false) : ReferendumEligibility :=
  match cat with
  | .ordinaryBill => .subjectToOneThirdMPRequest
  | .foreignPolicyPar19Act =>
    if specialStatuteMandatesPar19Referendum then .mandatoryBySpecialStatutePar19
    else .exemptFromPar42Referendum
  | _ => .exemptFromPar42Referendum

structure ReferendumRequest where
  billCategory : BillCategory
  requestingMPs : Nat
  /-- Total seats in Folketinget (Grundloven § 28: at most 179). -/
  totalMPs : Nat := 179
  /-- Danish *søgnedage* since final adoption (all calendar days EXCEPT Sundays & public holidays; Saturdays COUNT). -/
  soegnedageSinceAdoption : Nat
  writtenAndSigned : Bool
  /-- § 42, stk. 1: Request must be submitted to the Speaker (*overfor formanden*). -/
  submittedToSpeaker : Bool := true
  deriving Repr, DecidableEq

/-- Grundloven § 42, stk. 1 & stk. 6: Valid 1/3-MP referendum request.
    Enforces `totalMPs >= 3`, `requestingMPs <= totalMPs` (Opus R3 #20), `requestingMPs * 3 >= totalMPs`,
    `soegnedageSinceAdoption <= 3` (Opus R3 #7), written & signed, submitted to the Speaker (Opus R3 #6). -/
def isValidReferendumRequestPar42 (req : ReferendumRequest) : Bool :=
  referendumEligibilityPar42Stk6 req.billCategory false == .subjectToOneThirdMPRequest &&
  req.totalMPs >= 3 &&
  req.requestingMPs <= req.totalMPs &&
  req.requestingMPs * 3 >= req.totalMPs &&
  req.soegnedageSinceAdoption <= 3 &&
  req.writtenAndSigned &&
  req.submittedToSpeaker

/-- Grundloven § 42, stk. 2 & stk. 7: Can the monarch grant royal assent BEFORE the 3-søgnedage
    deadline expires or before a requested referendum completes?
    Only if the bill is exempt from § 42 referendum OR under stk. 7 (`extremelyUrgent && billContainsUrgencyClause`). -/
def mayRoyalAssentBeforeReferendumPar42Stk2And7
    (cat : BillCategory)
    (extremelyUrgent : Bool)
    (billContainsUrgencyClause : Bool) : Bool :=
  match referendumEligibilityPar42Stk6 cat false with
  | .exemptFromPar42Referendum => true
  | .subjectToOneThirdMPRequest => extremelyUrgent && billContainsUrgencyClause
  | .mandatoryBySpecialStatutePar19 => false

/-- Grundloven § 42, stk. 3: When a valid referendum has been requested, Folketinget may decide
    within 5 *søgnedage* from final adoption that the bill lapses (*bortfalder*). -/
def folketingMayWithdrawBillPar42Stk3
    (referendumRequested : Bool)
    (soegnedageSinceAdoption : Nat) : Bool :=
  referendumRequested && soegnedageSinceAdoption <= 5

structure ReferendumOutcome where
  yesVotes : Nat
  noVotes : Nat
  blankOrInvalidVotes : Nat := 0
  eligibleVoters : Nat
  deriving Repr, DecidableEq

/-- Grundloven § 42, stk. 5: Bill falls iff ballots do not exceed eligible electorate,
    a majority of valid votes cast are No (`noVotes > yesVotes`), AND at least 30% of all
    eligible voters (`noVotes * 10 >= eligibleVoters * 3`) voted No (*dog mindst 30 procent*). -/
def billRejectedAtReferendumPar42Stk5 (out : ReferendumOutcome) : Bool :=
  out.eligibleVoters > 0 &&
  out.yesVotes + out.noVotes + out.blankOrInvalidVotes <= out.eligibleVoters &&
  out.noVotes > out.yesVotes &&
  out.noVotes * 10 >= out.eligibleVoters * 3

/-! ### § 43 — Taxation (*ved lov*) vs. Conscription & State Loans (*ifølge lov*) -/

inductive FiscalOrMilitaryMeasure where
  | imposeAlterOrRepealTax  -- "uden ved lov" (direct statutory enactment; restricted delegation)
  | conscriptPersonnel      -- "uden ifølge lov" (pursuant to statute; delegation allowed)
  | raiseStateLoan          -- "uden ifølge lov" (pursuant to statute; delegation allowed)
  deriving Repr, DecidableEq, BEq

inductive LegalAuthorityBasis where
  | byStatuteDirectly       -- *ved lov* (enacted directly in statute)
  | pursuantToStatute       -- *ifølge lov* (administrative act pursuant to statutory delegation)
  | withoutStatute          -- no statutory basis
  deriving Repr, DecidableEq, BEq

/-- Grundloven § 43 (Opus R3 #5 fix):
    Distinguishes the strict *"ved lov"* standard for taxes (imposing, altering, or repealing a tax
    requires direct statutory authority) from the broader *"ifølge lov"* standard for conscription
    and state loans (which permits administrative execution pursuant to statutory delegation). -/
def lawfulUnderPar43 (m : FiscalOrMilitaryMeasure) (basis : LegalAuthorityBasis) : Bool :=
  match m, basis with
  | .imposeAlterOrRepealTax, .byStatuteDirectly => true
  | .imposeAlterOrRepealTax, _ => false
  | .conscriptPersonnel, .byStatuteDirectly => true
  | .conscriptPersonnel, .pursuantToStatute => true
  | .conscriptPersonnel, .withoutStatute => false
  | .raiseStateLoan, .byStatuteDirectly => true
  | .raiseStateLoan, .pursuantToStatute => true
  | .raiseStateLoan, .withoutStatute => false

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
  servesCommonGood : Bool         -- "uden hvor almenvellet kræver det"
  authorizedByStatute : Bool      -- "kan kun ske ifølge lov"
  fullCompensation : Bool         -- "mod fuldstændig erstatning"
  deriving Repr, DecidableEq

/-- Grundloven § 73, stk. 1 (Opus R3 #19 fix): Substantive constitutional validity of compulsory
    expropriation (separated from stk. 3 judicial review). Requires ALL THREE conjunctive prongs. -/
def isSubstantivelyLawfulExpropriationPar73Stk1 (e : ExpropriationProfile) : Bool :=
  e.servesCommonGood &&
  e.authorizedByStatute &&
  e.fullCompensation

/-- Grundloven § 73, stk. 2 (Opus R3 #19 & #7 fix): 1/3 of Folketinget MPs within 3 *søgnedage*
    may require an EXPROPRIATION bill to await a new parliamentary election and re-adoption. -/
def canDelayExpropriationUntilElectionPar73Stk2
    (concernsExpropriation : Bool)
    (requestingMPs totalMPs soegnedageSinceAdoption : Nat) : Bool :=
  concernsExpropriation &&
  totalMPs >= 3 &&
  requestingMPs <= totalMPs &&
  requestingMPs * 3 >= totalMPs &&
  soegnedageSinceAdoption <= 3

inductive ExpropriationDisputeKind where
  | legalityOfExpropriation
  | compensationAmount
  deriving Repr, DecidableEq, BEq

inductive CourtForum where
  | ordinaryCourts
  | specialStatutoryCompensationCourt  -- § 73, stk. 3, 2. pkt.: "domstole oprettet i dette øjemed"
  deriving Repr, DecidableEq, BEq

/-- Grundloven § 73, stk. 3 (1. & 2. pkt.): Ordinary courts may ALWAYS review both legality and
    compensation amount; a special statutory court may ONLY be assigned compensation-amount review. -/
def forumCompetentUnderPar73Stk3 (dispute : ExpropriationDisputeKind) (forum : CourtForum) : Bool :=
  match dispute, forum with
  | _, .ordinaryCourts => true
  | .compensationAmount, .specialStatutoryCompensationCourt => true
  | .legalityOfExpropriation, .specialStatutoryCompensationCourt => false

/-! ### Pure-Kernel Constitutional Meta-Theorems (zero `native_decide`) -/

/-- Tax bills (`directOrIndirectTaxAct`) are ALWAYS exempt from a § 42 referendum. -/
theorem tax_bills_exempt_from_referendum (mand : Bool) :
    referendumEligibilityPar42Stk6 .directOrIndirectTaxAct mand = .exemptFromPar42Referendum := by
  rfl

/-- Under § 43, administrative delegation (*ifølge lov*) suffices for conscription & state loans
    but NEVER suffices to impose, alter, or repeal a tax (*ved lov*). -/
theorem tax_requires_direct_statute_unlike_conscription :
    lawfulUnderPar43 .imposeAlterOrRepealTax .pursuantToStatute = false ∧
    lawfulUnderPar43 .conscriptPersonnel .pursuantToStatute = true ∧
    lawfulUnderPar43 .raiseStateLoan .pursuantToStatute = true := by
  decide

/-- Under § 73, stk. 1, expropriation without full compensation is ALWAYS unconstitutional. -/
theorem expropriation_without_full_compensation_unlawful (cg stat : Bool) :
    isSubstantivelyLawfulExpropriationPar73Stk1
      { servesCommonGood := cg, authorizedByStatute := stat, fullCompensation := false } = false := by
  cases cg <;> cases stat <;> rfl

/-- Under § 73, stk. 3, legality of an expropriation can NEVER be removed from ordinary courts
    to a special compensation court. -/
theorem expropriation_legality_cannot_be_restricted_to_special_court :
    forumCompetentUnderPar73Stk3 .legalityOfExpropriation .specialStatutoryCompensationCourt = false ∧
    forumCompetentUnderPar73Stk3 .legalityOfExpropriation .ordinaryCourts = true := by
  decide

/-- Under § 42, stk. 5, even a unanimous No vote cannot reject a bill if fewer than 30%
    of eligible voters voted No. -/
theorem referendum_requires_30_percent_quorum (out : ReferendumOutcome)
    (h : out.noVotes * 10 < out.eligibleVoters * 3) :
    billRejectedAtReferendumPar42Stk5 out = false := by
  unfold billRejectedAtReferendumPar42Stk5
  have hge : ¬ (out.noVotes * 10 >= out.eligibleVoters * 3) := Nat.not_le.mpr h
  simp [hge]

end DanishLaw.Rules.Grundloven
