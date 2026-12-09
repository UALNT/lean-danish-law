/- Tax Policy Thesis Tester (Pure Lean 4 Kernel Evaluation + Meta-Theorems).

   Given a structured Danish tax-policy proposal (`TaxPolicyThesis`), checks:
   1. Danish Constitutional Constraints:
      - Grundloven § 43 (tax changes require an Act of Folketinget — not an executive order)
      - Grundloven § 3 / Tvind-dommen (U 1999.841 H — singular/ad hominem legislation risk)
      - Grundloven § 70 & ECHR Art. 14 + Protocol 1 Art. 1 (Inkorporeringsloven `lta:2022:138`)
   2. Binding EU Law Constraints:
      - TFEU Art. 107(1) & 108(3) (EU State Aid selectivity, €300k/3yr de minimis Reg. 2023/2831,
        GBER Reg. 651/2014, standstill notification obligation)
      - TFEU Arts. 18, 45, 49, 56, 63 (EU Fundamental Freedoms & nationality/establishment non-discrimination)
      - TFEU Art. 110 & WTO SCM (prohibited export / domestic-production tax subsidies)
      - EU Pillar Two Global Minimum Tax Directive 2022/2523 / Minimumsbeskatningsloven (`lta:2025:1089`)
      - EU VAT Directive 2006/112/EC (Art. 98 / Annex III rate constraints) / Momsloven (`lta:2024:209`)
      - EU Energy Taxation Directive 2003/96/EC (minimum excise floors)
   3. Danish Primary Tax Statutes Requiring Amendment (`lta:YYYY:NNN` IDs in our live corpus).

   TRANSPARENCY NOTE:
   EU treaties/directives and Grundloven (pre-2007 meta-only XML) are encoded here as structured
   doctrinal rules ahead of Phase 3 (Grundloven full text) and Phase 4 (CELEX XML anchoring).
   Output is a formal legal issue-spotter / constraint checker, not formal legal advice.
-/
import Lean.Data.Json

namespace DanishLaw.Policy

open Lean

inductive LegalInstrument where
  | actOfFolketing
  | executiveOrder
  | administrativePractice
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive TaxKind where
  | personalIncome
  | corporateIncome
  | capitalGains
  | vat
  | payrollAmBidrag
  | property
  | energyExcise
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive RecipientKind where
  | individuals
  | undertakings
  | both
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive TargetingCriterion where
  | universal
  | incomeBracket
  | ageGroup
  | sectorOrIndustry (name : String)
  | companySizeOrAge
  | geographicRegion (region : String)
  | namedTaxpayers
  | danishCitizenshipOnly
  | domesticEstablishmentOnly
  | protectedClass (trait : String)
  | exportOriented
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure TaxPolicyThesis where
  title : String
  instrument : LegalInstrument := .actOfFolketing
  taxKind : TaxKind
  /-- Proposed effective tax rate in basis points (e.g., 1500 = 15.00%, 1000 = 10.00%, 0 = 0%). -/
  targetRateBps : Nat
  recipient : RecipientKind
  targeting : List TargetingCriterion := [.universal]
  /-- Maximum tax benefit per undertaking over 3 rolling fiscal years in EUR (if capped).
      EU General De Minimis Regulation (EU) 2023/2831 ceiling is 300,000 EUR. -/
  maxBenefitPerUndertakingEur3Yr : Option Nat := none
  /-- Whether the measure is structured to meet EU GBER (Reg. 651/2014) conditions & caps. -/
  coveredByGBER : Bool := false
  /-- Whether pre-implementation notification to the European Commission (TFEU Art. 108(3)) is planned. -/
  notifiedToEUCommission : Bool := false
  /-- For corporate tax: whether MNE groups with ≥ €750M consolidated revenue can use the lower rate. -/
  appliesToLargeMNEsOver750mEur : Bool := true
  /-- For VAT: whether the good/service falls within EU VAT Directive 2006/112/EC Annex III. -/
  vatAnnexIIICategory : Bool := false
  /-- For energy excise: whether the rate stays at or above EU Directive 2003/96/EC minimum levels. -/
  meetsEUEnergyMinima : Bool := true
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive ConflictSeverity where
  | hardBlocker
  | requiresEUNotification
  | constitutionalRisk
  | advisoryWarning
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure PolicyConflict where
  code : String
  severity : ConflictSeverity
  authority : String
  citation : String
  corpusDocId : Option String := none
  summary : String
  mitigation : String
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive PolicyVerdict where
  | clearSubjectToStatuteAmendment
  | needsEUNotificationOrRedesign
  | blockedByConstitutionalOrEULaw
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure ThesisEvaluation where
  title : String
  verdict : PolicyVerdict
  conflicts : List PolicyConflict
  primaryDanishStatutesToAmend : List String
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

