/- F6 executable rule formalization:
   Speditør-repræsentation & Toldhæftelse (Customs Representation, Liability & Trade Compliance).

   Covers ALL 14 legal corners for Danish freight forwarders / customs brokers:
     1. Direct vs. Indirect representation & undeclared/unauthorized trap (EUTK art. 18(1), 19(1)-(3))
     2. EU establishment requirement & Art. 170(3) exceptions + AEOC cross-border right (EUTK art. 18(2)-(3), 170(2)-(3))
     3. Customs debt & solidary liability — import, export, no-drawback, non-compliance, knowing false data,
        and Berel non-release of co-debtor (EUTK art. 77(3)-(4), 78(3), 79(3), 81(3)-(4), 82(3), 84; C-78/10)
     4. Information & document accuracy obligations even under direct representation (EUTK art. 15(1)-(2))
     5. Danish pre-declaration carrier & temporary storage liability, 10-day demand & 550 DKK fee
        (Toldloven lta:2022:29 §§ 30a, 39, 81; BEK 593/2026 §§ 19, 23, 30)
     6. Import VAT vs. Fiscal VAT Representative separation & solidary VAT liability (Momsloven §§ 46(6),(8), 47(2))
     7. Forwarder customs credit, comprehensive guarantee & T1 transit principal exposure (Toldloven §§ 30-38; BEK § 5(3))
     8. Special procedures: EIDR authorization (EUTK art. 182), EU exporter definition (DF 2015/2446 art. 1(19)), ENS/ICS2 (art. 127)
     9. CBAM 2026 definitive period: indirect rep mandatory CBAM declarant for non-EU importers (EU 2023/956 art. 5, 17)
    10. Criminal liability (Toldloven §§ 73-79) & civil recourse / NSAB 2015 contractual indemnity
    11. Sub-agent / under-representation substitution trap (EUTK art. 19(1) + Danish agency law)
    12. Post-clearance recovery & retention windows: 3 yr normal vs. 10 yr criminal (EUTK art. 51, 103(1)-(2))
    13. Low-value e-commerce ≤ €150 (H7): IOSS validation vs. Courier Special Arrangements VAT liability (DF art. 143a)
    14. EUDR deforestation DDS check (EU 2023/1115 art. 6, 26) & Dual-Use (2021/821) / EU Sanctions (833/2014) strict bar

   Provenance anchors bind directly to live Retsinformation.dk XML for Toldloven (`lta:2022:29`)
   verified fail-closed by `tools/verify_grounding.py --live`. Pure Lean 4 kernel proofs only (zero `native_decide`).
-/
import Lean.Data.Json
import DanishLaw.Model

namespace DanishLaw.Rules.Told

open Lean
open DanishLaw

/-- Fail-closed provenance anchors bound to official Retsinformation.dk LexDania XML (`lta:2022:29`). -/
def sourceAnchors : List SourceAnchor := [
  { ruleModule := "DanishLaw.Rules.Told"
    docId := "lta:2022:29"
    eli := "https://www.retsinformation.dk/eli/lta/2022/29"
    accessionNumber := "A20220002929"
    paragraf := "30a"
    rawXmlSha256 := "a2e94c46ea271c089beeb43b2e45382fb39101c561581733418e75615a671d2f"
    expectedAmendmentsCount := 4
    claimedCues := [] },
  { ruleModule := "DanishLaw.Rules.Told"
    docId := "lta:2022:29"
    eli := "https://www.retsinformation.dk/eli/lta/2022/29"
    accessionNumber := "A20220002929"
    paragraf := "39"
    rawXmlSha256 := "e2da3658779a449a54f8abfda5d3ce361aa878fc1a8d153e81176202a8ad0171"
    expectedAmendmentsCount := 4
    claimedCues := [] },
  { ruleModule := "DanishLaw.Rules.Told"
    docId := "lta:2022:29"
    eli := "https://www.retsinformation.dk/eli/lta/2022/29"
    accessionNumber := "A20220002929"
    paragraf := "81"
    rawXmlSha256 := "0192960a4b890f7465085d41199730f4d95986584b8c59d70864afa53fce4307"
    expectedAmendmentsCount := 4
    claimedCues := [
      { stk := 1, cue := "medmindre", leanDef := "lateDeclarationPenaltyPar81" }
    ] }
]

