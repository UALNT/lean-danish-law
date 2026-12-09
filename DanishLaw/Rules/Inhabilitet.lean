/- F6-style executable rule formalization:
   Forvaltningsloven (LBK nr. 433 af 22/04/2014), Kapitel 2 (§§ 3–4): Inhabilitet.

   Models statutory grounds for administrative disqualification (§ 3, stk. 1),
   the de minimis exception (§ 3, stk. 2), the participation bar (§ 3, stk. 3),
   and the substitution necessity exception (§ 4, stk. 1), together with
   machine-checked proofs of key legal invariants.
-/

namespace DanishLaw.Rules.Inhabilitet

/-- Facts describing an official's relationship to a pending administrative case
    (Forvaltningsloven §§ 3–4). -/
structure CaseRelation where
  /-- § 3, stk. 1, nr. 1: Particular personal or economic interest in the outcome,
      or represents someone with such an interest. -/
  personalOrEconomicInterest : Bool := false
  /-- § 3, stk. 1, nr. 2: Spouse, close relative, or household member has such interest. -/
  closeFamilyInterest : Bool := false
  /-- § 3, stk. 1, nr. 3: Participates in management of a private company/association
      with a particular interest in the outcome. -/
  companyOrOrgRole : Bool := false
  /-- § 3, stk. 1, nr. 4: Participated in the case at a lower instance (appeal/supervision). -/
  priorLowerInstanceRole : Bool := false
  /-- § 3, stk. 1, nr. 5: Other concrete circumstances capable of raising doubt
      about impartiality. -/
  otherDoubtOfImpartiality : Bool := false
  /-- § 3, stk. 2: Nature/strength of interest or case type poses no risk that
      the decision will be influenced by irrelevant considerations. -/
  deMinimis : Bool := false
  /-- § 4, stk. 1: Replacing the official is impossible or involves substantial
      difficulty or concern. -/
  substitutionImpossible : Bool := false
  deriving Repr, DecidableEq, BEq

/-- § 3, stk. 1, nr. 1–5: Whether any statutory ground of disqualification is triggered. -/
def hasDisqualificationGround (r : CaseRelation) : Bool :=
  r.personalOrEconomicInterest ||
  r.closeFamilyInterest ||
  r.companyOrOrgRole ||
  r.priorLowerInstanceRole ||
  r.otherDoubtOfImpartiality

/-- § 3, stk. 1–2: Whether the official is legally disqualified (*inhabil*). -/
def isInhabil (r : CaseRelation) : Bool :=
  hasDisqualificationGround r && !r.deMinimis

/-- § 3, stk. 3 & § 4, stk. 1: Whether the official may participate in deciding
    or preparing the case. -/
def mayParticipate (r : CaseRelation) : Bool :=
  !isInhabil r || r.substitutionImpossible

/-! ### Statutory Theorems -/

/-- Under § 3, stk. 1, nr. 1, a direct personal or economic interest causes
    disqualification unless excluded as de minimis under § 3, stk. 2. -/
theorem personal_interest_disqualifies (r : CaseRelation)
    (h1 : r.personalOrEconomicInterest = true)
    (h2 : r.deMinimis = false) :
    isInhabil r = true := by
  simp [isInhabil, hasDisqualificationGround, h1, h2]

/-- Under § 3, stk. 2, the de minimis exception overrides all § 3, stk. 1 grounds. -/
theorem de_minimis_prevents_inhabilitet (r : CaseRelation)
    (h : r.deMinimis = true) :
    isInhabil r = false := by
  simp [isInhabil, h]

/-- Under § 4, stk. 1, substitution impossibility overrides the participation bar. -/
theorem necessity_exception_permits_participation (r : CaseRelation)
    (h : r.substitutionImpossible = true) :
    mayParticipate r = true := by
  simp [mayParticipate, h]

/-- Under § 3, stk. 3, a disqualified official cannot participate absent § 4, stk. 1 necessity. -/
theorem inhabil_without_necessity_barred (r : CaseRelation)
    (h1 : isInhabil r = true)
    (h2 : r.substitutionImpossible = false) :
    mayParticipate r = false := by
  simp [mayParticipate, h1, h2]

/-- When no § 3, stk. 1 ground is present, the official is always eligible to participate. -/
theorem clean_official_may_participate (r : CaseRelation)
    (h : hasDisqualificationGround r = false) :
    mayParticipate r = true := by
  simp [mayParticipate, isInhabil, h]

end DanishLaw.Rules.Inhabilitet
