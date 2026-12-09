/- Statutory Test Vectors for F6 Rules (Pure Lean 4 Kernel `by decide`).

   IMPORTANT TRANSPARENCY NOTE (from adversarial audit H6):
   These test vectors verify our Lean rule encoding against the verbatim Danish statutory
   text in `forvaltningsloven.xml` and `straffeloven.xml`. They are NOT a substitute for
   an independent lawyer-authored benchmark of published FOB / UfR court decisions, which
   remains a Phase 3 milestone.
-/
import DanishLaw.Rules.Inhabilitet
import DanishLaw.Rules.Straffeloven
import DanishLaw.Rules.Grundloven

namespace DanishLaw.Rules.Cases

open DanishLaw.Rules.Inhabilitet
open DanishLaw.Rules.Straffeloven
open DanishLaw.Rules.Grundloven

/-! ### Forvaltningsloven §§ 2–4 & § 6 Statutory Test Vectors -/

theorem vec_building_permit_sibling :
    let f : CaseFacts := { closeFamilyInterest := true }
    isInhabilUnderPar3 f = true ∧ mayParticipate f = false := by
  decide

theorem vec_municipal_council_member_no_substitute :
    let f : CaseFacts := {
      body := .regionsraadOrKommunalbestyrelse
      isMemberOfCollegialBody := true
      personalOrEconomicInterest := true
      substitutionImpossibleOrSubstantialDifficulty := true
      wouldLoseQuorum := false
    }
    isInhabilUnderPar3 f = true ∧ mayParticipate f = false := by
  decide

/-- N6 FIX: Non-member administrative staff preparing a case for a municipal council
    still receives § 4, stk. 1 substitution necessity (not restricted by § 4, stk. 2). -/
theorem vec_non_member_municipal_staff_gets_par4_stk1 :
    let f : CaseFacts := {
      body := .regionsraadOrKommunalbestyrelse
      isMemberOfCollegialBody := false
      personalOrEconomicInterest := true
      substitutionImpossibleOrSubstantialDifficulty := true
    }
    isInhabilUnderPar3 f = true ∧ mayParticipate f = true := by
  decide

/-- § 4, stk. 2, 2. pkt. (H5 fix): Losing quorum WITHOUT urgency does NOT override § 3. -/
theorem vec_quorum_loss_can_postpone_barred :
    let f : CaseFacts := {
      body := .collegialOther
      isMemberOfCollegialBody := true
      personalOrEconomicInterest := true
      wouldLoseQuorum := true
      cannotPostponeWithoutSubstantialHarm := false
    }
    isInhabilUnderPar3 f = true ∧ mayParticipate f = false := by
  decide

/-- § 4, stk. 2, 2. pkt.: Losing quorum AND cannot postpone without substantial harm
    DOES allow participation. -/
theorem vec_quorum_loss_urgent_permitted :
    let f : CaseFacts := {
      body := .collegialOther
      isMemberOfCollegialBody := true
      personalOrEconomicInterest := true
      wouldLoseQuorum := true
      cannotPostponeWithoutSubstantialHarm := true
    }
    isInhabilUnderPar3 f = true ∧ mayParticipate f = true := by
  decide

/-- § 4, stk. 3, 1. pkt.: Collegial body member in election of members to office/hverv. -/
theorem vec_collegial_committee_election :
    let f : CaseFacts := {
      body := .collegialOther
      isMemberOfCollegialBody := true
      personalOrEconomicInterest := true
      isElectionOfMembersToOffice := true
    }
    isInhabilUnderPar3 f = true ∧ mayParticipate f = true := by
  decide

/-- § 4, stk. 3, 2. pkt. (C1 FIX): Regionsråd / kommunalbestyrelse decision on member
    remuneration (*vederlag m.v.*) is EXEMPT from § 3 -> members MAY participate. -/
theorem vec_municipal_remuneration_permitted :
    let f : CaseFacts := {
      body := .regionsraadOrKommunalbestyrelse
      isMemberOfCollegialBody := true
      personalOrEconomicInterest := true
      isElectionOfMembersToOffice := false
      isMemberRemunerationDecision := true
    }
    mayParticipate f = true := by
  decide

theorem vec_other_collegial_remuneration_still_barred :
    let f : CaseFacts := {
      body := .collegialOther
      isMemberOfCollegialBody := true
      personalOrEconomicInterest := true
      isMemberRemunerationDecision := true
    }
    mayParticipate f = false := by
  decide

theorem vec_de_minimis_precludes_inhabilitet :
    let f : CaseFacts := {
      personalOrEconomicInterest := true
      noRiskOfImproperInfluence := true
    }
    isInhabilUnderPar3 f = false ∧ mayParticipate f = true := by
  decide

theorem vec_non_collegial_necessity :
    let f : CaseFacts := {
      body := .nonCollegial
      companyOrOrgRole := true
      substitutionImpossibleOrSubstantialDifficulty := true
    }
    isInhabilUnderPar3 f = true ∧ mayParticipate f = true := by
  decide

theorem vec_par6_notify_and_self_recusal :
    let f : CaseFacts := {
      awareOfPar3Stk1Circumstance := true
      manifestlyInsignificant := false
    }
    mustNotifyOfDisqualification f = true ∧ mayParticipateInOwnRecusalDecision f = false := by
  decide

/-! ### Straffeloven § 15 & §§ 93–93 b Statutory Test Vectors -/