inductive RepMode where
  | direct
  | indirect
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive ProcedureKind where
  | importFreeCirculation
  | exportProcedure
  | transitT1
  | temporaryAdmission
  | occasionalDeclaration
  | inwardProcessingNoDrawback
  | customsWarehouse
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive HandlingPhase where
  | preDeclarationCarrier
  | temporaryStorageFacility
  | declared
  | postRelease
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive EffectiveRepStatus where
  | validDirect
  | validIndirect
  | deemedOwnNameOwnAccount
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive LiabilityOutcome where
  | clientSoleCustomsDebtor
  | solidaryForwarderAndClient
  | forwarderSoleCustomsDebtor
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive RiskSeverity where
  | hardBlocker
  | solidaryExposure
  | complianceRequirement
  | advisoryWarning
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure CustomsFinding where
  corner : Nat
  code : String
  severity : RiskSeverity
  citation : String
  summary : String
  mitigation : String
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure CustomsRepScenario where
  description : String := "Customs representation check"
  intendedMode : RepMode := .direct
  declaredRepInSubmission : Bool := true
  hasValidPowerOfAttorney : Bool := true
  isSubAgent : Bool := false
  masterPoaAllowsSubstitution : Bool := false
  clientEstablishedInEU : Bool := true
  forwarderEstablishedInEU : Bool := true
  forwarderHasAEOC : Bool := false
  operatingInOtherMemberState : Bool := false
  procedure : ProcedureKind := .importFreeCirculation
  phase : HandlingPhase := .declared
  incorrectDataProvided : Bool := false
  forwarderKnewOrShouldHaveKnown : Bool := false
  nonComplianceEvent : Bool := false
  coDebtorGrantedRemission : Bool := false
  lateDeclaration : Bool := false
  grossNegligenceOrIntent : Bool := false
  nonEUCountryHasMutualAssistance : Bool := false
  clientHasDanishVatRegistration : Bool := true
  forwarderActsAsFiscalVatRep : Bool := false
  usesForwarderCustomsCreditOrGuarantee : Bool := false
  isT1TransitPrincipal : Bool := false
  usesForwarderEIDRAuthorization : Bool := false
  listedAsCustomsExporterForNonEUClient : Bool := false
  cbamCoveredGoods : Bool := false
  forwarderIsAuthorizedCBAMDeclarant : Bool := false
  ecommerceLowValueUnder150Eur : Bool := false
  hasValidIOSSNumber : Bool := false
  usesSpecialArrangementsCourier : Bool := false
  eudrCoveredGoods : Bool := false
  hasValidEudrDdsReference : Bool := false
  dualUseOrSanctionedWithoutLicense : Bool := false
  hasWrittenNSABAndIndemnity : Bool := true
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure CustomsRepAssessment where
  description : String
  effectiveStatus : EffectiveRepStatus
  customsDebtLiability : LiabilityOutcome
  solidaryVatLiability : Bool
  recoveryWindowYears : Nat
  minDocumentRetentionYears : Nat
  lateFeeDkk : Nat
  overallPermitted : Bool
  findings : List CustomsFinding
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

def isDirect : RepMode → Bool | .direct => true | .indirect => false
def isIndirect : RepMode → Bool | .indirect => true | .direct => false
def isValidDirect : EffectiveRepStatus → Bool | .validDirect => true | _ => false
def isValidIndirect : EffectiveRepStatus → Bool | .validIndirect => true | _ => false
def isPreDeclCarrier : HandlingPhase → Bool | .preDeclarationCarrier => true | _ => false
def isTempStorage : HandlingPhase → Bool | .temporaryStorageFacility => true | _ => false
def isHardBlockerSeverity : RiskSeverity → Bool | .hardBlocker => true | _ => false

/-- Corner 1 & 11: Does the forwarder hold effective authority (including substitution right if sub-agent)? -/
def hasEffectiveAuthority (s : CustomsRepScenario) : Bool :=
  s.hasValidPowerOfAttorney &&
  (!s.isSubAgent || isIndirect s.intendedMode || s.masterPoaAllowsSubstitution)

/-- Corner 1 & 11 (EUTK art. 19(1)): Undeclared or unauthorized representation is deemed own name & own account. -/
def effectiveRepStatus (s : CustomsRepScenario) : EffectiveRepStatus :=
  if !s.declaredRepInSubmission || !hasEffectiveAuthority s then
    .deemedOwnNameOwnAccount
  else
    match s.intendedMode with
    | .direct => .validDirect
    | .indirect => .validIndirect

/-- Corner 2 (EUTK art. 170(3)): Procedures exempt from the EU-establishment requirement for the declarant. -/
def isExemptFromDeclarantEURequirement : ProcedureKind → Bool
  | .transitT1 => true
  | .temporaryAdmission => true
  | .occasionalDeclaration => true
  | _ => false

/-- Corner 2 (EUTK art. 170(2)-(3)): Direct representation makes the client the declarant, which is illegal
    when the client is established outside the EU unless an art. 170(3) exception applies. -/
def violatesDeclarantEURequirement (s : CustomsRepScenario) : Bool :=
  isValidDirect (effectiveRepStatus s) &&
  !s.clientEstablishedInEU &&
  !isExemptFromDeclarantEURequirement s.procedure

