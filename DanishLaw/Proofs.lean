/- Kernel-checked structural and cross-reference theorems across the Danish law corpus.
   Every theorem here is proved directly by the Lean 4 kernel (`by decide`).
-/
import DanishLaw.Corpus
import DanishLaw.Verify

namespace DanishLaw.Proofs

open DanishLaw
open DanishLaw.Verify

/-- Every Act in the corpus has unique `§` identifiers. -/
theorem all_acts_unique_paragraf_ids :
    corpus.all hasUniqueParagrafIds = true := by
  decide

/-- Every `§` listed in a `Kapitel` resolves inside its Act. -/
theorem all_acts_kapitel_index_complete :
    corpus.all kapitelIndexComplete = true := by
  decide

/-- Zero dangling/missing references across the entire 4-act corpus. -/
theorem corpus_no_missing_refs :
    (allMissing corpus).isEmpty = true := by
  decide

/-- Every cross-act citation between acts in the corpus resolves cleanly. -/
theorem corpus_cross_act_refs_valid :
    (crossActFindings corpus).all (fun f => f.status == .valid) = true := by
  decide

/-- Forvaltningsloven (LBK 433/2014) has zero missing and zero repealed-target refs. -/
theorem forvaltningsloven_clean :
    (missingInAct corpus Acts.Forvaltningsloven.act).isEmpty = true ∧
    (repealedTargetsInAct corpus Acts.Forvaltningsloven.act).isEmpty = true := by
  decide

/-- Offentlighedsloven (LBK 145/2020) has zero missing and zero repealed-target refs. -/
theorem offentlighedsloven_clean :
    (missingInAct corpus Acts.Offentlighedsloven.act).isEmpty = true ∧
    (repealedTargetsInAct corpus Acts.Offentlighedsloven.act).isEmpty = true := by
  decide

/-- Databeskyttelsesloven (LBK 289/2024) has zero missing and zero repealed-target refs. -/
theorem databeskyttelsesloven_clean :
    (missingInAct corpus Acts.Databeskyttelsesloven.act).isEmpty = true ∧
    (repealedTargetsInAct corpus Acts.Databeskyttelsesloven.act).isEmpty = true := by
  decide

/-- Straffeloven (LBK 1294/2025) has zero missing refs, and exactly 2 repealed-target
    range hits: `§ 93 b, stk. 2` and `§ 225, stk. 1` both cite `§§ 216-224`, which spans
    the repealed `§ 221` (`(Ophævet)`). -/
theorem straffeloven_repealed_range_findings :
    (missingInAct corpus Acts.Straffeloven.act).isEmpty = true ∧
    ((repealedTargetsInAct corpus Acts.Straffeloven.act).map fun f =>
      (f.sourceParagraf, f.sourceStk, f.ref.paragraf)) =
      [("93b", 2, some "221"), ("225", 1, some "221")] := by
  decide

/-- Grundloven (1953) is accurately tagged as pre-2007 metadata-only XML (`hasBody = false`). -/
theorem grundloven_metadata_only :
    Acts.Grundloven.act.hasBody = false ∧
    Acts.Grundloven.act.accessionNumber = "A19530016930" := by
  decide

end DanishLaw.Proofs
