/- Decidable reference-resolution and structural integrity checkers for Danish law.
   All checkers are total and computable so theorems can be verified directly by the
   Lean 4 kernel (`by decide`).
-/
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

/-- Check whether `targetId` falls inside a numeric range localId like `"28-30"`. -/
def matchesRangeId (rangeId targetId : String) : Bool :=
  match rangeId.splitOn "-" with
  | [loStr, hiStr] =>
    match loStr.toNat?, hiStr.toNat?, targetId.toNat? with
    | some lo, some hi, some t => lo ≤ t && t ≤ hi
    | _, _, _ => false
  | _ => false

def findAct (corpus : List Act) (slug : String) : Option Act :=
  corpus.find? (fun a => a.slug == slug)

def findKapitel (act : Act) (kapId : String) : Option Kapitel :=
  act.kapitler.find? (fun k => k.id == kapId)

def findParagraf (act : Act) (parId : String) : Option Paragraf :=
  act.paragraffer.find? (fun p =>
    p.id == parId || (p.id.contains '-' && matchesRangeId p.id parId))

def findStk (par : Paragraf) (stkNum : Nat) : Option Stk :=
  par.stykker.find? (fun s => s.num == stkNum)

def hasUnderpunkt (stk : Stk) (lbl : String) : Bool :=
  stk.underpunkter.any (fun u => u.label == lbl)

/-- Resolve a single citation against the full corpus. -/
def checkReference (corpus : List Act) (ref : Reference) : CheckStatus :=
  match ref.scope with
  | .external => .external
  | .internal | .crossAct =>
    match findAct corpus ref.targetAct with
    | none => .externalOutOfCorpus
    | some tgtAct =>
      if !tgtAct.hasBody then
        .externalOutOfCorpus
      else
        match ref.targetKind with
        | .act => .valid
        | .kapitel =>
          match ref.kapitel with
          | some kid => if (findKapitel tgtAct kid).isSome then .valid else .missing
          | none => .missing
        | .paragraf =>
          match ref.paragraf with
          | none => .missing
          | some pid =>
            match findParagraf tgtAct pid with
            | none => .missing
            | some p => if p.repealed then .targetRepealed else .valid
        | .stk =>
          match ref.paragraf, ref.stk with
          | some pid, some snum =>
            match findParagraf tgtAct pid with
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
            match findParagraf tgtAct pid with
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

/-- Collect all checked references for one Act. -/
def auditAct (corpus : List Act) (act : Act) : List Finding :=
  act.paragraffer.foldl (fun acc p =>
    p.stykker.foldl (fun acc2 s =>
      s.refs.foldl (fun acc3 r =>
        acc3 ++ [{
          sourceAct := act.slug
          sourceParagraf := p.id
          sourceStk := s.num
          ref := r
          status := checkReference corpus r
        }]
      ) acc2
    ) acc
  ) []

def missingInAct (corpus : List Act) (act : Act) : List Finding :=
  (auditAct corpus act).filter (fun f => f.status == .missing)

def repealedTargetsInAct (corpus : List Act) (act : Act) : List Finding :=
  (auditAct corpus act).filter (fun f => f.status == .targetRepealed)

def allMissing (corpus : List Act) : List Finding :=
  corpus.foldl (fun acc a => acc ++ missingInAct corpus a) []

def allRepealedTargets (corpus : List Act) : List Finding :=
  corpus.foldl (fun acc a => acc ++ repealedTargetsInAct corpus a) []

def crossActFindings (corpus : List Act) : List Finding :=
  corpus.foldl (fun acc a =>
    acc ++ (auditAct corpus a).filter (fun f => f.ref.scope == .crossAct)
  ) []

/-- Check that every `§` identifier within an Act is unique. -/
def hasUniqueParagrafIds (act : Act) : Bool :=
  let rec go (seen : List String) : List Paragraf → Bool
    | [] => true
    | p :: ps => if seen.contains p.id then false else go (p.id :: seen) ps
  go [] act.paragraffer

/-- Check that every `§` declared in a `Kapitel` exists in the Act's paragraph list. -/
def kapitelIndexComplete (act : Act) : Bool :=
  act.kapitler.all (fun k => k.paragrafIds.all (fun pid => (findParagraf act pid).isSome))

end DanishLaw.Verify