/-- Corner 3 (EUTK art. 77(3)-(4), 78(3), 79(3), 81(3)-(4), 82(3), 84; C-78/10 Berel):
    Determine who is debtor for customs debt. -/
def customsDebtLiability (s : CustomsRepScenario) : LiabilityOutcome :=
  match effectiveRepStatus s with
  | .deemedOwnNameOwnAccount => .forwarderSoleCustomsDebtor
  | .validIndirect => .solidaryForwarderAndClient
  | .validDirect =>
      if (s.incorrectDataProvided && s.forwarderKnewOrShouldHaveKnown) ||
         (s.nonComplianceEvent && s.forwarderKnewOrShouldHaveKnown) ||
         isPreDeclCarrier s.phase ||
         isTempStorage s.phase ||
         s.isT1TransitPrincipal then
        .solidaryForwarderAndClient
      else
        .clientSoleCustomsDebtor

/-- Corner 5 (Toldloven § 81, stk. 1 & 3): 550 DKK expedition fee on late declaration unless criminal (§ 73). -/
def lateDeclarationPenaltyPar81 (lateDeclaration : Bool) (criminalAct : Bool) : Nat :=
  if lateDeclaration && !criminalAct then 550 else 0

/-- Corner 6 (Momsloven § 46, stk. 8 & § 47, stk. 2): Solidary Danish VAT liability if acting as fiscal VAT rep
    or collecting courier special-arrangements VAT (Corner 13). -/
def hasSolidaryVatLiability (s : CustomsRepScenario) : Bool :=
  s.forwarderActsAsFiscalVatRep ||
  (s.ecommerceLowValueUnder150Eur && !s.hasValidIOSSNumber && s.usesSpecialArrangementsCourier)

/-- Corner 12 (EUTK art. 103(1)-(2)): 3-year standard recovery window; extended up to 10 years in DK if criminal. -/
def recoveryWindowYears (s : CustomsRepScenario) : Nat :=
  if s.grossNegligenceOrIntent then 10 else 3

/-- Corner 12 (EUTK art. 51 + Danish Bookkeeping Act + Art. 103(2)): Minimum retention period in years. -/
def minDocumentRetentionYears (s : CustomsRepScenario) : Nat :=
  if s.grossNegligenceOrIntent then 10 else 5

