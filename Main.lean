import DanishLaw

open DanishLaw
open DanishLaw.Verify

def main : IO Unit := do
  let summary := summarizeCorpus corpus
  let idx := buildCorpusIndex corpus
  IO.println "=== lean-danish-law: Full Danish Primary Statute Book (Phase 1) ==="
  IO.println s!"Statutes loaded       : {summary.totalActs} ({summary.actsWithBody} full LexDania XML, {summary.metaOnlyActs} pre-2007 meta-only)"
  IO.println s!"Chapters (Kapitler)   : {summary.totalKapitler}"
  IO.println s!"Paragraphs (§§)       : {summary.totalParagraffer}"
  IO.println s!"Subsections (Stk.)    : {summary.totalStykker}"
  IO.println s!"Post-LBK Amendments   : {summary.totalAmendments}"
  IO.println "-------------------------------------------------------------------"
  IO.println s!"Valid references      : {summary.validRefs} (incl. {summary.crossActRefs} cross-act)"
  IO.println s!"External references   : {summary.externalRefs} (+ {summary.externalOutOfCorpusRefs} meta-only/out-of-corpus)"
  IO.println s!"Repealed-target refs  : {summary.repealedTargetRefs}"
  IO.println s!"Missing/dangling refs : {summary.missingRefs}"
  IO.println "-------------------------------------------------------------------"
  IO.println "Iconic Acts Spot-Check:"
  let iconic := [
    Acts.Forvaltningsloven.act,
    Acts.Offentlighedsloven.act,
    Acts.Databeskyttelsesloven.act,
    Acts.Straffeloven.act,
    Acts.Grundloven.act
  ]
  for act in iconic do
    let findings := auditActIdx idx act
    let nValid := (findings.filter (·.status == .valid)).length
    let nCross := (findings.filter (·.ref.scope == .crossAct)).length
    let nRep := (findings.filter (·.status == .targetRepealed)).length
    let nMiss := (findings.filter (·.status == .missing)).length
    let note := if act.hasBody then "" else " [pre-2007 meta-only]"
    IO.println s!"- {act.popularTitle} ({act.slug} / {act.accessionNumber}){note}: {act.paragraffer.length} §§ | valid={nValid} crossAct={nCross} repealedTarget={nRep} missing={nMiss} postLBKAmendments={act.amendments.length}"