def involvesUndertakings : RecipientKind → Bool
  | .individuals => false
  | .undertakings => true
  | .both => true

def isSelectiveForStateAid : TargetingCriterion → Bool
  | .sectorOrIndustry _ => true
  | .companySizeOrAge => true
  | .geographicRegion _ => true
  | .namedTaxpayers => true
  | .exportOriented => true
  | _ => false

def isProtectedClass : TargetingCriterion → Bool
  | .protectedClass _ => true
  | _ => false

def isCitizenshipOrEstablishmentRestriction : TargetingCriterion → Bool
  | .danishCitizenshipOnly => true
  | .domesticEstablishmentOnly => true
  | _ => false

def isDeMinimisCompliant (t : TaxPolicyThesis) : Bool :=
  match t.maxBenefitPerUndertakingEur3Yr with
  | some cap => cap ≤ 300000
  | none => false

/-- Primary in-force Danish tax statutes (`lta:YYYY:NNN` in `data/corpus_statutes.jsonl`)
    that Folketinget would need to amend to enact this tax change. -/
def primaryStatutesForTaxKind : TaxKind → List String
  | .personalIncome => ["lta:2021:1284", "lta:2024:460", "lta:2025:1500", "lta:1922:149"]
  | .corporateIncome => ["lta:2026:984", "lta:2025:1089", "lta:2025:1500"]
  | .capitalGains => ["lta:2026:849", "lta:2021:1284", "lta:2026:984"]
  | .vat => ["lta:2024:209"]
  | .payrollAmBidrag => ["lta:2020:121", "lta:2024:460"]
  | .property => ["lta:2023:678"]
  | .energyExcise => ["lta:2025:1228"]

def isActOfFolketing : LegalInstrument → Bool
  | .actOfFolketing => true
  | _ => false

def isCorporateIncome : TaxKind → Bool
  | .corporateIncome => true
  | _ => false

def isBlockingConflict (c : PolicyConflict) : Bool :=
  match c.severity with
  | .hardBlocker => true
  | .constitutionalRisk => true
  | _ => false

def isNotificationConflict (c : PolicyConflict) : Bool :=
  match c.severity with
  | .requiresEUNotification => true
  | _ => false