def checkAllCorners (s : CustomsRepScenario) : List CustomsFinding :=
  let eff := effectiveRepStatus s
  -- Corner 1 & 11: Undeclared / unauthorized / sub-agent trap
  let f1 : List CustomsFinding :=
    if !s.declaredRepInSubmission then
      [{ corner := 1, code := "EUTK_19_UNDECLARED_REP", severity := .hardBlocker
         citation := "EUTK art. 19, stk. 1, 2. afsnit (celex:32013R0952)"
         summary := "Repræsentationsforhold er ikke angivet i toldangivelsen — speditøren anses for at handle i eget navn og for egen regning (fuld ene-hæftelse)."
         mitigation := "Angiv udtrykkeligt direkte (kode 2) eller indirekte (kode 3) repræsentation i toldangivelsen." }]
    else if !s.hasValidPowerOfAttorney then
      [{ corner := 1, code := "EUTK_19_NO_POA", severity := .hardBlocker
         citation := "EUTK art. 19, stk. 1-2 (celex:32013R0952); A.A.7.4.2.3"
         summary := "Speditøren mangler gyldig fuldmagt og anses derfor retligt for at handle i eget navn og for egen regning som ene-debitor."
         mitigation := "Indhent skriftlig toldfuldmagt før angivelse og hold den klar til fremlæggelse på Toldstyrelsens anmodning." }]
    else if s.isSubAgent && s.intendedMode == .direct && !s.masterPoaAllowsSubstitution then
      [{ corner := 11, code := "EUTK_19_SUBAGENT_NO_SUBSTITUTION", severity := .hardBlocker
         citation := "EUTK art. 19, stk. 1 (celex:32013R0952); A.A.7.4.2"
         summary := "Underagent (sub-agent) handler som direkte repræsentant uden udtrykkelig substitutionsret i kundens hovedfuldmagt — anses for at handle i eget navn og for egen regning."
         mitigation := "Indsæt udtrykkelig substitutionsklausul i kundens fuldmagt eller indhent direkte fuldmagt til underagenten." }]
    else []

  -- Corner 2: EU establishment & AEOC cross-border right
  let f2a : List CustomsFinding :=
    if violatesDeclarantEURequirement s then
      [{ corner := 2, code := "EUTK_170_NON_EU_DIRECT_FORBIDDEN", severity := .hardBlocker
         citation := "EUTK art. 170, stk. 2-3 & art. 18 (celex:32013R0952)"
         summary := "Direkte repræsentation er ulovligt for ikke-EU-etableret kunde ved denne toldprocedure, da klarereren skal være etableret i EU's toldområde."
         mitigation := "Skift til indirekte repræsentation (med EU-etableret speditør som klarerer + fuld sikkerhed/regres) eller lad en EU-etableret importør stå som klarerer." }]
    else []

  let f2b : List CustomsFinding :=
    if !s.forwarderEstablishedInEU && !isExemptFromDeclarantEURequirement s.procedure then
      [{ corner := 2, code := "EUTK_18_FORWARDER_NOT_IN_EU", severity := .hardBlocker
         citation := "EUTK art. 18, stk. 2 (celex:32013R0952)"
         summary := "Toldrepræsentanten skal være etableret i EU's toldområde, når kunden ikke er undtaget fra etableringskravet."
         mitigation := "Brug en EU-etableret toldrepræsentant." }]
    else if s.operatingInOtherMemberState && !s.forwarderHasAEOC then
      [{ corner := 2, code := "EUTK_18_3_CROSS_BORDER_NEEDS_AEOC", severity := .complianceRequirement
         citation := "EUTK art. 18, stk. 3 & art. 39(a)-(d) (celex:32013R0952)"
         summary := "Levering af toldrepræsentation i en anden EU-medlemsstat uden AEOC-kriterier afhænger af værtslandets nationale betingelser."
         mitigation := "Opnå AEOC-autorisation for EU-dækkende ret til toldrepræsentation, eller verificér værtslandets krav." }]
    else []

  -- Corner 3: Solidary customs debt & Berel rule
  let f3a : List CustomsFinding :=
    if eff == .validIndirect then
      [{ corner := 3, code := "EUTK_77_84_INDIRECT_SOLIDARY", severity := .solidaryExposure
         citation := "EUTK art. 77(3), 78(3), 81(3) & 84 (celex:32013R0952); F.A.11.6.4-5"
         summary := "Ved indirekte repræsentation er speditøren klarerer og hæfter solidarisk med kunden for hele toldskylden (import, eksport og efteropkrævning)."
         mitigation := "Kræv forudbetaling/bankgaranti, skriftlig skadesløsholdelse og dokumenteret toldværdi/tarifering." }]
    else if eff == .validDirect && ((s.incorrectDataProvided || s.nonComplianceEvent) && s.forwarderKnewOrShouldHaveKnown) then
      [{ corner := 3, code := "EUTK_77_4_DIRECT_KNOWING_SOLIDARY", severity := .solidaryExposure
         citation := "EUTK art. 77(4), 79(3)(b), 81(4) & 84 (celex:32013R0952); C-78/10 Berel"
         summary := "Selv ved direkte repræsentation hæfter speditøren solidarisk, fordi speditøren vidste eller som professionel burde have vidst, at oplysningerne var urigtige eller reglerne brudt."
         mitigation := "Gennemfør dokumenteret plausibilitetskontrol af faktura, tarif og oprindelse før indgivelse." }]
    else []

  let f3b : List CustomsFinding :=
    if s.coDebtorGrantedRemission && customsDebtLiability s == .solidaryForwarderAndClient then
      [{ corner := 3, code := "CJEU_BEREL_NO_CO_DEBTOR_RELEASE", severity := .solidaryExposure
         citation := "EU-Domstolen sag C-78/10 (Berel); F.A.11.6.4"
         summary := "Individuel toldfritagelse/eftergivelse meddelt kunden (eller en anden meddebitor) frigør IKKE speditøren fra den solidariske hæftelse."
         mitigation := "Indgiv særskilt fritagelses-/godtgørelsesansøgning i speditørens eget navn hvis grundlag foreligger." }]
    else []

  -- Corner 4: EUTK art. 15(2) information duty
  let f4 : List CustomsFinding :=
    if s.incorrectDataProvided && eff == .validDirect && !s.forwarderKnewOrShouldHaveKnown then
      [{ corner := 4, code := "EUTK_15_2_INFO_OBLIGATION", severity := .complianceRequirement
         citation := "EUTK art. 15, stk. 1-2 (celex:32013R0952); A.A.7.4.2.3"
         summary := "Også den direkte repræsentant er direkte forpligtet efter art. 15, stk. 2 til at stille dokumenter til rådighed og indestå for formel rigtighed/bistand ved kontrol."
         mitigation := "Gem kundens skriftlige instruktioner og underbilag som dokumentation for god tro." }]
    else []

  -- Corner 5: Danish pre-declaration / temporary storage liability & § 81 late fee
  let f5a : List CustomsFinding :=
    if s.phase == .preDeclarationCarrier then
      [{ corner := 5, code := "DK_BEK593_19_1_CARRIER_LIABILITY", severity := .solidaryExposure
         citation := "Toldloven § 39, stk. 1 (lta:2022:29); BEK 593/2026 § 19, stk. 1 (lta:2026:593)"
         summary := "Transportøren eller dennes repræsentant hæfter direkte for told og afgifter af varerne, indtil de er behørigt angivet."
         mitigation := "Sikre rettidig overdragelse til godkendt midlertidigt opbevaringslager (MIG) eller omgående toldangivelse." }]
    else if s.phase == .temporaryStorageFacility then
      [{ corner := 5, code := "DK_BEK593_19_3_TEMP_STORAGE_LIABILITY", severity := .solidaryExposure
         citation := "Toldloven § 39, stk. 1 (lta:2022:29); BEK 593/2026 § 19, stk. 3-4"
         summary := "Indehaveren af lagerfaciliteten til midlertidig opbevaring hæfter for told og afgifter for varer modtaget på lageret."
         mitigation := "Afslut midlertidig opbevaring inden 90-dages fristen og hold stram lagerbogføring." }]
    else []

  let f5b : List CustomsFinding :=
    if s.lateDeclaration && !s.grossNegligenceOrIntent then
      [{ corner := 5, code := "DK_TOLDLOV_81_LATE_FEE_550", severity := .complianceRequirement
         citation := "Toldloven § 81, stk. 1 & 3 (lta:2022:29); § 30a, stk. 2 (10 dages frist)"
         summary := "For sen toldangivelse udløser ekspeditionsafgift på 550 kr. pr. angivelse (uden straf, medmindre § 73 finder anvendelse)."
         mitigation := "Indgiv angivelse rettidigt; betaling af påkrævede beløb skal ske senest 10 dage efter påkrav." }]
    else []

  -- Corner 6: Import VAT & Fiscal VAT Representative
  let f6 : List CustomsFinding :=
    if s.forwarderActsAsFiscalVatRep then
      [{ corner := 6, code := "DK_ML_46_8_FISCAL_VAT_SOLIDARY", severity := .solidaryExposure
         citation := "Momsloven § 46, stk. 8 & § 47, stk. 2 (lta:2024:209); D.A.13.7"
         summary := "Som herboende fiskal momsrepræsentant hæfter speditøren solidarisk for al kundens danske moms — langt bredere end toldrepræsentation."
         mitigation := "Adskil toldfuldmagt fra fiskal repræsentation; kræv særskilt bankgaranti hvis fiskal repræsentation påtages." }]
    else if !s.clientEstablishedInEU && !s.nonEUCountryHasMutualAssistance && !s.clientHasDanishVatRegistration && s.procedure == .importFreeCirculation then
      [{ corner := 6, code := "DK_ML_47_2_FISCAL_REP_REQUIRED", severity := .complianceRequirement
         citation := "Momsloven § 46, stk. 6 & § 47, stk. 2 (lta:2024:209); D.A.13.7"
         summary := "Ikke-EU-kunde fra land uden gensidig bistandsaftale skal momsregistreres ved herboende fiskal repræsentant ved afgiftspligtige leverancer i DK."
         mitigation := "Toldrepræsentation opfylder IKKE § 47, stk. 2 — kunden skal udpege en herboende fiskal repræsentant." }]
    else []

  -- Corner 7: Forwarder customs credit / guarantee / T1 principal
  let f7 : List CustomsFinding :=
    if s.usesForwarderCustomsCreditOrGuarantee || s.isT1TransitPrincipal then
      [{ corner := 7, code := "DK_TOLDKREDIT_OR_T1_GUARANTEE", severity := .solidaryExposure
         citation := "Toldloven §§ 30-38 (lta:2022:29); BEK 593/2026 § 5, stk. 3"
         summary := "Brug af speditørens egen toldkredit, samlede sikkerhed eller T1-forsendelsesgaranti medfører direkte økonomisk hæftelse for speditøren uanset direkte repræsentation."
         mitigation := "Anvend kundens egen toldkredit/EORI-sikkerhed eller kræv kontant depositum før frigivelse/T1-oprettelse." }]
    else []

  -- Corner 8: EIDR & EU exporter trap
  let f8a : List CustomsFinding :=
    if s.usesForwarderEIDRAuthorization && eff == .validDirect then
      [{ corner := 8, code := "EUTK_182_EIDR_REQUIRES_INDIRECT_OR_CLIENT_AUTH", severity := .hardBlocker
         citation := "EUTK art. 182 (celex:32013R0952); F.A.16.1.7.3"
         summary := "Speditørens egen bevilling til indskrivning i klarererens regnskaber (EIDR) kræver som udgangspunkt, at speditøren selv er klarerer (indirekte repræsentation)."
         mitigation := "Brug indirekte repræsentation med speditørens EIDR-bevilling eller kundens egen EIDR-bevilling." }]
    else []

  let f8b : List CustomsFinding :=
    if s.listedAsCustomsExporterForNonEUClient && s.procedure == .exportProcedure then
      [{ corner := 8, code := "DF_1_19_FORWARDER_AS_EXPORTER_TRAP", severity := .solidaryExposure
         citation := "DF (EU) 2015/2446 art. 1, nr. 19 (celex:32015R2446)"
         summary := "Når speditøren optræder som 'eksportør' (rubrik 2) for en ikke-EU EXW-køber, påtager speditøren sig fuldt eksportøransvar (inkl. eksportkontrol og sanktionscompliance), ikke kun repræsentation."
         mitigation := "Lad den EU-etablerede sælger stå som eksportør, eller aftal udtrykkelig bemyndigelse til at bestemme udførslen plus fuld skadesløsholdelse." }]
    else []

  -- Corner 9: CBAM 2026 definitive period
  let f9 : List CustomsFinding :=
    if s.cbamCoveredGoods && s.procedure == .importFreeCirculation then
      if !s.clientEstablishedInEU && !s.forwarderIsAuthorizedCBAMDeclarant then
        [{ corner := 9, code := "EU_CBAM_INDIRECT_REP_MUST_BE_AUTHORIZED", severity := .hardBlocker
           citation := "CBAM-forordningen (EU) 2023/956 art. 5 & 17 (celex:32023R0956)"
           summary := "Fra 2026 (endelig CBAM-periode) skal den indirekte toldrepræsentant for en ikke-EU-importør være godkendt CBAM-klarerer og overtage fuldt CBAM-certifikat- og rapporteringsansvar."
           mitigation := "Afvis indirekte repræsentation for ikke-EU-importør af CBAM-varer, eller bliv godkendt CBAM-klarerer med fuld sikkerhedsstillelse for CBAM-certifikater." }]
      else if eff == .validIndirect && s.forwarderIsAuthorizedCBAMDeclarant then
        [{ corner := 9, code := "EU_CBAM_DECLARANT_EXPOSURE", severity := .solidaryExposure
           citation := "CBAM-forordningen (EU) 2023/956 art. 5 & 17 (celex:32023R0956)"
           summary := "Som godkendt CBAM-klarerer ved indirekte repræsentation hæfter speditøren for korrekt emissionsrapportering, indkøb/aflevering af CBAM-certifikater og sanktioner."
           mitigation := "Indhent verificerede leverandørdata for indlejrede emissioner og særskilt CBAM-sikkerhed fra kunden." }]
      else []
    else []

  -- Corner 10: Criminal liability & civil NSAB recourse
  let f10a : List CustomsFinding :=
    if s.grossNegligenceOrIntent then
      [{ corner := 10, code := "DK_TOLDLOV_73_CRIMINAL_EXPOSURE", severity := .hardBlocker
         citation := "Toldloven §§ 73-79 (lta:2022:29); EUTK art. 103(2)"
         summary := "Forsæt eller grov uagtsomhed udløser bøde-/strafansvar (og udvider efteropkrævningsfristen op til 10 år) uanset om repræsentationen er direkte eller indirekte."
         mitigation := "Stands angivelsen øjeblikkeligt, afklar faktiske forhold skriftligt og foretag evt. frivillig berigtigelse." }]
    else []

  let f10b : List CustomsFinding :=
    if !s.hasWrittenNSABAndIndemnity then
      [{ corner := 10, code := "CIVIL_NO_NSAB_RECOURSE_CONTRACT", severity := .advisoryWarning
         citation := "Civilretlig regres (NSAB 2015 / skriftlig kundeaftale)"
         summary := "Uden vedtaget NSAB 2015 / skriftlig regres- og tilbageholdsretsaftale står speditøren svagt civilretligt ved efteropkrævning mod kunden."
         mitigation := "Sikre udtrykkelig vedtagelse af NSAB 2015 (inkl. tilbageholdsret og skadesløsholdelse) i fuldmagten." }]
    else []

  -- Corner 13: Low-value e-commerce ≤ €150 (H7 / IOSS / Special Arrangements)
  let f13 : List CustomsFinding :=
    if s.ecommerceLowValueUnder150Eur && s.procedure == .importFreeCirculation then
      if s.hasValidIOSSNumber then
        [{ corner := 13, code := "EU_IOSS_VALIDATION_DUTY", severity := .complianceRequirement
           citation := "DF (EU) 2015/2446 art. 143a (H7); Momsdirektivet art. 369l-369x"
           summary := "Ved H7-fortoldning under IOSS (≤ €150) fritages forsendelsen for importmoms ved grænsen forudsat gyldigt IOSS-momsnummer."
           mitigation := "Valider IOSS-nummeret elektronisk ved indgivelse og dokumentér forsendelsesværdi ≤ €150." }]
      else if s.usesSpecialArrangementsCourier then
        [{ corner := 13, code := "EU_SPECIAL_ARRANGEMENTS_COURIER_VAT", severity := .solidaryExposure
           citation := "Momsdirektivet art. 369y-369zb; Momsloven importmoms særordning"
           summary := "Uden IOSS under særordningen for kurér-/postforsendelser skal speditøren opkræve og afregne importmoms månedligt og hæfter for opkrævningen ved udlevering."
           mitigation := "Opkræv importmoms før pakkeudlevering og afstem månedlig særordningsangivelse." }]
      else []
    else []

  -- Corner 14: EUDR deforestation & Dual-Use / Sanctions strict prohibition
  let f14a : List CustomsFinding :=
    if s.eudrCoveredGoods && !s.hasValidEudrDdsReference then
      [{ corner := 14, code := "EU_EUDR_MISSING_DDS_REFERENCE", severity := .hardBlocker
         citation := "EUDR-forordningen (EU) 2023/1115 art. 6 & 26 (celex:32023R1115)"
         summary := "EUDR-omfattede varer må ikke overgå til fri omsætning eller eksporteres uden gyldigt Due Diligence Statement (DDS)-referencenummer i toldangivelsen."
         mitigation := "Indhent gyldigt DDS-referencenummer fra operatøren (eller skriftlig fuldmagt som bemyndiget repræsentant efter art. 6)." }]
    else []

  let f14b : List CustomsFinding :=
    if s.dualUseOrSanctionedWithoutLicense then
      [{ corner := 14, code := "EU_DUAL_USE_OR_SANCTIONS_STRICT_BAR", severity := .hardBlocker
         citation := "Dual-Use (EU) 2021/821 (celex:32021R0821); EU-sanktioner (EU) 833/2014 (celex:32014R0833)"
         summary := "Direkte repræsentation giver INTET ansvars-skjold mod EU's dual-use-tilladelseskrav eller sanktionsforbud — medvirken til ulovlig udførsel/indførsel er forbudt og strafbar."
         mitigation := "Stands forsendelsen øjeblikkeligt; kræv gyldig eksporttilladelse fra Erhvervsstyrelsen og gennemfør sanktions-/slutbrugerscreening." }]
    else []

  f1 ++ f2a ++ f2b ++ f3a ++ f3b ++ f4 ++ f5a ++ f5b ++ f6 ++ f7 ++ f8a ++ f8b ++ f9 ++ f10a ++ f10b ++ f13 ++ f14a ++ f14b

