/- Core Lean 4 structural model for Danish legislation parsed from Retsinformation.dk
   LexDania XML (Kapitel -> § -> stk. -> nr./litra + cross-references + pending amendments).
   Designed to scale cleanly across all 1,545+ in-force Danish primary statutes.
-/

namespace DanishLaw

inductive UnderpunktKind where
  | nummer
  | litra
  deriving Repr, DecidableEq, BEq

structure Underpunkt where
  kind : UnderpunktKind
  label : String
  deriving Repr, DecidableEq, BEq

/-- Compact decoder for very large `Underpunkt` lists (e.g., *Lov om indfødsrets meddelelse*
    with 3,000–5,000 numbered entries) so Lean's code generator stays O(1) AST depth. -/
def decodeUnderpunkter (encoded : String) : List Underpunkt :=
  if encoded.isEmpty then []
  else (encoded.splitOn "|").filterMap fun tok =>
    if tok.startsWith "n:" then some { kind := .nummer, label := (tok.drop 2).toString }
    else if tok.startsWith "l:" then some { kind := .litra, label := (tok.drop 2).toString }
    else none

inductive RefScope where
  | internal
  | crossAct
  | external
  deriving Repr, DecidableEq, BEq

inductive RefTargetKind where
  | paragraf
  | stk
  | nummer
  | kapitel
  | act
  deriving Repr, DecidableEq, BEq

structure Reference where
  raw : String
  scope : RefScope
  targetAct : String
  targetKind : RefTargetKind
  kapitel : Option String := none
  paragraf : Option String := none
  stk : Option Nat := none
  nummer : Option String := none
  deriving Repr, DecidableEq, BEq

structure Stk where
  num : Nat
  repealed : Bool
  underpunkter : List Underpunkt
  refs : List Reference
  deriving Repr, DecidableEq, BEq

structure Paragraf where
  id : String
  display : String
  kapitelId : String
  repealed : Bool
  stykker : List Stk
  deriving Repr, DecidableEq, BEq

structure Kapitel where
  id : String
  display : String
  title : String
  afsnit : String
  paragrafIds : List String
  deriving Repr, DecidableEq, BEq

/-- Post-LBK amending act recorded in LexDania `<Meta><Change>`. -/
structure AmendmentRef where
  accn : String
  date : String
  title : String
  deriving Repr, DecidableEq, BEq

/-- Cryptographic provenance anchor linking an executable F6 Lean rule to an exact
    official LexDania XML paragraph on Retsinformation.dk. Checked by `tools/verify_grounding.py`
    so CI immediately flags legal drift if a statute changes. -/
structure SourceAnchor where
  actSlug : String
  accessionNumber : String
  paragraf : String
  xmlSha256 : String
  deriving Repr, DecidableEq, BEq

structure Act where
  slug : String
  title : String
  popularTitle : String
  docType : String
  accessionNumber : String
  eli : String
  year : Nat
  number : String
  diesSigni : String
  ministry : String
  status : String
  hasBody : Bool
  ikraftCount : Nat
  amendments : List AmendmentRef
  kapitler : List Kapitel
  paragraffer : List Paragraf
  deriving Repr, DecidableEq, BEq

end DanishLaw