def checkConflicts (t : TaxPolicyThesis) : List PolicyConflict :=
  let c1 : List PolicyConflict :=
    if !isActOfFolketing t.instrument then
      [{ code := "GRL_43_NO_STATUTE"
         severity := .hardBlocker
         authority := "Danmarks Riges Grundlov"
         citation := "Grundloven § 43 (skattelovgivningens legalitetsprincip)"
         corpusDocId := some "lta:1953:169"
         summary := "No tax may be imposed, altered, or abolished except by an Act of Folketinget; an executive order or administrative practice cannot lower tax rates without explicit statutory authority."
         mitigation := "Enact the tax change as a bill passed by Folketinget amending the relevant tax statute." }]
    else []

  let c2 : List PolicyConflict :=
    if t.targeting.any (· == .namedTaxpayers) then
      [{ code := "GRL_3_TVIND_SINGULAR_LAW"
         severity := .constitutionalRisk
         authority := "Danmarks Riges Grundlov / Højesteret"
         citation := "Grundloven § 3 & Tvind-dommen (U 1999.841 H)"
         corpusDocId := some "lta:1953:169"
         summary := "Singular legislation targeting named individual taxpayers or companies risks breaching the separation of powers (Grundloven § 3) and constitutes individual State Aid if directed at undertakings."
         mitigation := "Replace named recipients with general, objective, non-arbitrary statutory criteria." }]
    else []

  let c3 : List PolicyConflict :=
    if t.targeting.any isProtectedClass then
      [{ code := "ECHR_14_PROTECTED_CLASS"
         severity := .hardBlocker
         authority := "Grundloven & European Convention on Human Rights"
         citation := "Grundloven § 70; ECHR Art. 14 + Protocol 1 Art. 1 (Inkorporeringsloven)"
         corpusDocId := some "lta:2022:138"
         summary := "Differential taxation based on protected traits (ethnicity, religion, sex, political opinion) violates ECHR Art. 14 read with Protocol 1 Art. 1 and Danish non-discrimination principles."
         mitigation := "Remove protected-class criteria and target via neutral economic or social indicators." }]
    else []

  let c4 : List PolicyConflict :=
    if t.targeting.any isCitizenshipOrEstablishmentRestriction then
      [{ code := "TFEU_FREEDOMS_DISCRIMINATION"
         severity := .hardBlocker
         authority := "EU Primary Law (TFEU)"
         citation := "TFEU Arts. 18, 45, 49, 56, 63 (Fundamental Freedoms & Non-Discrimination)"
         corpusDocId := none
         summary := "Restricting a Danish tax reduction to Danish citizens or domestically established firms discriminates against EU/EEA workers, branches, and capital."
         mitigation := "Extend eligibility identically to comparable EU/EEA nationals, cross-border workers, and permanent establishments." }]
    else []

  let c5 : List PolicyConflict :=
    if t.targeting.any (· == .exportOriented) && involvesUndertakings t.recipient then
      [{ code := "TFEU_107_EXPORT_SUBSIDY"
         severity := .hardBlocker
         authority := "EU Primary Law & WTO Law"
         citation := "TFEU Arts. 107(1) & 110; WTO SCM Agreement Art. 3.1(a)"
         corpusDocId := none
         summary := "Tax reductions contingent on export performance or domestic-over-imported content are prohibited export subsidies under EU State Aid and WTO rules (not eligible for GBER or de minimis)."
         mitigation := "Remove export/domestic-content contingency; design as a neutral domestic tax measure." }]
    else []

  let c6 : List PolicyConflict :=
    let selective := t.targeting.any isSelectiveForStateAid
    let exportOnly := t.targeting.any (· == .exportOriented)
    if involvesUndertakings t.recipient && selective && !exportOnly && !isDeMinimisCompliant t && !t.coveredByGBER then
      if t.notifiedToEUCommission then
        [{ code := "TFEU_108_3_STANDSTILL"
           severity := .requiresEUNotification
           authority := "EU State Aid Law"
           citation := "TFEU Art. 107(1) & Art. 108(3) (Standstill Obligation)"
           corpusDocId := none
           summary := "Selective tax reduction for undertakings constitutes State Aid; cannot take legal effect until formally approved by the European Commission."
           mitigation := "Maintain standstill until Commission decision, or cap within de minimis (€300k/3yr, Reg. 2023/2831) or GBER (Reg. 651/2014)." }]
      else
        [{ code := "TFEU_107_UNNOTIFIED_STATE_AID"
           severity := .hardBlocker
           authority := "EU State Aid Law"
           citation := "TFEU Art. 107(1) & Art. 108(3); Reg. (EU) 2023/2831; Reg. (EU) 651/2014"
           corpusDocId := none
           summary := "Selective tax reduction for undertakings above €300,000/3yr and outside GBER is unlawful unnotified State Aid; beneficiaries face mandatory clawback with interest."
           mitigation := "Either (a) cap benefit at ≤ €300,000 per undertaking over 3 years (de minimis), (b) fit inside GBER (e.g. Art. 22 startup aid or R&D/green aid), (c) make the tax cut general/non-selective, or (d) notify the European Commission before entry into force." }]
    else []

  let c7 : List PolicyConflict :=
    if isCorporateIncome t.taxKind && t.targetRateBps < 1500 && t.appliesToLargeMNEsOver750mEur then
      [{ code := "EU_PILLAR_TWO_15PCT_FLOOR"
         severity := .hardBlocker
         authority := "EU Pillar Two Directive & Danish Minimumsbeskatningsloven"
         citation := "Council Directive (EU) 2022/2523; Minimumsbeskatningsloven (LBK 1089/2025)"
         corpusDocId := some "lta:2025:1089"
         summary := "Lowering effective corporate tax below 15% for multinational groups with consolidated revenue ≥ €750M triggers top-up tax under Pillar Two (transferring the foregone revenue to QDMTT/IIR/UTPR)."
         mitigation := "Keep effective rate ≥ 15% for in-scope MNEs, or restrict relief via Pillar Two-compliant Qualified Refundable Tax Credits (QRTC) / SME-only scope (subject to State Aid rules)." }]
    else []

  let c8 : List PolicyConflict :=
    if t.taxKind == .vat && t.targetRateBps < 1500 then
      if t.targetRateBps < 500 && !t.vatAnnexIIICategory then
        [{ code := "EU_VAT_DIRECTIVE_RATE_FLOOR"
           severity := .hardBlocker
           authority := "EU VAT Directive & Danish Momsloven"
           citation := "Council Directive 2006/112/EC Arts. 96–99 & Annex III; Momsloven"
           corpusDocId := some "lta:2024:209"
           summary := "EU VAT Directive prohibits unilateral 0% or super-reduced (<5%) VAT rates outside narrow Annex III categories (standard rate must be ≥ 15%)."
           mitigation := "Verify Annex III eligibility (e.g., food, books, pharmaceuticals) and maintain ≥ 5% (or Annex III super-reduced categories where permitted); note Denmark currently uses a single 25% standard rate." }]
      else if !t.vatAnnexIIICategory then
        [{ code := "EU_VAT_NON_ANNEX_III"
           severity := .hardBlocker
           authority := "EU VAT Directive & Danish Momsloven"
           citation := "Council Directive 2006/112/EC Art. 98 & Annex III; Momsloven"
           corpusDocId := some "lta:2024:209"
           summary := "Reduced VAT rates (<15%) may only apply to goods and services listed in Annex III of the EU VAT Directive."
           mitigation := "Confirm the target category is listed in Annex III, or use a direct subsidy / income-tax measure instead of VAT." }]
      else
        [{ code := "DK_UNIFORM_VAT_DESIGN_NOTE"
           severity := .advisoryWarning
           authority := "Danish Momsloven"
           citation := "Momsloven § 33 (uniform 25% standard rate)"
           corpusDocId := some "lta:2024:209"
           summary := "Permitted under EU Annex III (subject to Directive 2022/542 caps), but introduces differentiated VAT tiers into Denmark's uniform 25% Momsloven system."
           mitigation := "Amend Momsloven § 33 and administrative reporting rules in Skatteforvaltningsloven." }]
    else []

  let c9 : List PolicyConflict :=
    if t.taxKind == .energyExcise && !t.meetsEUEnergyMinima then
      [{ code := "EU_ENERGY_TAX_MINIMUM"
         severity := .hardBlocker
         authority := "EU Energy Taxation Directive"
         citation := "Council Directive 2003/96/EC (Minimum Excise Duty Levels)"
         corpusDocId := none
         summary := "Cannot lower energy/electricity/fuel excise duties below EU Directive 2003/96/EC minimum levels without an explicit EU Council derogation (Art. 19)."
         mitigation := "Keep rate at or above Directive 2003/96/EC minimum floor or apply for an Art. 19 derogation." }]
    else []

  let c10 : List PolicyConflict :=
    if t.targeting.any (· == .ageGroup) then
      [{ code := "ECHR_14_AGE_PROPORTIONALITY"
         severity := .advisoryWarning
         authority := "ECHR Art. 14 & Danish General Equality Principle"
         citation := "ECHR Art. 14 + Protocol 1 Art. 1; Inkorporeringsloven"
         corpusDocId := some "lta:2022:138"
         summary := "Age-targeted tax relief is generally permissible under Denmark's wide fiscal margin of appreciation, PROVIDED the preparatory works (forarbejder) document a legitimate objective and proportionate means."
         mitigation := "Document objective labour-market/social rationale in lovforslagets bemærkninger; avoid arbitrary cliff effects." }]
    else []

  c1 ++ c2 ++ c3 ++ c4 ++ c5 ++ c6 ++ c7 ++ c8 ++ c9 ++ c10