def hasHardBlocker (fs : List CustomsFinding) : Bool :=
  fs.any (fun f => isHardBlockerSeverity f.severity)

def evaluateScenario (s : CustomsRepScenario) : CustomsRepAssessment :=
  let fs := checkAllCorners s
  { description := s.description
    effectiveStatus := effectiveRepStatus s
    customsDebtLiability := customsDebtLiability s
    solidaryVatLiability := hasSolidaryVatLiability s
    recoveryWindowYears := recoveryWindowYears s
    minDocumentRetentionYears := minDocumentRetentionYears s
    lateFeeDkk := lateDeclarationPenaltyPar81 s.lateDeclaration s.grossNegligenceOrIntent
    overallPermitted := !hasHardBlocker fs
    findings := fs }

/-! ### Universal Pure-Kernel Legal Theorems (`0 sorry`, `0 native_decide`) -/

/-- Theorem 1 (EUTK art. 19(1)): Failing to declare representation OR lacking valid power of attorney
    ALWAYS makes the forwarder sole customs debtor acting in own name and own account. -/
theorem undeclared_or_unauthorized_always_sole_debtor (s : CustomsRepScenario)
    (h : s.declaredRepInSubmission = false ∨ s.hasValidPowerOfAttorney = false) :
    customsDebtLiability s = .forwarderSoleCustomsDebtor := by
  unfold customsDebtLiability effectiveRepStatus hasEffectiveAuthority
  rcases h with h1 | h2
  · simp [h1]
  · simp [h2]

