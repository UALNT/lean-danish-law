/- F6-style executable rule formalization:
   Forvaltningsloven (LBK nr. 433 af 22/04/2014), Kapitel 2 (§§ 3–4): Inhabilitet.

   Pinned via `SourceAnchor` SHA-256 hashes to official Retsinformation.dk LexDania XML
   so CI detects statutory drift automatically. Models:
   - § 3, stk. 1, nr. 1–5 (disqualification grounds)
   - § 3, stk. 2 (de minimis exception — "dog ikke")
   - § 3, stk. 3 (participation bar)
   - § 4, stk. 1 (substitution necessity exception — "gælder ikke")
   - § 4, stk. 2 (collegial body rule + quorum / major-concern exception — "dog ikke")
   - § 4, stk. 3 (collegial body elections to offices, excluding remuneration — "uanset", "gælder ikke")
-/
import DanishLaw.Model

namespace DanishLaw.Rules.Inhabilitet

open DanishLaw

/-- Cryptographic provenance anchors verified against official LexDania XML by `tools/verify_grounding.py`. -/
def sourceAnchors : List SourceAnchor := [
  { actSlug := "lta_2014_433"
    accessionNumber := "A20140043329"
    paragraf := "3"
    xmlSha256 := "b9135e73bc82b5f6313914dcf6df28073d0577cc9b2da8f87575305d9a3566f7" },
  { actSlug := "lta_2014_433"
    accessionNumber := "A20140043329"
    paragraf := "4"
    xmlSha256 := "5b123f070ce60ea6c79bbdf6295f370854b833b7257909edd5f4bfea29e293db" }
]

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
  /-- § 4, stk. 2: Official is a member of a collegial body (*kollegial forvaltningsmyndighed*,
      e.g. a municipal council / *kommunalbestyrelse*). -/
  isCollegialBodyMember : Bool := false
  /-- § 4, stk. 2, 2. pkt.: Without this member, the collegial body would lose quorum
      (*beslutningsdygtighed*) or substantial concern weighs against exclusion. -/
  collegialWouldLoseQuorum : Bool := false
  /-- § 4, stk. 3, 1. pkt.: Case is a collegial body election of members to public offices/hverv. -/
  isCollegialElectionToOffice : Bool := false
  /-- § 4, stk. 3, 2. pkt.: Decision concerns remuneration (*vederlag*) for the office. -/
  concernsRemuneration : Bool := false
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

/-- § 4, stk. 1–3: Whether a statutory override permits an otherwise *inhabil* official
    to participate anyway.
    - § 4, stk. 3: Collegial election to office (not remuneration) overrides § 3.
    - § 4, stk. 2: For collegial bodies, inability to call a substitute does NOT override § 3
      unless the body would lose quorum (or substantial concern applies).
    - § 4, stk. 1: For non-collegial officials, substitution impossibility overrides § 3. -/
def hasParticipationOverride (r : CaseRelation) : Bool :=
  if r.isCollegialBodyMember then
    (r.isCollegialElectionToOffice && !r.concernsRemuneration) ||
    r.collegialWouldLoseQuorum
  else
    r.substitutionImpossible

/-- § 3, stk. 3 & § 4, stk. 1–3: Whether the official may participate in deciding
    or preparing the case. -/
def mayParticipate (r : CaseRelation) : Bool :=
  !isInhabil r || hasParticipationOverride r

/-! ### Statutory Theorems (100% Lean 4 Kernel-Checked, Zero `native_decide`) -/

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

/-- Under § 4, stk. 1, substitution impossibility overrides § 3 for non-collegial officials. -/
theorem non_collegial_necessity_permits_participation (r : CaseRelation)
    (hcol : r.isCollegialBodyMember = false)
    (hnec : r.substitutionImpossible = true) :
    mayParticipate r = true := by
  simp [mayParticipate, hasParticipationOverride, hcol, hnec]

/-- Under § 4, stk. 2, 1. pkt., a disqualified member of a collegial body (e.g. municipal council)
    is STILL barred even if no substitute can be called, as long as quorum holds and it is not
    a § 4, stk. 3 office election. -/
theorem collegial_member_barred_despite_no_substitute (r : CaseRelation)
    (hinh : isInhabil r = true)
    (hcol : r.isCollegialBodyMember = true)
    (hquo : r.collegialWouldLoseQuorum = false)
    (helec : r.isCollegialElectionToOffice = false) :
    mayParticipate r = false := by
  simp [mayParticipate, hasParticipationOverride, hinh, hcol, hquo, helec]

/-- Under § 4, stk. 3, 2. pkt., the collegial election exception does NOT apply when
    deciding remuneration (*vederlag*). -/
theorem collegial_remuneration_not_exempted (r : CaseRelation)
    (hinh : isInhabil r = true)
    (hcol : r.isCollegialBodyMember = true)
    (hquo : r.collegialWouldLoseQuorum = false)
    (hrem : r.concernsRemuneration = true) :
    mayParticipate r = false := by
  simp [mayParticipate, hasParticipationOverride, hinh, hcol, hquo, hrem]

/-- When no § 3, stk. 1 ground is present, the official is always eligible to participate. -/
theorem clean_official_may_participate (r : CaseRelation)
    (h : hasDisqualificationGround r = false) :
    mayParticipate r = true := by
  simp [mayParticipate, isInhabil, h]

end DanishLaw.Rules.Inhabilitet