def evaluateThesis (t : TaxPolicyThesis) : ThesisEvaluation :=
  let cs := checkConflicts t
  let hasHard := cs.any isBlockingConflict
  let hasNotif := cs.any isNotificationConflict
  let verdict :=
    if hasHard then .blockedByConstitutionalOrEULaw
    else if hasNotif then .needsEUNotificationOrRedesign
    else .clearSubjectToStatuteAmendment
  { title := t.title
    verdict := verdict
    conflicts := cs
    primaryDanishStatutesToAmend := primaryStatutesForTaxKind t.taxKind }

/-! ### Pure Lean 4 Kernel Meta-Theorems (Zero `native_decide`) -/

private theorem verdict_blocked_of_any_blocking (t : TaxPolicyThesis)
    (h : (checkConflicts t).any isBlockingConflict = true) :
    (evaluateThesis t).verdict = .blockedByConstitutionalOrEULaw := by
  simp [evaluateThesis, h]

/-- Grundloven § 43: Changing taxes by executive order ALWAYS triggers a hard blocker. -/
theorem exec_order_always_blocked_by_grundloven_43 (t : TaxPolicyThesis)
    (h : t.instrument = .executiveOrder) :
    (evaluateThesis t).verdict = .blockedByConstitutionalOrEULaw ∧
    (checkConflicts t).any (·.code == "GRL_43_NO_STATUTE") = true := by
  have hblk : (checkConflicts t).any isBlockingConflict = true := by
    simp [checkConflicts, isActOfFolketing, isBlockingConflict, h]
  have hcode : (checkConflicts t).any (·.code == "GRL_43_NO_STATUTE") = true := by
    simp [checkConflicts, isActOfFolketing, h]
  exact ⟨verdict_blocked_of_any_blocking t hblk, hcode⟩

