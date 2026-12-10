import Lean.Data.Json
import DanishLaw

open Lean
open DanishLaw
open DanishLaw.Verify

structure AuditReportJson where
  summary : AuditSummary
  perAct : List ActAudit
  deriving ToJson

/-- Stream-decode a JSONL corpus file (one `Act` JSON object per line) so 10,000+ statutes
    and executive orders parse line-by-line without constructing a single massive `Json` DOM tree
    in memory (fixes Opus N5 ahead of Phase 2). Also accepts legacy JSON array files. -/
private def loadCorpus (path : System.FilePath) : IO (List Act) := do
  let raw ← IO.FS.readFile path
  let trimmed := raw.trimAscii.toString
  if trimmed.startsWith "[" then
    match Json.parse trimmed with
    | .error err => throw <| IO.userError s!"JSON array parse error in {path}: {err}"
    | .ok j =>
      match (fromJson? j : Except String (List Act)) with
      | .error err => throw <| IO.userError s!"Corpus schema decode error in {path}: {err}"
      | .ok acts => pure acts
  else
    let mut acts : Array Act := #[]
    let mut lineNo : Nat := 0
    for line in raw.splitOn "\n" do
      lineNo := lineNo + 1
      let s := line.trimAscii.toString
      if s.isEmpty then continue
      match Json.parse s with
      | .error err => throw <| IO.userError s!"JSONL parse error at {path}:{lineNo}: {err}"
      | .ok j =>
        match (fromJson? j : Except String Act) with
        | .error err => throw <| IO.userError s!"JSONL schema error at {path}:{lineNo}: {err}"
        | .ok act => acts := acts.push act
    pure acts.toList

private def loadCorpora (paths : List String) : IO (List Act) := do
  let mut all : Array Act := #[]
  for p in paths do
    let acts ← loadCorpus p
    for a in acts do
      all := all.push a
  pure all.toList

private def printHumanSummary (summary : AuditSummary) (perAct : List ActAudit) : IO Unit := do
  IO.println "=== lean-danish-law: Corpus Verification Summary (Lean 4 IO JSONL Engine) ==="
  IO.println s!"Instruments loaded          : {summary.totalActs} ({summary.actsWithBody} full LexDania XML, {summary.metaOnlyActs} pre-2007 meta-only)"
  IO.println s!"Chapters (Kapitler)         : {summary.totalKapitler}"
  IO.println s!"Paragraphs (§§)             : {summary.totalParagraffer}"
  IO.println s!"Subsections (Stk.)          : {summary.totalStykker}"
  IO.println s!"Post-LBK Amendments         : {summary.totalAmendments}"
  IO.println "-----------------------------------------------------------------------------"
  IO.println s!"Total extracted references  : {summary.totalExtractedRefs}"
  IO.println s!"  Valid references          : {summary.validRefs} (incl. {summary.crossActRefs} cross-act)"
  IO.println s!"  Repealed-target refs      : {summary.targetRepealedRefs}"
  IO.println s!"  Missing/dangling refs     : {summary.missingRefs}"
  IO.println s!"  Unresolved alias (ERROR)  : {summary.unresolvedAliasRefs}"
  IO.println s!"  Unresolved anaphoric (ERR): {summary.anaphoricRefs}"
  IO.println s!"  External (explicit)       : {summary.externalExplicitRefs}"
  IO.println s!"  External (out-of-corpus)  : {summary.externalOutOfCorpusRefs}"
  IO.println s!"  Historical / territorial  : {summary.historicalOrTerritorialRefs}"
  IO.println "-----------------------------------------------------------------------------"
  IO.println "Iconic Acts Spot-Check:"
  let iconicIds := ["lta:2014:433", "lta:2020:145", "lta:2024:289", "lta:2025:1294", "lta:1953:169"]
  for did in iconicIds do
    if let some a := perAct.find? (·.docId == did) then
      let note := if a.hasBody then "" else " [pre-2007 meta-only]"
      IO.println s!"- {a.popularTitle} ({a.docId}){note}: {a.paragraffer} §§ | valid={a.validRefs} crossAct={a.crossActRefs} repealed={a.targetRepealedRefs} missing={a.missingRefs} unresAlias={a.unresolvedAliasRefs} amends={a.amendments}"

def main (args : List String) : IO UInt32 := do
  match args with
  | ["--dump-anchors"] =>
    IO.println (toJson DanishLaw.Rules.allRuleAnchors).pretty
    return 0
  | ["--test-thesis", path] =>
    let raw ← if path == "-" then (← IO.getStdin).readToEnd else IO.FS.readFile path
    match Json.parse raw with
    | .error err => throw <| IO.userError s!"Thesis JSON parse error in {path}: {err}"
    | .ok j =>
      match (fromJson? j : Except String DanishLaw.Policy.TaxPolicyThesis) with
      | .error err => throw <| IO.userError s!"Thesis schema error in {path}: {err}"
      | .ok thesis =>
        let res := DanishLaw.Policy.evaluateThesis thesis
        IO.println (toJson res).pretty
        return 0
  | ["--test-customs", path] =>
    let raw ← if path == "-" then (← IO.getStdin).readToEnd else IO.FS.readFile path
    match Json.parse raw with
    | .error err => throw <| IO.userError s!"Customs JSON parse error in {path}: {err}"
    | .ok j =>
      match (fromJson? j : Except String DanishLaw.Rules.Told.CustomsRepScenario) with
      | .error err => throw <| IO.userError s!"Customs schema error in {path}: {err}"
      | .ok scenario =>
        let res := DanishLaw.Rules.Told.evaluateScenario scenario
        IO.println (toJson res).pretty
        return 0
  | "--audit-json" :: paths =>
    if paths.isEmpty then
      IO.eprintln "Usage: danish-law --audit-json <corpus1.jsonl> [corpus2.jsonl ...]"
      return 1
    let acts ← loadCorpora paths
    let (summary, perAct) := summarizeCorpus acts
    let report : AuditReportJson := { summary := summary, perAct := perAct }
    IO.println (toJson report).compress
    return 0
  | "--audit" :: paths =>
    if paths.isEmpty then
      IO.eprintln "Usage: danish-law --audit <corpus1.jsonl> [corpus2.jsonl ...]"
      return 1
    let acts ← loadCorpora paths
    let (summary, perAct) := summarizeCorpus acts
    printHumanSummary summary perAct
    return 0
  | [] =>
    let defaultPath : System.FilePath := "data/corpus_statutes.jsonl"
    let acts ← loadCorpus defaultPath
    let (summary, perAct) := summarizeCorpus acts
    printHumanSummary summary perAct
    return 0
  | _ =>
    IO.eprintln "Usage: danish-law [--dump-anchors | --test-thesis <thesis.json> | --audit <corpus.jsonl...> | --audit-json <corpus.jsonl...>]"
    return 1
