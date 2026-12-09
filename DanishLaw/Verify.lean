/- O(1) HashMap-indexed reference verifier for the Danish (and future EU) legal corpus.
   Loaded at runtime via Lean IO from structured JSON so 10,000+ statutes/regulations
   verify in under a second without compiling hundreds of megabytes of Lean source literals.
-/
import Std.Data.HashMap
import Lean.Data.Json
import DanishLaw.Model

namespace DanishLaw.Verify

open DanishLaw
open Lean

inductive CheckStatus where
  | valid
  | targetRepealed
  | missing
  | externalExplicit
  | externalOutOfCorpus
  | unresolvedAlias
  | anaphoric
  | historicalOrTerritorial
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure Finding where
  sourceDocId : String
  sourceParagraf : String
  sourceStk : Nat
  ref : Reference
  status : CheckStatus
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure ActAudit where
  docId : String
  popularTitle : String
  hasBody : Bool
  kapitler : Nat
  paragraffer : Nat
  stykker : Nat
  amendments : Nat
  validRefs : Nat := 0
  crossActRefs : Nat := 0
  targetRepealedRefs : Nat := 0
  missingRefs : Nat := 0
  externalExplicitRefs : Nat := 0
  externalOutOfCorpusRefs : Nat := 0
  unresolvedAliasRefs : Nat := 0
  anaphoricRefs : Nat := 0
  historicalOrTerritorialRefs : Nat := 0
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure AuditSummary where
  totalActs : Nat := 0
  actsWithBody : Nat := 0
  metaOnlyActs : Nat := 0
  totalKapitler : Nat := 0
  totalParagraffer : Nat := 0
  totalStykker : Nat := 0
  totalAmendments : Nat := 0
  totalExtractedRefs : Nat := 0
  validRefs : Nat := 0
  crossActRefs : Nat := 0
  targetRepealedRefs : Nat := 0
  missingRefs : Nat := 0
  externalExplicitRefs : Nat := 0
  externalOutOfCorpusRefs : Nat := 0
  unresolvedAliasRefs : Nat := 0
  anaphoricRefs : Nat := 0
  historicalOrTerritorialRefs : Nat := 0
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure ActIndex where
  act : Act
  kapitler : Std.HashMap String Bool
  paragraffer : Std.HashMap String Paragraf

abbrev CorpusIndex := Std.HashMap String ActIndex

private def expandNumericRange (rangeId : String) : List String :=
  match rangeId.splitOn "-" with
  | [loStr, hiStr] =>
    match loStr.toNat?, hiStr.toNat? with
    | some lo, some hi =>
      if lo ≤ hi && hi - lo ≤ 100 then
        (List.range (hi - lo + 1)).map (fun i => toString (lo + i))
      else
        []
    | _, _ => []
  | _ => []

def buildActIndex (act : Act) : ActIndex :=
  let kaps := act.kapitler.foldl
    (fun m k => m.insert k.id true)
    (Std.HashMap.emptyWithCapacity act.kapitler.length)
  let pars := act.paragraffer.foldl (fun m p =>
    let m := m.insert p.id p
    if p.id.contains '-' then
      (expandNumericRange p.id).foldl (fun acc pid =>
        if acc.contains pid then acc else acc.insert pid p
      ) m
    else
      m
  ) (Std.HashMap.emptyWithCapacity act.paragraffer.length)
  { act := act, kapitler := kaps, paragraffer := pars }

def buildCorpusIndex (corpus : List Act) : CorpusIndex :=
  corpus.foldl
    (fun m a => m.insert a.docId (buildActIndex a))
    (Std.HashMap.emptyWithCapacity corpus.length)

def findStk (par : Paragraf) (stkNum : Nat) : Option Stk :=
  par.stykker.find? (fun s => s.num == stkNum)

def findUnderpunkt (stk : Stk) (lbl : String) : Option Underpunkt :=
  stk.underpunkter.find? (fun u => u.label == lbl)

/-- Resolve a single citation in O(1) using `CorpusIndex`.
    Checks repealed status at §, stk., AND nr./litra (Underpunkt) levels. -/