/-- EU Pillar Two: Any corporate tax cut below 15% (1500 bps) open to large MNEs (≥ €750M)
    ALWAYS triggers the Minimumsbeskatningsloven / EU Pillar Two hard blocker. -/
theorem below_15pct_large_mne_always_blocked (t : TaxPolicyThesis)
    (hk : t.taxKind = .corporateIncome)
    (hr : t.targetRateBps < 1500)
    (hm : t.appliesToLargeMNEsOver750mEur = true) :
    (evaluateThesis t).verdict = .blockedByConstitutionalOrEULaw ∧
    (checkConflicts t).any (·.code == "EU_PILLAR_TWO_15PCT_FLOOR") = true := by
  have hblk : (checkConflicts t).any isBlockingConflict = true := by
    simp [checkConflicts, isCorporateIncome, isBlockingConflict, hk, hr, hm]
  have hcode : (checkConflicts t).any (·.code == "EU_PILLAR_TWO_15PCT_FLOOR") = true := by
    simp [checkConflicts, isCorporateIncome, hk, hr, hm]
  exact ⟨verdict_blocked_of_any_blocking t hblk, hcode⟩

/-- TFEU Freedoms: Restricting a tax cut to Danish citizens ALWAYS triggers a hard blocker. -/
theorem danish_citizenship_only_always_blocked (t : TaxPolicyThesis)
    (h : .danishCitizenshipOnly ∈ t.targeting) :
    (evaluateThesis t).verdict = .blockedByConstitutionalOrEULaw ∧
    (checkConflicts t).any (·.code == "TFEU_FREEDOMS_DISCRIMINATION") = true := by
  have hany : t.targeting.any isCitizenshipOrEstablishmentRestriction = true := by
    rw [List.any_eq_true]
    exact ⟨.danishCitizenshipOnly, h, rfl⟩
  have hblk : (checkConflicts t).any isBlockingConflict = true := by
    simp [checkConflicts, isBlockingConflict, hany]
  have hcode : (checkConflicts t).any (·.code == "TFEU_FREEDOMS_DISCRIMINATION") = true := by
    simp [checkConflicts, hany]
  exact ⟨verdict_blocked_of_any_blocking t hblk, hcode⟩