/-- Theorem 2 (Corner 11 — Sub-agent substitution trap): A sub-agent acting under direct representation
    without an explicit substitution clause ALWAYS becomes sole customs debtor. -/
theorem subagent_without_substitution_always_sole_debtor (s : CustomsRepScenario)
    (hSub : s.isSubAgent = true)
    (hDir : s.intendedMode = .direct)
    (hNoSubst : s.masterPoaAllowsSubstitution = false) :
    customsDebtLiability s = .forwarderSoleCustomsDebtor := by
  unfold customsDebtLiability effectiveRepStatus hasEffectiveAuthority
  simp [hSub, hDir, hNoSubst, isIndirect]

/-- Theorem 3 (EUTK art. 170(2)): Valid direct representation for a non-EU client on standard import
    ALWAYS violates the declarant EU-establishment rule. -/
theorem direct_rep_blocked_for_non_eu_standard_import (s : CustomsRepScenario)
    (hEff : effectiveRepStatus s = .validDirect)
    (hNonEU : s.clientEstablishedInEU = false)
    (hProc : s.procedure = .importFreeCirculation) :
    violatesDeclarantEURequirement s = true := by
  unfold violatesDeclarantEURequirement isExemptFromDeclarantEURequirement
  simp [hEff, hNonEU, hProc, isValidDirect]