def checkReferenceIdx (idx : CorpusIndex) (ref : Reference) : CheckStatus :=
  match ref.scope with
  | .externalExplicit => .externalExplicit
  | .unresolvedAlias => .unresolvedAlias
  | .anaphoric => .anaphoric
  | .historicalOrTerritorial => .historicalOrTerritorial
  | .internal | .crossAct =>
    match idx[ref.targetDocId]? with
    | none => .externalOutOfCorpus
    | some tgt =>
      if !tgt.act.hasBody then
        .externalOutOfCorpus
      else
        match ref.targetKind with
        | .act => .valid
        | .kapitel =>
          match ref.kapitel with
          | some kid => if tgt.kapitler.contains kid then .valid else .missing
          | none => .missing
        | .paragraf =>
          match ref.paragraf with
          | none => .missing
          | some pid =>
            match tgt.paragraffer[pid]? with
            | none => .missing
            | some p => if p.repealed then .targetRepealed else .valid
        | .stk =>
          match ref.paragraf, ref.stk with
          | some pid, some snum =>
            match tgt.paragraffer[pid]? with
            | none => .missing
            | some p =>
              if p.repealed then .targetRepealed
              else
                match findStk p snum with
                | none => .missing
                | some s => if s.repealed then .targetRepealed else .valid
          | _, _ => .missing
        | .nummer | .litra =>
          match ref.paragraf, ref.stk, ref.nummer with
          | some pid, some snum, some lbl =>
            match tgt.paragraffer[pid]? with
            | none => .missing
            | some p =>
              if p.repealed then .targetRepealed
              else
                match findStk p snum with
                | none => .missing
                | some s =>
                  if s.repealed then .targetRepealed
                  else
                    match findUnderpunkt s lbl with
                    | none => .missing
                    | some u => if u.repealed then .targetRepealed else .valid
          | _, _, _ => .missing

def auditActSummary (idx : CorpusIndex) (act : Act) : ActAudit :=
  let base : ActAudit := {
    docId := act.docId
    popularTitle := act.popularTitle
    hasBody := act.hasBody
    kapitler := act.kapitler.length
    paragraffer := act.paragraffer.length
    stykker := act.paragraffer.foldl (fun n p => n + p.stykker.length) 0
    amendments := act.amendments.length
  }
  act.paragraffer.foldl (fun accP p =>
    p.stykker.foldl (fun accS s =>
      s.refs.foldl (fun accR r =>
        let st := checkReferenceIdx idx r
        let accR := if r.scope == .crossAct then { accR with crossActRefs := accR.crossActRefs + 1 } else accR
        match st with
        | .valid => { accR with validRefs := accR.validRefs + 1 }
        | .targetRepealed => { accR with targetRepealedRefs := accR.targetRepealedRefs + 1 }
        | .missing => { accR with missingRefs := accR.missingRefs + 1 }
        | .externalExplicit => { accR with externalExplicitRefs := accR.externalExplicitRefs + 1 }
        | .externalOutOfCorpus => { accR with externalOutOfCorpusRefs := accR.externalOutOfCorpusRefs + 1 }
        | .unresolvedAlias => { accR with unresolvedAliasRefs := accR.unresolvedAliasRefs + 1 }
        | .anaphoric => { accR with anaphoricRefs := accR.anaphoricRefs + 1 }
        | .historicalOrTerritorial => { accR with historicalOrTerritorialRefs := accR.historicalOrTerritorialRefs + 1 }
      ) accS
    ) accP
  ) base

def summarizeCorpus (corpus : List Act) : AuditSummary × List ActAudit :=
  let idx := buildCorpusIndex corpus
  let perAct := corpus.map (auditActSummary idx)
  let summary := perAct.foldl (fun acc a =>
    let actTotal :=
      a.validRefs + a.targetRepealedRefs + a.missingRefs +
      a.externalExplicitRefs + a.externalOutOfCorpusRefs +
      a.unresolvedAliasRefs + a.anaphoricRefs + a.historicalOrTerritorialRefs
    { totalActs := acc.totalActs + 1
      actsWithBody := acc.actsWithBody + (if a.hasBody then 1 else 0)
      metaOnlyActs := acc.metaOnlyActs + (if a.hasBody then 0 else 1)
      totalKapitler := acc.totalKapitler + a.kapitler
      totalParagraffer := acc.totalParagraffer + a.paragraffer
      totalStykker := acc.totalStykker + a.stykker
      totalAmendments := acc.totalAmendments + a.amendments
      totalExtractedRefs := acc.totalExtractedRefs + actTotal
      validRefs := acc.validRefs + a.validRefs
      crossActRefs := acc.crossActRefs + a.crossActRefs
      targetRepealedRefs := acc.targetRepealedRefs + a.targetRepealedRefs
      missingRefs := acc.missingRefs + a.missingRefs
      externalExplicitRefs := acc.externalExplicitRefs + a.externalExplicitRefs
      externalOutOfCorpusRefs := acc.externalOutOfCorpusRefs + a.externalOutOfCorpusRefs
      unresolvedAliasRefs := acc.unresolvedAliasRefs + a.unresolvedAliasRefs
      anaphoricRefs := acc.anaphoricRefs + a.anaphoricRefs
      historicalOrTerritorialRefs := acc.historicalOrTerritorialRefs + a.historicalOrTerritorialRefs }
  ) {}
  (summary, perAct)

end DanishLaw.Verify
