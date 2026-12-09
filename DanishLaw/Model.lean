/- Core Lean 4 structural model for Danish & EU legislation.
   Supports source-namespaced document IDs (`lta:2025:1294`, `bek:2025:100`, `celex:32016R0679`),
   JSON serialization for Lean `IO` corpus loading (scalable to 10,000+ instruments without
   compiling huge Lean source literals), and raw-XML cryptographic `SourceAnchor`s for F6 rules.
-/
import Lean.Data.Json

namespace DanishLaw

open Lean

inductive UnderpunktKind where
  | nummer
  | litra
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure Underpunkt where
  kind : UnderpunktKind
  label : String
  repealed : Bool := false
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

/-- Explicit citation classification. `unresolvedAlias` and `anaphoric` are kept as
    transparent error buckets — never silently hidden inside `externalExplicit`. -/
inductive RefScope where
  | internal
  | crossAct
  | externalExplicit
  | unresolvedAlias
  | anaphoric
  | historicalOrTerritorial
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

inductive RefTargetKind where
  | paragraf
  | stk
  | nummer
  | litra
  | kapitel
  | act
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure Reference where
  raw : String
  scope : RefScope
  /-- Canonical source-namespaced target docId (e.g. `"lta:2025:1294"`) or external label. -/
  targetDocId : String
  targetKind : RefTargetKind
  kapitel : Option String := none
  paragraf : Option String := none
  stk : Option Nat := none
  nummer : Option String := none
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure Stk where
  num : Nat
  repealed : Bool
  underpunkter : List Underpunkt
  refs : List Reference
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure Paragraf where
  id : String
  display : String
  kapitelId : String
  repealed : Bool
  stykker : List Stk
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure Kapitel where
  id : String
  display : String
  title : String
  afsnit : String
  paragrafIds : List String
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

/-- Post-LBK amending act recorded in LexDania `<Meta><Change>`. -/
structure AmendmentRef where
  accn : String
  date : String
  title : String
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

structure Act where
  /-- Source-namespaced canonical ID: `"lta:2025:1294"`, `"bek:2025:100"`, `"celex:32016R0679"`. -/
  docId : String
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
  hjemmelslovDocId : Option String := none
  duplicateParagrafIds : List String := []
  amendments : List AmendmentRef
  kapitler : List Kapitel
  paragraffer : List Paragraf
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

/-- Explicit mapping of a statutory exception cue (`medmindre`, `dog ikke`, `gælder ikke`, `uanset`)
    in a specific stykke to the named Lean definition implementing that clause. -/
structure CueClaim where
  stk : Nat
  cue : String
  leanDef : String
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

/-- Fail-closed provenance anchor binding an F6 Lean rule to:
    - Live ELI URI & accession number
    - Raw canonical `<Paragraf>` XML subtree SHA-256 (independent of parser changes)
    - Expected `<Meta><Change>` post-LBK amendment count (flags pending amendments)
    - Claimed Danish exception cues per stykke (CI fails if any cue in XML is unclaimed) -/
structure SourceAnchor where
  ruleModule : String
  docId : String
  eli : String
  accessionNumber : String
  paragraf : String
  rawXmlSha256 : String
  expectedAmendmentsCount : Nat
  claimedCues : List CueClaim := []
  deriving Repr, DecidableEq, BEq, FromJson, ToJson

end DanishLaw