theorem vec_par15_age_boundary :
    meetsCriminalAgeRequirement 14 = false ∧ meetsCriminalAgeRequirement 15 = true := by
  decide

theorem vec_par93_stk1_including_life_and_half_years :
    limitationForOffence { maxPenalty := .fine } = .years 2 ∧
    limitationForOffence { maxPenalty := .fixedMonths 12 } = .years 2 ∧
    limitationForOffence { maxPenalty := .fixedMonths 18 } = .years 5 ∧
    limitationForOffence { maxPenalty := .fixedMonths 48 } = .years 5 ∧
    limitationForOffence { maxPenalty := .fixedMonths 72 } = .years 10 ∧
    limitationForOffence { maxPenalty := .fixedMonths 192 } = .years 15 ∧
    limitationForOffence { maxPenalty := .life } = .noLimitation := by
  decide

theorem vec_par93_stk2_stk3_floors :
    limitationForOffence { maxPenalty := .fixedMonths 12, isTaxCustomsLevySubsidyWithGain := true } = .years 5 ∧
    limitationForOffence { maxPenalty := .fixedMonths 12, isPar290b := true } = .years 10 := by
  decide

/-- § 93, stk. 4 (N2 FIX): Empty offence list returns `none`; multi-offence stk. 1–3 harmonizes
    to longest stk. 1–3 period; § 93 b imprescriptibility does NOT leak onto companion ordinary assault. -/
theorem vec_par93_stk4_harmonization_and_no_93b_leak :
    harmonizedStk1to3ForSingleAct [] = none ∧
    harmonizedStk1to3ForSingleAct [
      { maxPenalty := .fixedMonths 6 },
      { maxPenalty := .fixedMonths 72 }
    ] = some (.years 10) ∧
    let sexOffence : OffenceProfile := { maxPenalty := .fixedMonths 48, coveredByPar93bStk2Minor := true }
    let assault : OffenceProfile := { maxPenalty := .fixedMonths 36 }
    limitationForOffenceInSingleAct sexOffence [assault] = .noLimitation ∧
    limitationForOffenceInSingleAct assault [sexOffence] = .years 5 := by
  decide

theorem vec_par93a_and_93b_distinct :
    limitationForOffence { maxPenalty := .fixedMonths 24, coveredByTreatyPar93a := true } = .noLimitation ∧
    limitationForOffence { maxPenalty := .fixedMonths 24, coveredByKapitel13a := true } = .noLimitation ∧
    limitationForOffence { maxPenalty := .fixedMonths 24, coveredByPar93bStk2Minor := true } = .noLimitation := by
  decide

/-! ### Danmarks Riges Grundlov (1953) §§ 3, 42, 43, 70 & 73 Statutory & Landmark-Doctrine Vectors -/

/-- Grundloven § 42, stk. 1 & 6: 60 of 179 MPs (60*3 = 180 >= 179) within 3 weekdays may force
    a referendum on an ordinary bill, whereas 59 MPs (59*3 = 177 < 179) or a tax bill cannot. -/
theorem vec_grl_par42_referendum_thresholds :
    isValidReferendumRequestPar42
      { billCategory := .ordinaryBill, requestingMPs := 60, weekdaysSinceAdoption := 3, writtenAndSigned := true } = true ∧
    isValidReferendumRequestPar42
      { billCategory := .ordinaryBill, requestingMPs := 59, weekdaysSinceAdoption := 3, writtenAndSigned := true } = false ∧
    isValidReferendumRequestPar42
      { billCategory := .directOrIndirectTaxAct, requestingMPs := 60, weekdaysSinceAdoption := 1, writtenAndSigned := true } = false ∧
    isValidReferendumRequestPar42
      { billCategory := .foreignPolicyPar19Act, specialStatuteAuthorizesPar19 := true, requestingMPs := 60, weekdaysSinceAdoption := 2, writtenAndSigned := true } = true := by
  decide

/-- Grundloven § 42, stk. 5 (e.g. 1963 Jordlovene referendum vs. low-turnout rejection):
    Requires BOTH majority of cast votes AND >= 30% of all eligible voters voting No. -/
theorem vec_grl_par42_stk5_quorum :
    billRejectedAtReferendumPar42Stk5 { yesVotes := 800000, noVotes := 1200000, eligibleVoters := 3000000 } = true ∧
    billRejectedAtReferendumPar42Stk5 { yesVotes := 100000, noVotes := 800000, eligibleVoters := 3000000 } = false := by
  decide

/-- Grundloven § 43, § 70 & § 73 (incl. UfR 1999.841 H *Tvind* separation-of-powers / § 3 doctrine
    and § 73 full-compensation + judicial-review requirement). -/
theorem vec_grl_par3_par43_par70_par73 :
    constitutionalBearerPar3 .judicial = .courts ∧
    lawfulUnderPar43 .imposeAlterOrRepealTax false = false ∧
    lawfulUnderPar43 .imposeAlterOrRepealTax true = true ∧
    violatesPar70 { basedOnReligiousBeliefOrDescent := true, deprivesCivilOrPoliticalRights := true } = true ∧
    isLawfulExpropriationPar73
      { servesCommonGood := true, authorizedByStatute := true, fullCompensation := true, judicialReviewAvailable := true } = true ∧
    isLawfulExpropriationPar73
      { servesCommonGood := true, authorizedByStatute := true, fullCompensation := false, judicialReviewAvailable := true } = false ∧
    canDelayExpropriationUntilElectionPar73Stk2 60 179 3 = true := by
  decide

end DanishLaw.Rules.Cases
