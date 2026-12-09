/- Pure Lean 4 kernel soundness proofs for `DanishLaw.Verify` (fixes Opus N7).
   Proves genuine target-existence & non-repealed soundness properties of `checkReferenceIdx`
   universally over ALL corpora and references (zero `native_decide`).
-/
import DanishLaw.Verify

namespace DanishLaw.VerifyProofs

open DanishLaw
open DanishLaw.Verify

/-- Soundness for `.paragraf` targets: if `checkReferenceIdx idx ref = .valid`, then
    the target Act exists in `idx` with `hasBody = true`, `ref.paragraf = some pid`,
    and the target `Paragraf` exists in `idx` and is NOT repealed. -/
theorem valid_paragraf_implies_exists_and_active
    (idx : CorpusIndex) (ref : Reference)
    (hkind : ref.targetKind = .paragraf)
    (hval : checkReferenceIdx idx ref = .valid) :
    ∃ (tgt : ActIndex) (pid : String) (p : Paragraf),
      idx[ref.targetDocId]? = some tgt ∧
      tgt.act.hasBody = true ∧
      ref.paragraf = some pid ∧
      tgt.paragraffer[pid]? = some p ∧
      p.repealed = false := by
  unfold checkReferenceIdx at hval
  cases hscope : ref.scope <;> simp [hscope, hkind] at hval
  all_goals
    cases hact : idx[ref.targetDocId]? with
    | none => simp [hact] at hval
    | some tgt =>
      simp [hact] at hval
      cases hbody : tgt.act.hasBody with
      | false => simp [hbody] at hval
      | true =>
        simp [hbody] at hval
        cases hpid : ref.paragraf with
        | none => simp [hpid] at hval
        | some pid =>
          simp [hpid] at hval
          cases hp : tgt.paragraffer[pid]? with
          | none => simp [hp] at hval
          | some p =>
            simp [hp] at hval
            cases hrep : p.repealed with
            | true => simp [hrep] at hval
            | false => exact ⟨tgt, pid, p, rfl, hbody, rfl, hp, hrep⟩

/-- Soundness for `.stk` targets: if `checkReferenceIdx idx ref = .valid`, then both the
    target `Paragraf` AND the target `Stk` exist in `idx` and neither is repealed. -/
theorem valid_stk_implies_exists_and_active
    (idx : CorpusIndex) (ref : Reference)
    (hkind : ref.targetKind = .stk)
    (hval : checkReferenceIdx idx ref = .valid) :
    ∃ (tgt : ActIndex) (pid : String) (snum : Nat) (p : Paragraf) (s : Stk),
      idx[ref.targetDocId]? = some tgt ∧
      tgt.act.hasBody = true ∧
      ref.paragraf = some pid ∧
      ref.stk = some snum ∧
      tgt.paragraffer[pid]? = some p ∧
      p.repealed = false ∧
      findStk p snum = some s ∧
      s.repealed = false := by
  unfold checkReferenceIdx at hval
  cases hscope : ref.scope <;> simp [hscope, hkind] at hval
  all_goals
    cases hact : idx[ref.targetDocId]? with
    | none => simp [hact] at hval
    | some tgt =>
      simp [hact] at hval
      cases hbody : tgt.act.hasBody with
      | false => simp [hbody] at hval
      | true =>
        simp [hbody] at hval
        cases hpid : ref.paragraf with
        | none => simp [hpid] at hval
        | some pid =>
          cases hsnum : ref.stk with
          | none => simp [hpid, hsnum] at hval
          | some snum =>
            simp [hpid, hsnum] at hval
            cases hp : tgt.paragraffer[pid]? with
            | none => simp [hp] at hval
            | some p =>
              simp [hp] at hval
              cases hprep : p.repealed with
              | true => simp [hprep] at hval
              | false =>
                simp [hprep] at hval
                cases hs : findStk p snum with
                | none => simp [hs] at hval
                | some s =>
                  simp [hs] at hval
                  cases hsrep : s.repealed with
                  | true => simp [hsrep] at hval
                  | false => exact ⟨tgt, pid, snum, p, s, rfl, hbody, rfl, rfl, hp, hprep, hs, hsrep⟩

/-- Soundness for `.nummer` / `.litra` targets: `.valid` guarantees an active (non-repealed)
    `Paragraf`, `Stk`, AND `Underpunkt` (verifies M3 fix). -/
theorem valid_nummer_implies_active_underpunkt
    (idx : CorpusIndex) (ref : Reference)
    (hkind : ref.targetKind = .nummer)
    (hval : checkReferenceIdx idx ref = .valid) :
    ∃ (tgt : ActIndex) (pid lbl : String) (snum : Nat) (p : Paragraf) (s : Stk) (u : Underpunkt),
      idx[ref.targetDocId]? = some tgt ∧
      tgt.act.hasBody = true ∧
      ref.paragraf = some pid ∧
      ref.stk = some snum ∧
      ref.nummer = some lbl ∧
      tgt.paragraffer[pid]? = some p ∧
      p.repealed = false ∧
      findStk p snum = some s ∧
      s.repealed = false ∧
      findUnderpunkt s lbl = some u ∧
      u.repealed = false := by
  unfold checkReferenceIdx at hval
  cases hscope : ref.scope <;> simp [hscope, hkind] at hval
  all_goals
    cases hact : idx[ref.targetDocId]? with
    | none => simp [hact] at hval
    | some tgt =>
      simp [hact] at hval
      cases hbody : tgt.act.hasBody with
      | false => simp [hbody] at hval
      | true =>
        simp [hbody] at hval
        cases hpid : ref.paragraf with
        | none => simp [hpid] at hval
        | some pid =>
          cases hsnum : ref.stk with
          | none => simp [hpid, hsnum] at hval
          | some snum =>
            cases hlbl : ref.nummer with
            | none => simp [hpid, hsnum, hlbl] at hval
            | some lbl =>
              simp [hpid, hsnum, hlbl] at hval
              cases hp : tgt.paragraffer[pid]? with
              | none => simp [hp] at hval
              | some p =>
                simp [hp] at hval
                cases hprep : p.repealed with
                | true => simp [hprep] at hval
                | false =>
                  simp [hprep] at hval
                  cases hs : findStk p snum with
                  | none => simp [hs] at hval
                  | some s =>
                    simp [hs] at hval
                    cases hsrep : s.repealed with
                    | true => simp [hsrep] at hval
                    | false =>
                      simp [hsrep] at hval
                      cases hu : findUnderpunkt s lbl with
                      | none => simp [hu] at hval
                      | some u =>
                        simp [hu] at hval
                        cases hurep : u.repealed with
                        | true => simp [hurep] at hval
                        | false => exact ⟨tgt, pid, lbl, snum, p, s, u, rfl, hbody, rfl, rfl, rfl, hp, hprep, hs, hsrep, hu, hurep⟩

/-- Error-bucket preservation: `.unresolvedAlias` and `.anaphoric` can NEVER verify as `.valid`. -/
theorem error_buckets_never_valid (idx : CorpusIndex) (ref : Reference)
    (h : ref.scope = .unresolvedAlias ∨ ref.scope = .anaphoric) :
    checkReferenceIdx idx ref ≠ .valid := by
  rcases h with h | h <;> simp [checkReferenceIdx, h]

end DanishLaw.VerifyProofs