/-- Theorem 4 (EUTK art. 77(3) & 84): Valid indirect representation ALWAYS imposes solidary customs debt
    liability on both forwarder and client. -/
theorem indirect_rep_always_solidary_liability (s : CustomsRepScenario)
    (hEff : effectiveRepStatus s = .validIndirect) :
    customsDebtLiability s = .solidaryForwarderAndClient := by
  unfold customsDebtLiability
  simp [hEff]

/-- Theorem 5 (EUTK art. 77(4) & 84): Even valid direct representation triggers solidary customs debt
    liability whenever incorrect data was submitted and the forwarder knew or reasonably should have known. -/
theorem direct_rep_knowing_false_data_triggers_solidary (s : CustomsRepScenario)
    (hEff : effectiveRepStatus s = .validDirect)
    (hBad : s.incorrectDataProvided = true)
    (hKnew : s.forwarderKnewOrShouldHaveKnown = true) :
    customsDebtLiability s = .solidaryForwarderAndClient := by
  unfold customsDebtLiability
  simp [hEff, hBad, hKnew]

/-- Theorem 6 (EU-Domstolen C-78/10 Berel): A co-debtor's remission never changes the forwarder's
    solidary customs debt status under valid indirect representation. -/
theorem berel_co_debtor_remission_never_releases_indirect_rep (s : CustomsRepScenario)
    (hEff : effectiveRepStatus s = .validIndirect) :
    customsDebtLiability { s with coDebtorGrantedRemission := true } = .solidaryForwarderAndClient := by
  unfold customsDebtLiability effectiveRepStatus hasEffectiveAuthority at *
  simp_all

