import DanishLaw

open DanishLaw
open DanishLaw.Verify

def main : IO Unit := do
  IO.println "=== lean-danish-law: Corpus Verification Summary ==="
  for act in corpus do
    let findings := auditAct corpus act
    let nValid := (findings.filter (·.status == .valid)).length
    let nCross := (findings.filter (·.ref.scope == .crossAct)).length
    let nExt := (findings.filter (fun f => f.status == .external || f.status == .externalOutOfCorpus)).length
    let nRep := (findings.filter (·.status == .targetRepealed)).length
    let nMiss := (findings.filter (·.status == .missing)).length
    let bodyNote := if act.hasBody then "" else " [pre-2007 meta-only]"
    IO.println s!"- {act.popularTitle} ({act.accessionNumber}){bodyNote}: {act.paragraffer.length} §§ | valid={nValid} crossAct={nCross} external={nExt} repealedTarget={nRep} missing={nMiss} postLBKAmendments={act.amendments.length}"

  let repFindings := allRepealedTargets corpus
  if !repFindings.isEmpty then
    IO.println "\nRepealed-target findings:"
    for f in repFindings do
      let tgt := f.ref.paragraf.getD "?"
      IO.println s!"  [{f.sourceAct}] § {f.sourceParagraf}, stk. {f.sourceStk} -> {f.ref.targetAct} § {tgt} (raw: {f.ref.raw})"

  let missFindings := allMissing corpus
  IO.println s!"\nTotal missing/dangling references: {missFindings.length}"
