/- Case-Law & Administrative Practice Oracle (Loop 3 of the Verification Flywheel).

   Concrete fact patterns grounded in Danish administrative practice
   (Forvaltningsloven §§ 3–4 / Folketingets Ombudsmand doctrine) and criminal law
   (Straffeloven § 15 & §§ 93–93 b). Every test case is verified directly in the
   pure Lean 4 kernel (`by decide`, zero `native_decide`).
-/
import DanishLaw.Rules.Inhabilitet
import DanishLaw.Rules.Straffeloven

namespace DanishLaw.Rules.Cases

open DanishLaw.Rules.Inhabilitet
open DanishLaw.Rules.Straffeloven

/-! ### Forvaltningsloven §§ 3–4 (Inhabilitet) Oracle -/

/-- Case 1 (§ 3, stk. 1, nr. 2 & stk. 3): Municipal caseworker reviewing a building
    permit for their sister is disqualified and barred from participating. -/
theorem case_building_permit_sibling :
    let r : CaseRelation := { closeFamilyInterest := true }
    isInhabil r = true ∧ mayParticipate r = false := by
  decide

/-- Case 2 (§ 4, stk. 2, 1. pkt.): A municipal council member (*kommunalbestyrelse*)
    with a direct economic interest is STILL barred even if no substitute can be called,
    provided the council retains quorum. -/
theorem case_municipal_council_no_substitute :
    let r : CaseRelation := {
      personalOrEconomicInterest := true
      substitutionImpossible := true
      isCollegialBodyMember := true
      collegialWouldLoseQuorum := false
    }
    isInhabil r = true ∧ mayParticipate r = false := by
  decide

/-- Case 3 (§ 4, stk. 2, 2. pkt.): Same collegial body, but excluding the member would
    cause the body to lose quorum (*beslutningsdygtighed*) -> participation permitted. -/
theorem case_municipal_council_quorum_loss :
    let r : CaseRelation := {
      personalOrEconomicInterest := true
      isCollegialBodyMember := true
      collegialWouldLoseQuorum := true
    }
    isInhabil r = true ∧ mayParticipate r = true := by
  decide

/-- Case 4 (§ 4, stk. 3, 1. pkt.): Member of a collegial body participating in an
    election of members to a public committee/office (*hverv*) is permitted even if nominated. -/
theorem case_collegial_committee_election :
    let r : CaseRelation := {
      personalOrEconomicInterest := true
      isCollegialBodyMember := true
      isCollegialElectionToOffice := true
      concernsRemuneration := false
    }
    isInhabil r = true ∧ mayParticipate r = true := by
  decide

/-- Case 5 (§ 4, stk. 3, 2. pkt.): The § 4, stk. 3 election exception does NOT apply
    when the collegial body decides remuneration (*vederlag*) for the office. -/
theorem case_collegial_remuneration_vote :
    let r : CaseRelation := {
      personalOrEconomicInterest := true
      isCollegialBodyMember := true
      isCollegialElectionToOffice := true
      concernsRemuneration := true
    }
    isInhabil r = true ∧ mayParticipate r = false := by
  decide

/-- Case 6 (§ 3, stk. 2): Resident caseworker administering a general municipal rate/tariff
    where personal impact is trivial/general -> de minimis prevents disqualification. -/
theorem case_general_tariff_de_minimis :
    let r : CaseRelation := {
      personalOrEconomicInterest := true
      deMinimis := true
    }
    isInhabil r = false ∧ mayParticipate r = true := by
  decide

/-- Case 7 (§ 4, stk. 1): Non-collegial specialist who cannot be replaced without
    substantial difficulty is disqualified under § 3, but allowed to act under § 4, stk. 1. -/
theorem case_sole_specialist_necessity :
    let r : CaseRelation := {
      companyOrOrgRole := true
      isCollegialBodyMember := false
      substitutionImpossible := true
    }
    isInhabil r = true ∧ mayParticipate r = true := by
  decide

/-! ### Straffeloven § 15 & §§ 93–93 b Oracle -/

/-- Case 8 (§ 15): 14-year-old cannot be punished; 15-year-old crosses criminal liability age. -/
theorem case_criminal_liability_boundary :
    isCriminallyLiable 14 = false ∧ isCriminallyLiable 15 = true := by
  decide

/-- Case 9 (§ 93, stk. 1, nr. 1–4): All four statutory limitation tiers. -/
theorem case_limitation_all_four_tiers :
    limitationPeriod 1 = .years 2 ∧
    limitationPeriod 4 = .years 5 ∧
    limitationPeriod 6 = .years 10 ∧
    limitationPeriod 16 = .years 15 := by
  decide

/-- Case 10 (§ 93 b, stk. 2): Covered sexual offences against minors under 18 never expire. -/
theorem case_sexual_offence_against_minor_no_expiry :
    limitationPeriod 4 false true = .noLimitation ∧
    limitationPeriod 12 false true = .noLimitation := by
  decide

/-- Case 11 (§ 93 a): International/treaty crimes covered by § 93 a never expire. -/
theorem case_international_crime_no_expiry :
    limitationPeriod 8 true false = .noLimitation := by
  decide

end DanishLaw.Rules.Cases
