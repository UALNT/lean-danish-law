#!/usr/bin/env python3
"""Unit and integration tests for lean-danish-law (Post-Opus Audit)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from eval_gold import evaluate_gold
from lex_dania import (
    DEFAULT_ACT_ALIASES,
    build_alias_table,
    expand_paragraf_range,
    extract_hjemmelslov_from_indledning,
    extract_references,
    normalize_kapitel_id,
    normalize_paragraf_id,
)

ROOT = Path(__file__).resolve().parent.parent


class TestDanishCitationGrammar(unittest.TestCase):
    def test_normalization(self) -> None:
        self.assertEqual(normalize_kapitel_id("Kapitel 8 b"), "8b")
        self.assertEqual(normalize_kapitel_id("12. kapitel"), "12")
        self.assertEqual(normalize_paragraf_id("§\xa09 a."), "9a")
        self.assertEqual(normalize_paragraf_id("§§ 28-30."), "28-30")
        self.assertEqual(expand_paragraf_range("19", "21"), ["19", "20", "21"])
        self.assertEqual(expand_paragraf_range("152c", "152f"), ["152c", "152d", "152e", "152f"])

    def test_no_word_bleed_into_paragraf_letter(self) -> None:
        refs = extract_references(
            "Bestemmelserne i § 3 gælder ikke for § 12 interne dokumenter.",
            "lta:2014:433",
            "4",
            DEFAULT_ACT_ALIASES,
        )
        pids = sorted(r.paragraf for r in refs if r.paragraf)
        self.assertEqual(pids, ["12", "3"])

    def test_cross_act_genitive_chain(self) -> None:
        text = "har tavshedspligt, jf. straffelovens § 152 og §§ 152 c-152 f, med hensyn til oplysninger"
        refs = extract_references(text, "lta:2014:433", "27", DEFAULT_ACT_ALIASES)
        self.assertTrue(all(r.scope == "crossAct" and r.target_doc_id == "lta:2025:1294" for r in refs))
        self.assertEqual(sorted(r.paragraf for r in refs), ["152", "152c", "152d", "152e", "152f"])

    def test_multi_number_external_statute_list_extracts_all_three(self) -> None:
        text = "tilladelse efter § 50, stk. 1, nr. 2, 3 og 5, i lov nr. 429 af 31. maj 2000 om behandling"
        refs = extract_references(text, "lta:2024:289", "47", DEFAULT_ACT_ALIASES)
        self.assertEqual(len(refs), 3)
        self.assertTrue(all(r.scope == "externalExplicit" and r.paragraf == "50" and r.stk == 1 for r in refs))
        self.assertEqual(sorted(r.nummer for r in refs), ["2", "3", "5"])

    def test_anaphoric_resolves_antecedent_or_flags_error(self) -> None:
        with_ant = "jf. lov om offentlighed i forvaltningen § 7, stk. 1, samt samme lovs § 28."
        refs = extract_references(with_ant, "lta:2014:433", "1", DEFAULT_ACT_ALIASES)
        by_par = {r.paragraf: (r.scope, r.target_doc_id) for r in refs}
        self.assertEqual(by_par["7"], ("crossAct", "lta:2020:145"))
        self.assertEqual(by_par["28"], ("crossAct", "lta:2020:145"))

        no_ant = "handlinger omfattet af samme lovs § 28."
        refs2 = extract_references(no_ant, "lta:2014:433", "1", DEFAULT_ACT_ALIASES)
        self.assertEqual(refs2[0].scope, "anaphoric")

    def test_unknown_statute_is_unresolved_alias_not_external(self) -> None:
        refs = extract_references("efter fiktivlovens § 12, stk. 2.", "lta:2014:433", "1", DEFAULT_ACT_ALIASES)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].scope, "unresolvedAlias")

    def test_historical_and_territorial_override(self) -> None:
        text = "efter den tidligere gældende § 131, stk. 2, og § 19, stk. 1, i udlændingeloven som sat i kraft for Færøerne ved kongelig anordning."
        refs = extract_references(text, "lta:2014:433", "1", DEFAULT_ACT_ALIASES)
        self.assertEqual(len(refs), 2)
        self.assertTrue(all(r.scope == "historicalOrTerritorial" for r in refs))

    def test_dynamic_alias_table_and_collision_reporting(self) -> None:
        index_path = ROOT / "data" / "statutes_index.json"
        if not index_path.exists():
            self.skipTest("statutes_index.json not present")
        entries = json.loads(index_path.read_text(encoding="utf-8"))
        aliases, collisions = build_alias_table(entries)
        self.assertGreater(len(aliases), 1500)
        self.assertIsInstance(collisions, dict)
        self.assertEqual(aliases.get("straffelovens"), "lta:2025:1294")
        self.assertEqual(aliases.get("forvaltningsloven"), "lta:2014:433")

    def test_gold_set_high_f1(self) -> None:
        res = evaluate_gold()
        self.assertGreaterEqual(res["precision"], 0.95)
        self.assertGreaterEqual(res["recall"], 0.95)
        self.assertGreaterEqual(res["f1"], 0.95)


class TestArtifactsAndArchitecture(unittest.TestCase):
    def test_zero_native_decide_in_lean_codebase(self) -> None:
        import re
        for lean_file in (ROOT / "DanishLaw").rglob("*.lean"):
            txt = lean_file.read_text(encoding="utf-8")
            code = re.sub(r"/-.*?-/", "", txt, flags=re.DOTALL)
            code = re.sub(r"--[^\n]*", "", code)
            self.assertNotIn("native_decide", code, f"Found native_decide tactic in {lean_file}")

    def test_bek_hjemmelslov_and_non_statute_refs_never_fall_back_to_internal(self) -> None:
        # In a BEK, `lovens § 5` resolves to hjemmelslov (not internal!), or unresolvedAlias if unknown
        refs_resolved = extract_references(
            "Afgørelser efter lovens § 5 kan påklages efter bekendtgørelsens § 12.",
            "bek:2025:100",
            "3",
            DEFAULT_ACT_ALIASES,
            is_bek=True,
            hjemmelslov_doc_id="lta:2014:433",
        )
        by_p = {r.paragraf: (r.scope, r.target_doc_id) for r in refs_resolved}
        self.assertEqual(by_p["5"], ("crossAct", "lta:2014:433"))
        self.assertEqual(by_p["12"], ("internal", "bek:2025:100"))

        refs_unres = extract_references(
            "Reglerne i § 5 i loven gælder tilsvarende.",
            "bek:2025:100",
            "3",
            DEFAULT_ACT_ALIASES,
            is_bek=True,
            hjemmelslov_doc_id=None,
        )
        self.assertEqual(refs_unres[0].scope, "unresolvedAlias")

        # In a LOV, `bekendtgørelsens § 4` must go to unresolvedAlias, NEVER internal!
        refs_lov = extract_references(
            "Overtrædelse af bekendtgørelsens § 4 straffes med bøde.",
            "lta:2014:433",
            "1",
            DEFAULT_ACT_ALIASES,
            is_bek=False,
        )
        self.assertEqual(refs_lov[0].scope, "unresolvedAlias")

        # Hjemmelslov extraction from Indledning (parenthesized short title + full title)
        import xml.etree.ElementTree as ET
        self.assertEqual(
            extract_hjemmelslov_from_indledning(
                ET.fromstring("<Indledning>I medfør af § 24, stk. 2, i forvaltningsloven, jf. lovbekendtgørelse nr. 433 af 22. april 2014, fastsættes:</Indledning>"),
                DEFAULT_ACT_ALIASES,
            ),
            "lta:2014:433",
        )
        self.assertEqual(
            extract_hjemmelslov_from_indledning(
                ET.fromstring("<Indledning>I medfør af § 10 i lov om offentlighed i forvaltningen (offentlighedsloven), fastsættes:</Indledning>"),
                DEFAULT_ACT_ALIASES,
            ),
            "lta:2020:145",
        )

    def test_pre2007_html_grundloven_parser(self) -> None:
        from pre2007_html import parse_pre2007_html

        gl_path = ROOT / "data" / "xml" / "grundloven.html"
        self.assertTrue(gl_path.exists(), "data/xml/grundloven.html starter copy missing")
        kaps, pars, _, dups, has_body = parse_pre2007_html(
            gl_path.read_text(encoding="utf-8"),
            doc_id="lta:1953:169",
            aliases=DEFAULT_ACT_ALIASES,
            is_bek=False,
        )
        self.assertTrue(has_body)
        self.assertEqual(len(kaps), 11)
        self.assertEqual(len(pars), 89)
        self.assertEqual(dups, [])
        # § 75 had inline `Stk. 2.` merged inside a single <P> in Retsinformation's HTML
        p75 = [p for p in pars if p.id == "75"][0]
        self.assertEqual([s.num for s in p75.stykker], [1, 2])

    def test_eu_celex_artikel_extraction(self) -> None:
        from lex_dania import _pair_to_celex, detect_eu_celex_in_context

        # Opus R3 #3: NEVER swap year & number for old `(EF) nr. N/YYYY` or `(EØF) nr. N/YY` regulations!
        self.assertEqual(_pair_to_celex("R", "1998", "2006", has_nr=True, org="EF"), "32006R1998")
        self.assertEqual(_pair_to_celex("R", "95", "93", has_nr=True, org="EØF"), "31993R0095")
        self.assertEqual(_pair_to_celex("R", "2016", "679", has_nr=False, org="EU"), "32016R0679")
        self.assertEqual(_pair_to_celex("R", "575", "2013", has_nr=True, org="EU"), "32013R0575")
        self.assertEqual(_pair_to_celex("L", "2013", "36"), "32013L0036")
        self.assertEqual(_pair_to_celex("L", "2022", "2523"), "32022L2523")

        # Opus R3 #4: Explicit trailing `i <non-EU>` or `i denne forordning` MUST block preceding look-back!
        self.assertIsNone(
            detect_eu_celex_in_context(
                "artikel 107 i TEUF og ",
                " i Den Europæiske Menneskerettighedskonvention",
            )
        )
        self.assertEqual(
            detect_eu_celex_in_context(
                "artikel 4 i forordning (EU) nr. 575/2013 og ",
                " i denne forordning",
            ),
            "__SELF__",
        )

        refs = extract_references(
            "Behandling efter databeskyttelsesforordningens artikel 6, stk. 1, litra a, og artikel 107, stk. 1, i TEUF samt artikel 92, stk. 1, i forordning (EU) nr. 575/2013 og artikel 8 i Den Europæiske Menneskerettighedskonvention.",
            "lta:2024:289",
            "6",
            DEFAULT_ACT_ALIASES,
        )
        by_target = {(r.target_doc_id, r.paragraf, r.stk, r.nummer): r.scope for r in refs}
        self.assertEqual(by_target.get(("celex:32016R0679", "6", 1, "a")), "crossAct")
        self.assertEqual(by_target.get(("celex:12016E/TXT", "107", 1, None)), "crossAct")
        self.assertEqual(by_target.get(("celex:32013R0575", "92", 1, None)), "crossAct")
        # ECHR Art. 8 must NEVER be hijacked by preceding CRR/TFEU!
        self.assertNotIn(("celex:12016E/TXT", "8", None, None), by_target)
        self.assertNotIn(("celex:32013R0575", "8", None, None), by_target)

    def test_phase5_f1_f2_f4_f5_outputs_and_bill_linter(self) -> None:
        import csv as _csv
        from lint_bill import DEMO_BILL, lint_bill_text, parse_draft_bill_text
        from export_faults import build_lookup, load_corpora

        for rel in (
            "results/repealed-target-refs.csv",
            "results/missing-refs.csv",
            "results/eu-cross-links.csv",
            "results/f1-precision-sample.csv",
            "results/f1-precision-verdicts.json",
            "results/f2-definitions.csv",
            "results/f2-bek-shadowing.csv",
            "results/f4-traced.csv",
            "results/f5-bills-summary.json",
        ):
            p = ROOT / rel
            self.assertTrue(p.exists() and p.stat().st_size > 100, f"Missing or empty {rel}")

        # Opus R3 #9 & #11: Recompute precision from verdicts AND verify 1-to-1 sample_id + row_fingerprint match with CSV!
        with (ROOT / "results" / "f1-precision-sample.csv").open("r", encoding="utf-8") as _fh:
            csv_rows = list(_csv.DictReader(_fh))
        verdicts_doc = json.loads((ROOT / "results" / "f1-precision-verdicts.json").read_text(encoding="utf-8"))
        vlist = verdicts_doc["verdicts"]
        self.assertEqual(len(csv_rows), 200)
        self.assertEqual(len(vlist), 200)
        for crow, vrow in zip(csv_rows, vlist):
            self.assertEqual(crow["sample_id"], vrow["sample_id"])
            self.assertEqual(crow["row_fingerprint"], vrow["row_fingerprint"])
        recomputed_tp = sum(1 for v in vlist if v["verdict"] == "TP")
        recomputed_prec = recomputed_tp / len(vlist)
        self.assertAlmostEqual(recomputed_prec, verdicts_doc["unweighted_precision"], places=3)
        self.assertGreaterEqual(recomputed_prec, 0.90)

        # Opus R3 #13: verify all Danish repeal phrasings
        _, reps = parse_draft_bill_text(
            "§ 1.\nI forvaltningsloven foretages følgende ændringer:\n"
            "1. I § 27 ophæves stk. 3.\n"
            "2. §§ 28-29 ophæves.\n"
            "3. Kapitel 4 ophæves.\n"
        )
        rep_set = {(k, tid, s) for _, k, tid, s in reps}
        self.assertIn(("paragraf", "27", 3), rep_set)
        self.assertIn(("paragraf", "28", None), rep_set)
        self.assertIn(("paragraf", "29", None), rep_set)
        self.assertIn(("kapitel", "4", None), rep_set)

        # Verify F5 bill linter catches exact targets (Opus R3 #24) + unresolved amended act (Opus R3 #13)
        stat_idx = json.loads((ROOT / "data" / "statutes_index.json").read_text(encoding="utf-8"))
        aliases, _ = build_alias_table(stat_idx)
        acts, _ = load_corpora()
        lookup = build_lookup(acts)
        rep = lint_bill_text(DEMO_BILL, "Demo", acts, lookup, aliases)
        err_targets = {(f["targetDocId"], f["status"], f["detail"]) for f in rep["issues"] if f["severity"] == "ERROR"}
        self.assertIn(("lta:2014:433", "missing", "missing_par:99"), err_targets)
        self.assertIn(("celex:32016R0679", "missing", "missing_par:999"), err_targets)
        self.assertIn(("lta:2026:953", "repealed", "paragraf_repealed"), err_targets)
        self.assertEqual(len(rep["repealBlastRadius"]), 1)
        min_blast = 20 if (ROOT / "data" / "corpus_bekendtgorelser.jsonl").exists() else 2
        self.assertGreaterEqual(rep["repealBlastRadius"][0]["brokenInboundCount"], min_blast)

        rep_unres = lint_bill_text(
            "§ 1.\nI fiktivloven foretages følgende ændringer:\n1. § 5 ophæves.\n",
            "UnresTest", acts, lookup, aliases,
        )
        self.assertTrue(any(f["detail"] == "unresolved_amended_act" for f in rep_unres["issues"]))

    def test_corpus_jsonl_and_audit_exist(self) -> None:
        self.assertTrue((ROOT / "data" / "corpus_statutes.jsonl").exists())
        self.assertTrue((ROOT / "data" / "corpus_eu.jsonl").exists())
        audit = json.loads((ROOT / "reports" / "audit.json").read_text(encoding="utf-8"))
        s = audit["summary"]
        self.assertGreaterEqual(s["totalExtractedRefs"], 158000)
        self.assertGreaterEqual(s["validRefs"], 149000)
        p2 = ROOT / "reports" / "audit_phase2_summary.json"
        self.assertTrue(p2.exists())
        s2 = json.loads(p2.read_text(encoding="utf-8"))["summary"]
        self.assertGreaterEqual(s2["totalActs"], 10200)
        self.assertGreaterEqual(s2["validRefs"], 335000)


if __name__ == "__main__":
    unittest.main()
