/- Typed Lean registry of ALL F6 rule provenance anchors.
   Exported directly as JSON by `lake exe danish-law --dump-anchors` so CI verifies anchors
   via Lean's own typechecker instead of a fragile regex over `.lean` source files (fixes M7).
-/
import DanishLaw.Rules.Inhabilitet
import DanishLaw.Rules.Straffeloven
import DanishLaw.Rules.Grundloven

namespace DanishLaw.Rules

open DanishLaw

def allRuleAnchors : List SourceAnchor :=
  Inhabilitet.sourceAnchors ++ Straffeloven.sourceAnchors ++ Grundloven.sourceAnchors

theorem all_rule_modules_have_anchors :
    !Inhabilitet.sourceAnchors.isEmpty ∧
    !Straffeloven.sourceAnchors.isEmpty ∧
    !Grundloven.sourceAnchors.isEmpty := by
  decide

end DanishLaw.Rules