/-- Grundloven § 3 / Tvind: Targeting named taxpayers ALWAYS triggers a constitutional risk. -/
theorem named_taxpayers_always_flags_tvind (t : TaxPolicyThesis)
    (h : .namedTaxpayers ∈ t.targeting) :
    (evaluateThesis t).verdict = .blockedByConstitutionalOrEULaw ∧
    (checkConflicts t).any (·.code == "GRL_3_TVIND_SINGULAR_LAW") = true := by
  have hany : t.targeting.any (· == .namedTaxpayers) = true := by
    rw [List.any_eq_true]
    exact ⟨.namedTaxpayers, h, by decide⟩
  have hblk : (checkConflicts t).any isBlockingConflict = true := by
    simp [checkConflicts, isBlockingConflict, hany]
  have hcode : (checkConflicts t).any (·.code == "GRL_3_TVIND_SINGULAR_LAW") = true := by
    simp [checkConflicts, hany]
  exact ⟨verdict_blocked_of_any_blocking t hblk, hcode⟩

/-- EU State Aid safe harbor: A general personal income tax cut enacted by Folketinget
    for all taxpayers by income bracket clears all constitutional and EU blockers. -/
theorem general_income_bracket_cut_is_clear :
    let t : TaxPolicyThesis := {
      title := "Lower top personal income tax bracket to 10%"
      instrument := .actOfFolketing
      taxKind := .personalIncome
      targetRateBps := 1000
      recipient := .individuals
      targeting := [.incomeBracket]
    }
    (evaluateThesis t).verdict = .clearSubjectToStatuteAmendment ∧
    (evaluateThesis t).conflicts = [] := by
  decide

/-- Concrete example: Cutting corporate tax to 10% for green-tech startups (uncapped, unnotified,
    available to large MNEs) triggers BOTH EU State Aid (TFEU Art. 107) AND Pillar Two (15% floor). -/
theorem green_startup_10pct_uncapped_triggers_state_aid_and_pillar_two :
    let t : TaxPolicyThesis := {
      title := "10% corporate tax for green-tech firms"
      instrument := .actOfFolketing
      taxKind := .corporateIncome
      targetRateBps := 1000
      recipient := .undertakings
      targeting := [.sectorOrIndustry "green-tech"]
      maxBenefitPerUndertakingEur3Yr := none
      coveredByGBER := false
      notifiedToEUCommission := false
      appliesToLargeMNEsOver750mEur := true
    }
    (evaluateThesis t).verdict = .blockedByConstitutionalOrEULaw ∧
    (evaluateThesis t).conflicts.map (·.code) =
      ["TFEU_107_UNNOTIFIED_STATE_AID", "EU_PILLAR_TWO_15PCT_FLOOR"] := by
  decide

/-- Concrete example: Same 10% corporate tax cut redesigned as SME-only (excludes ≥€750M MNEs)
    and capped at €300,000 over 3 years (de minimis Reg. 2023/2831) clears EU blockers! -/
theorem green_startup_10pct_deminimis_sme_is_clear :
    let t : TaxPolicyThesis := {
      title := "10% corporate tax for SMEs capped at €300k/3yr de minimis"
      instrument := .actOfFolketing
      taxKind := .corporateIncome
      targetRateBps := 1000
      recipient := .undertakings
      targeting := [.sectorOrIndustry "green-tech", .companySizeOrAge]
      maxBenefitPerUndertakingEur3Yr := some 300000
      coveredByGBER := false
      notifiedToEUCommission := false
      appliesToLargeMNEsOver750mEur := false
    }
    (evaluateThesis t).verdict = .clearSubjectToStatuteAmendment ∧
    (evaluateThesis t).conflicts = [] := by
  decide

end DanishLaw.Policy
