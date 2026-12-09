/- F6 executable rule formalization:
   Forvaltningsloven (LBK nr. 433 af 22/04/2014), Kapitel 1 (§ 2) & Kapitel 2 (§§ 3–4, § 6).

   Every clause is aligned line-by-line against `data/xml/forvaltningsloven.xml` and anchored
   to raw canonical `<Paragraf>` XML SHA-256 hashes + `<Meta><Change>` count + explicit
   exception-cue claims verified fail-closed by `tools/verify_grounding.py`.

   Fixes from cross-model adversarial review (Claude Opus):
   - C1 FIXED: § 4, stk. 3, 2. pkt. ("Bestemmelserne i § 3 gælder ikke for regionsråds eller
     kommunalbestyrelsers beslutninger om vederlag m.v. til medlemmer") is an EXEMPTION
     allowing participation — standalone from elections and limited to regionsråd /
     kommunalbestyrelser.
   - H5 FIXED: § 4, stk. 2, 2. pkt. models BOTH conjunctive prongs:
     (wouldLoseQuorum || seriousCompositionConcern) && cannotPostponeWithoutSubstantialHarm.
   - M9 FIXED: Scope (§ 2, stk. 1–2) and procedural notification/self-recusal (§ 6, stk. 1 & 3)
     are explicitly modeled.
-/
import DanishLaw.Model

namespace DanishLaw.Rules.Inhabilitet

open DanishLaw

/-- Fail-closed provenance anchors bound to raw canonical `<Paragraf>` XML subtrees. -/
def sourceAnchors : List SourceAnchor := [
  { ruleModule := "DanishLaw.Rules.Inhabilitet"
    docId := "lta:2014:433"
    eli := "https://www.retsinformation.dk/eli/lta/2014/433"
    accessionNumber := "A20140043329"
    paragraf := "2"
    rawXmlSha256 := "824a182de119229c176d7e06cf3c8d6aa9a248ef6e8bf3c61c3af0e187c5d4cd"
    expectedAmendmentsCount := 2
    claimedCues := [] },
  { ruleModule := "DanishLaw.Rules.Inhabilitet"
    docId := "lta:2014:433"
    eli := "https://www.retsinformation.dk/eli/lta/2014/433"
    accessionNumber := "A20140043329"
    paragraf := "3"
    rawXmlSha256 := "196317c3716d5c6cae0ba514fe77b8f781a692ff405c754d577bda36ead47017"
    expectedAmendmentsCount := 2
    claimedCues := [
      { stk := 2, cue := "dog ikke", leanDef := "isInhabilUnderPar3" }
    ] },
  { ruleModule := "DanishLaw.Rules.Inhabilitet"
    docId := "lta:2014:433"
    eli := "https://www.retsinformation.dk/eli/lta/2014/433"
    accessionNumber := "A20140043329"
    paragraf := "4"
    rawXmlSha256 := "4beb5f2607a336be34e7f5daab13f7f5445a0fe5fb1fee551c5423a92ab55332"
    expectedAmendmentsCount := 2
    claimedCues := [
      { stk := 1, cue := "gælder ikke", leanDef := "exemptUnderPar4Stk1" },
      { stk := 2, cue := "dog ikke", leanDef := "exemptUnderPar4Stk2Pkt2" },
      { stk := 3, cue := "uanset", leanDef := "exemptUnderPar4Stk3Pkt1" },
      { stk := 3, cue := "gælder ikke", leanDef := "exemptUnderPar4Stk3Pkt2" }
    ] },
  { ruleModule := "DanishLaw.Rules.Inhabilitet"
    docId := "lta:2014:433"
    eli := "https://www.retsinformation.dk/eli/lta/2014/433"
    accessionNumber := "A20140043329"
    paragraf := "6"
    rawXmlSha256 := "169e322539dc1f0d05faa21d71b1bf7f6760428ca8911a1f6d8f113d89149a3a"
    expectedAmendmentsCount := 2
    claimedCues := [
      { stk := 1, cue := "medmindre", leanDef := "mustNotifyOfDisqualification" },
      { stk := 3, cue := "jfr. dog", leanDef := "mayParticipateInOwnRecusalDecision" },
      { stk := 3, cue := "dog ikke", leanDef := "mayParticipateInOwnRecusalDecision" }
    ] }
]

/-- Type of administrative body handling the case (determines § 4, stk. 1–3 applicability). -/
inductive BodyKind where
  /-- Individual / monocratic authority or administrative caseworker (§ 4, stk. 1). -/
  | nonCollegial
  /-- General collegial administrative body (*kollegial forvaltningsmyndighed*, § 4, stk. 2 & stk. 3, 1. pkt.). -/
  | collegialOther
  /-- Regional council (*regionsråd*) or municipal council (*kommunalbestyrelse*, § 4, stk. 3, 2. pkt.). -/
  | regionsraadOrKommunalbestyrelse
  deriving Repr, DecidableEq, BEq

def BodyKind.isCollegial : BodyKind → Bool
  | .nonCollegial => false
  | .collegialOther => true
  | .regionsraadOrKommunalbestyrelse => true

/-- Type of administrative matter (§ 2, stk. 1–2 scope of Kapitel 2). -/
inductive MatterKind where
  /-- § 2, stk. 1: Case in which an administrative decision (*afgørelse*) is or will be made. -/
  | administrativeDecision
  /-- § 2, stk. 2: Contract formation or similar private-law disposition (*kontraktsforhold*). -/
  | contractOrPrivateDisposition
  /-- Other administrative activity outside § 2, stk. 1–2 (unless extended by minister under § 2, stk. 4). -/
  | otherActivity
  deriving Repr, DecidableEq, BEq

/-- Structured facts for evaluating Forvaltningsloven §§ 2–4 & § 6. -/
structure CaseFacts where
  /-- § 2, stk. 1–2: Type of matter. -/
  matter : MatterKind := .administrativeDecision
  /-- Type of body (§ 4, stk. 1–3). -/
  body : BodyKind := .nonCollegial
  /-- N6 FIX: § 4, stk. 2 & stk. 3, 1. pkt. apply specifically to *members* (*medlemmer*)
      of a collegial body. Non-member administrative staff preparing a case for a municipal
      council fall under § 4, stk. 1 instead. -/
  isMemberOfCollegialBody : Bool := false
  /-- § 3, stk. 1, nr. 1: Particular personal/economic interest or representation. -/
  personalOrEconomicInterest : Bool := false
  /-- § 3, stk. 1, nr. 2: Spouse, close relative, or close associate has such interest. -/
  closeFamilyInterest : Bool := false
  /-- § 3, stk. 1, nr. 3: Management/close tie to private legal person with particular interest. -/
  companyOrOrgRole : Bool := false
  /-- § 3, stk. 1, nr. 4: Prior involvement in appeal/supervision target authority. -/
  priorLowerInstanceRole : Bool := false
  /-- § 3, stk. 1, nr. 5: Other concrete circumstances apt to raise doubt about impartiality. -/
  otherDoubtOfImpartiality : Bool := false
  /-- § 3, stk. 2: Nature/strength of interest, case type, or official's role creates no risk
      of influence by irrelevant considerations. -/
  noRiskOfImproperInfluence : Bool := false
  /-- § 4, stk. 1: Replacing the person is impossible or entails substantial difficulty/concern. -/
  substitutionImpossibleOrSubstantialDifficulty : Bool := false
  /-- § 4, stk. 2, 2. pkt. (limb 1a): Collegial body would lose quorum (*beslutningsdygtighed*). -/
  wouldLoseQuorum : Bool := false
  /-- § 4, stk. 2, 2. pkt. (limb 1b): Serious concern regarding body's composition (*sammensætning*). -/
  seriousCompositionConcern : Bool := false
  /-- § 4, stk. 2, 2. pkt. (limb 2 — conjunctive): Handling cannot be postponed without
      substantial harm to public or private interests. -/
  cannotPostponeWithoutSubstantialHarm : Bool := false
  /-- § 4, stk. 3, 1. pkt.: Collegial body election of members to public office/hverv. -/
  isElectionOfMembersToOffice : Bool := false
  /-- § 4, stk. 3, 2. pkt.: Decision by regionsråd or kommunalbestyrelse regarding
      member remuneration (*vederlag m.v. til medlemmer*). -/
  isMemberRemunerationDecision : Bool := false
  /-- § 6, stk. 1: Official is aware of a § 3, stk. 1 circumstance. -/
  awareOfPar3Stk1Circumstance : Bool := false
  /-- § 6, stk. 1: Manifestly without significance (*åbenbart, at forholdet er uden betydning*). -/
  manifestlyInsignificant : Bool := false
  /-- § 6, stk. 3, 2. pkt.: Specific statutory rule elsewhere overrides self-recusal ban. -/
  otherStatuteOverridesPar6Stk3 : Bool := false
  deriving Repr, DecidableEq, BEq

/-- § 2, stk. 1–2: Kapitel 2 (inhabilitet) applies to administrative decisions AND
    contract/private-law dispositions. -/
def kapitel2Applies (f : CaseFacts) : Bool :=
  match f.matter with
  | .administrativeDecision => true
  | .contractOrPrivateDisposition => true
  | .otherActivity => false

/-- § 3, stk. 1, nr. 1–5: Any statutory ground of disqualification is present. -/
def hasPar3Stk1Ground (f : CaseFacts) : Bool :=
  f.personalOrEconomicInterest ||
  f.closeFamilyInterest ||
  f.companyOrOrgRole ||
  f.priorLowerInstanceRole ||
  f.otherDoubtOfImpartiality

/-- Whether the person is acting as a *member* of a collegial administrative body. -/
def actsAsCollegialMember (f : CaseFacts) : Bool :=
  f.body.isCollegial && f.isMemberOfCollegialBody

/-- § 4, stk. 1: Applies to anyone who is NOT a member of a collegial body (including
    non-member administrative staff preparing cases for a municipal council). -/
def exemptUnderPar4Stk1 (f : CaseFacts) : Bool :=
  !actsAsCollegialMember f && f.substitutionImpossibleOrSubstantialDifficulty

/-- § 4, stk. 2, 2. pkt.: For *members* of a collegial body, § 3 still applies even if no
    substitute can be called (§ 4, stk. 2, 1. pkt.), UNLESS (quorum loss OR composition concern)
    AND (cannot be postponed without substantial harm). -/
def exemptUnderPar4Stk2Pkt2 (f : CaseFacts) : Bool :=
  actsAsCollegialMember f &&
  (f.wouldLoseQuorum || f.seriousCompositionConcern) &&
  f.cannotPostponeWithoutSubstantialHarm

/-- § 4, stk. 3, 1. pkt.: In collegial body elections of members to public offices (*hverv*),
    a *member* may participate regardless of § 3 even if nominated. -/
def exemptUnderPar4Stk3Pkt1 (f : CaseFacts) : Bool :=
  actsAsCollegialMember f && f.isElectionOfMembersToOffice

/-- § 4, stk. 3, 2. pkt.: § 3 DOES NOT APPLY to regional council (*regionsråd*) or
    municipal council (*kommunalbestyrelse*) decisions on member remuneration (*vederlag m.v.*).
    Independent of elections. -/
def exemptUnderPar4Stk3Pkt2 (f : CaseFacts) : Bool :=
  match f.body with
  | .regionsraadOrKommunalbestyrelse => f.isMemberRemunerationDecision
  | _ => false

/-- Combined § 4 exemption from § 3. -/
def exemptUnderPar4 (f : CaseFacts) : Bool :=
  exemptUnderPar4Stk1 f ||
  exemptUnderPar4Stk2Pkt2 f ||
  exemptUnderPar4Stk3Pkt1 f ||
  exemptUnderPar4Stk3Pkt2 f

/-- § 3, stk. 1–2: Whether the person is disqualified (*inhabil*) under § 3. -/
def isInhabilUnderPar3 (f : CaseFacts) : Bool :=
  kapitel2Applies f && hasPar3Stk1Ground f && !f.noRiskOfImproperInfluence

/-- § 3, stk. 3 & § 4, stk. 1–3: Whether the person may participate in deciding or
    preparing the substantive case. -/
def mayParticipate (f : CaseFacts) : Bool :=
  !isInhabilUnderPar3 f || exemptUnderPar4 f

/-- § 6, stk. 1: Duty to promptly notify superior (or collegial body) of § 3, stk. 1
    circumstances, unless manifestly insignificant. -/
def mustNotifyOfDisqualification (f : CaseFacts) : Bool :=
  kapitel2Applies f && f.awareOfPar3Stk1Circumstance && !f.manifestlyInsignificant

/-- § 6, stk. 3: Person may NOT participate in deciding their own disqualification,
    subject to § 4, stk. 1–2 and statutory exceptions under § 6, stk. 3, 2. pkt. -/
def mayParticipateInOwnRecusalDecision (f : CaseFacts) : Bool :=
  exemptUnderPar4Stk1 f || exemptUnderPar4Stk2Pkt2 f || f.otherStatuteOverridesPar6Stk3

/-! ### Pure Lean 4 Kernel Theorems (Zero `native_decide`) -/

/-- C1 proof: Under § 4, stk. 3, 2. pkt., regional/municipal council members MAY participate
    in decisions on member remuneration regardless of personal economic interest under § 3. -/
theorem municipal_remuneration_decision_permits_participation (f : CaseFacts)
    (hbody : f.body = .regionsraadOrKommunalbestyrelse)
    (hrem : f.isMemberRemunerationDecision = true) :
    mayParticipate f = true := by
  simp [mayParticipate, exemptUnderPar4, exemptUnderPar4Stk3Pkt2, hbody, hrem]

/-- H5 proof: Under § 4, stk. 2, 2. pkt., losing quorum ALONE is NOT enough to override § 3
    if the case CAN be postponed without substantial harm. -/
theorem quorum_loss_without_urgency_still_barred (f : CaseFacts)
    (hinh : isInhabilUnderPar3 f = true)
    (hbody : f.body = .collegialOther)
    (hmem : f.isMemberOfCollegialBody = true)
    (hpost : f.cannotPostponeWithoutSubstantialHarm = false)
    (helec : f.isElectionOfMembersToOffice = false) :
    mayParticipate f = false := by
  simp [mayParticipate, exemptUnderPar4, exemptUnderPar4Stk1, exemptUnderPar4Stk2Pkt2,
        exemptUnderPar4Stk3Pkt1, exemptUnderPar4Stk3Pkt2, actsAsCollegialMember,
        BodyKind.isCollegial, hinh, hbody, hmem, hpost, helec]

/-- Under § 4, stk. 2, 2. pkt., losing quorum AND inability to postpone DOES permit participation. -/
theorem quorum_loss_with_urgency_permits_participation (f : CaseFacts)
    (hmem : actsAsCollegialMember f = true)
    (hquo : f.wouldLoseQuorum = true)
    (hurg : f.cannotPostponeWithoutSubstantialHarm = true) :
    mayParticipate f = true := by
  simp [mayParticipate, exemptUnderPar4, exemptUnderPar4Stk2Pkt2, hmem, hquo, hurg]

/-- N6 proof: Non-member administrative staff preparing a case for a municipal council
    still receive § 4, stk. 1 substitution necessity (not restricted by § 4, stk. 2). -/
theorem non_member_staff_for_council_gets_par4_stk1 (f : CaseFacts)
    (hmem : f.isMemberOfCollegialBody = false)
    (hnec : f.substitutionImpossibleOrSubstantialDifficulty = true) :
    mayParticipate f = true := by
  simp [mayParticipate, exemptUnderPar4, exemptUnderPar4Stk1, actsAsCollegialMember, hmem, hnec]

/-- Under § 3, stk. 2, absence of risk of improper influence precludes disqualification. -/
theorem de_minimis_precludes_inhabilitet (f : CaseFacts)
    (h : f.noRiskOfImproperInfluence = true) :
    isInhabilUnderPar3 f = false := by
  simp [isInhabilUnderPar3, h]

/-- Under § 2, stk. 2, Kapitel 2 applies to contract/private-law dispositions too. -/
theorem contract_disposition_covered_by_kapitel2 (f : CaseFacts)
    (h : f.matter = .contractOrPrivateDisposition) :
    kapitel2Applies f = true := by
  simp [kapitel2Applies, h]

/-- Under § 6, stk. 3, a non-collegial official without necessity or statutory override
    cannot decide their own disqualification. -/
theorem cannot_decide_own_recusal_normally (f : CaseFacts)
    (hbody : f.body = .nonCollegial)
    (hnec : f.substitutionImpossibleOrSubstantialDifficulty = false)
    (hstat : f.otherStatuteOverridesPar6Stk3 = false) :
    mayParticipateInOwnRecusalDecision f = false := by
  simp [mayParticipateInOwnRecusalDecision, exemptUnderPar4Stk1, exemptUnderPar4Stk2Pkt2,
        actsAsCollegialMember, BodyKind.isCollegial, hbody, hnec, hstat]

end DanishLaw.Rules.Inhabilitet