/-- Theorem 7 (Toldloven § 39 & BEK 593/2026 § 19(1)): Before customs declaration, a carrier/representative
    under valid direct representation still bears solidary customs liability. -/
theorem pre_declaration_carrier_always_liable (s : CustomsRepScenario)
    (hEff : effectiveRepStatus s = .validDirect)
    (hPhase : s.phase = .preDeclarationCarrier) :
    customsDebtLiability s = .solidaryForwarderAndClient := by
  unfold customsDebtLiability
  simp [hEff, hPhase, isPreDeclCarrier]

/-- Theorem 8 (Momsloven § 46(8) & § 47(2)): Acting as fiscal VAT representative ALWAYS imposes
    solidary Danish VAT liability. -/
theorem fiscal_vat_rep_always_solidary_vat (s : CustomsRepScenario)
    (hFisc : s.forwarderActsAsFiscalVatRep = true) :
    hasSolidaryVatLiability s = true := by
  unfold hasSolidaryVatLiability
  simp [hFisc]

/-- Theorem 9 (EUTK art. 103(2)): Gross negligence or intent ALWAYS extends the recovery window
    from 3 years to 10 years and retention to 10 years. -/
theorem criminal_conduct_extends_window_to_10_years (s : CustomsRepScenario)
    (hCrim : s.grossNegligenceOrIntent = true) :
    recoveryWindowYears s = 10 ∧ minDocumentRetentionYears s = 10 := by
  unfold recoveryWindowYears minDocumentRetentionYears
  simp [hCrim]

/-- Theorem 10 (Toldloven § 81): Late declaration without criminal gross negligence/intent
    always triggers the statutory 550 DKK expedition fee. -/
theorem late_declaration_non_criminal_fee_550 :
    lateDeclarationPenaltyPar81 true false = 550 := rfl

/-- Theorem 11 (EU Sanctions / Dual-Use): Unlicensed dual-use or sanctioned shipments are ALWAYS
    hard-blocked (overallPermitted = false) regardless of direct representation. -/
theorem dual_use_or_sanctions_always_blocks (s : CustomsRepScenario)
    (hSanc : s.dualUseOrSanctionedWithoutLicense = true) :
    (evaluateScenario s).overallPermitted = false := by
  unfold evaluateScenario hasHardBlocker checkAllCorners
  simp [hSanc, isHardBlockerSeverity]

/-- Theorem 12 (EUDR 2023/1115 art. 26): EUDR-covered goods without a valid DDS reference are ALWAYS
    hard-blocked from release regardless of representation mode. -/
theorem eudr_without_dds_always_blocks (s : CustomsRepScenario)
    (hEudr : s.eudrCoveredGoods = true)
    (hNoDds : s.hasValidEudrDdsReference = false) :
    (evaluateScenario s).overallPermitted = false := by
  unfold evaluateScenario hasHardBlocker checkAllCorners
  simp [hEudr, hNoDds, isHardBlockerSeverity]

end DanishLaw.Rules.Told
