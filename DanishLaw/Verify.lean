/- O(1) HashMap-indexed reference resolution and structural integrity checkers
   for the entire Danish statutory corpus (1,545+ Acts, 45,000+ §§, 128,000+ refs).
-/
import Std.Data.HashMap
import DanishLaw.Model

namespace DanishLaw.Verify

open DanishLaw

inductive CheckStatus where
  | valid
  | external
  | externalOutOfCorpus
  | targetRepealed
  | missing
  deriving Repr, DecidableEq, BEq

structure Finding where
  sourceAct : String
  sourceParagraf : String
  sourceStk : Nat
  ref : Reference
  status : CheckStatus
  deriving Repr, DecidableEq, BEq

structure AuditSummary where
  totalActs : Nat := 0
  actsWithBody : Nat := 0
  metaOnlyActs : Nat := 0
  totalKapitler : Nat := 0
  totalParagraffer : Nat := 0
  totalStykker : Nat := 0
  totalAmendments : Nat := 0
  validRefs : Nat := 0
  crossActRefs : Nat := 0
  externalRefs : Nat := 0
  externalOutOfCorpusRefs : Nat := 0
  repealedTargetRefs : Nat := 0
  missingRefs : Nat := 0
  deriving Repr, DecidableEq, BEq

/-- Pre-indexed lookup tables for fast verification of the full Danish statute book. -/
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
      if lo ≤ hi && hi - lo ≤ 30 then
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
    (fun m a => m.insert a.slug (buildActIndex a))
    (Std.HashMap.emptyWithCapacity corpus.length)

def findStk (par : Paragraf) (stkNum : Nat) : Option Stk :=
  par.stykker.find? (fun s => s.num == stkNum)

def hasUnderpunkt (stk : Stk) (lbl : String) : Bool :=
  stk.underpunkter.any (fun u => u.label == lbl)

/-- Resolve a single citation in O(1) using `CorpusIndex`. -/
def checkReferenceIdx (idx : CorpusIndex) (ref : Reference) : CheckStatus :=
  match ref.scope with
  | .external => .external
  | .internal | .crossAct =>
    match idx[ref.targetAct]? with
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
        | .nummer =>
          match ref.paragraf, ref.stk, ref.nummer with
          | some pid, some snum, some nr =>
            match tgt.paragraffer[pid]? with
            | none => .missing
            | some p =>
              if p.repealed then .targetRepealed
              else
                match findStk p snum with
                | none => .missing
                | some s =>
                  if s.repealed then .targetRepealed
                  else if hasUnderpunkt s nr then .valid else .missing
          | _, _, _ => .missing

/-- Collect checked findings for a single Act using a pre-built `CorpusIndex`. -/
def auditActIdx (idx : CorpusIndex) (act : Act) : List Finding :=
  act.paragraffer.foldl (fun acc p =>
    p.stykker.foldl (fun acc2 s =>
      s.refs.foldl (fun acc3 r =>
        { sourceAct := act.slug
          sourceParagraf := p.id
          sourceStk := s.num
          ref := r
          status := checkReferenceIdx idx r } :: acc3
      ) acc2
    ) acc
  ) [] |>.reverse

def missingInActIdx (idx : CorpusIndex) (act : Act) : List Finding :=
  (auditActIdx idx act).filter (fun f => f.status == .missing)

def repealedTargetsInActIdx (idx : CorpusIndex) (act : Act) : List Finding :=
  (auditActIdx idx act).filter (fun f => f.status == .targetRepealed)

/-- Compute full corpus statistics in a single O(N) pass. -/
def summarizeCorpus (corpus : List Act) : AuditSummary :=
  let idx := buildCorpusIndex corpus
  corpus.foldl (fun acc act =>
    let acc := { acc with
      totalActs := acc.totalActs + 1
      actsWithBody := acc.actsWithBody + (if act.hasBody then 1 else 0)
      metaOnlyActs := acc.metaOnlyActs + (if act.hasBody then 0 else 1)
      totalKapitler := acc.totalKapitler + act.kapitler.length
      totalParagraffer := acc.totalParagraffer + act.paragraffer.length
      totalAmendments := acc.totalAmendments + act.amendments.length
    }
    act.paragraffer.foldl (fun accP p =>
      let accP := { accP with totalStykker := accP.totalStykker + p.stykker.length }
      p.stykker.foldl (fun accS s =>
        s.refs.foldl (fun accR r =>
          let st := checkReferenceIdx idx r
          let accR := if r.scope == .crossAct then { accR with crossActRefs := accR.crossActRefs + 1 } else accR
          match st with
          | .valid => { accR with validRefs := accR.validRefs + 1 }
          | .external => { accR with externalRefs := accR.externalRefs + 1 }
          | .externalOutOfCorpus => { accR with externalOutOfCorpusRefs := accR.externalOutOfCorpusRefs + 1 }
          | .targetRepealed => { accR with repealedTargetRefs := accR.repealedTargetRefs + 1 }
          | .missing => { accR with missingRefs := accR.missingRefs + 1 }
        ) accS
      ) accP
    ) acc
  ) {}

/-- Check that every `§` identifier within an Act is unique (O(N) via HashMap). -/
def hasUniqueParagrafIds (act : Act) : Bool :=
  let rec go (seen : Std.HashMap String Bool) : List Paragraf → Bool
    | [] => true
    | p :: ps => if seen.contains p.id then false else go (seen.insert p.id true) ps
  go (Std.HashMap.emptyWithCapacity act.paragraffer.length) act.paragraffer

/-- Check that every `§` declared in a `Kapitel` exists in the Act's paragraph map (O(N)). -/
def kapitelIndexComplete (act : Act) : Bool :=
  let idx := buildActIndex act
  act.kapitler.all (fun k => k.paragrafIds.all (fun pid => idx.paragraffer.contains pid))

end DanishLaw.Verify
