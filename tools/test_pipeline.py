#!/usr/bin/env python3
"""Unit and integration tests for the full Phase 1 lean-danish-law pipeline."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from lex_dania import (
    DEFAULT_ACT_ALIASES,
    build_alias_table,
    expand_paragraf_range,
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
            "forvaltningsloven",
            "4",
            DEFAULT_ACT_ALIASES,
        )
        pids = sorted(r.paragraf for r in refs if r.paragraf)
        self.assertEqual(pids, ["12", "3"])

    def test_cross_act_genitive_chain(self) -> None:
        text = "har tavshedspligt, jf. straffelovens § 152 og §§ 152 c-152 f, med hensyn til oplysninger"
        refs = extract_references(text, "forvaltningsloven", "27", DEFAULT_ACT_ALIASES)
        self.assertTrue(all(r.scope == "cross_act" and r.target_act == "straffeloven" for r in refs))
        self.assertEqual(sorted(r.paragraf for r in refs), ["152", "152c", "152d", "152e", "152f"])

    def test_external_trailing_statute_list(self) -> None:
        text = "tilladelse efter § 50, stk. 1, nr. 2, 3 og 5, i lov nr. 429 af 31. maj 2000 om behandling"
        refs = extract_references(text, "databeskyttelsesloven", "47", DEFAULT_ACT_ALIASES)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].scope, "external")
        self.assertEqual(refs[0].paragraf, "50")

    def test_self_stk_reference(self) -> None:
        text = "Afgørelser efter stk. 1, nr. 2, kan påklages."
        refs = extract_references(text, "forvaltningsloven", "10", DEFAULT_ACT_ALIASES)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].scope, "internal")
        self.assertEqual(refs[0].paragraf, "10")
        self.assertEqual(refs[0].stk, 1)
        self.assertEqual(refs[0].nummer, "2")

    def test_coordinated_stk_chain_binds_to_preceding_paragraf(self) -> None:
        text = "Afgørelsen træffes jf. § 10, stk. 3, 2. pkt., og stk. 10."
        refs = extract_references(text, "forvaltningsloven", "12", DEFAULT_ACT_ALIASES)
        self.assertEqual(sorted((r.paragraf, r.stk) for r in refs), [("10", 3), ("10", 10)])

    def test_non_genitive_lov_om_and_anaphoric_refs(self) -> None:
        text = "jf. lov om offentlighed i forvaltningen § 7, stk. 1, samt samme lovs § 28 og borgerlig straffelovs § 60."
        refs = extract_references(text, "forvaltningsloven", "1", DEFAULT_ACT_ALIASES)
        by_par = {r.paragraf: (r.scope, r.target_act) for r in refs}
        self.assertEqual(by_par["7"], ("cross_act", "offentlighedsloven"))
        self.assertEqual(by_par["28"][0], "external")
        self.assertEqual(by_par["60"], ("cross_act", "straffeloven"))

    def test_historical_and_territorial_override_tagged_external(self) -> None:
        text = "efter den tidligere gældende § 131, stk. 2, og § 19, stk. 1, i udlændingeloven som sat i kraft for Færøerne ved kongelig anordning."
        refs = extract_references(text, "forvaltningsloven", "1", DEFAULT_ACT_ALIASES)
        self.assertTrue(all(r.scope == "external" for r in refs))

    def test_dynamic_alias_table(self) -> None:
        index_path = ROOT / "data" / "statutes_index.json"
        if not index_path.exists():
            self.skipTest("statutes_index.json not present")
        entries = json.loads(index_path.read_text(encoding="utf-8"))
        aliases = build_alias_table(entries)
        self.assertGreater(len(aliases), 1500)
        self.assertEqual(aliases.get("straffelovens"), "lta_2025_1294")
        self.assertEqual(aliases.get("forvaltningsloven"), "lta_2014_433")


class TestGeneratedArtifacts(unittest.TestCase):
    def test_lean_shards_and_no_trailing_commas(self) -> None:
        shards = sorted((ROOT / "DanishLaw" / "Statutes").glob("Batch*.lean"))
        self.assertEqual(len(shards), 64)
        for s in shards:
            txt = s.read_text(encoding="utf-8")
            self.assertNotIn(",\n]", txt, f"Trailing comma in {s}")

    def test_audit_report_totals(self) -> None:
        audit_json = ROOT / "reports" / "audit.json"
        self.assertTrue(audit_json.exists())
        data = json.loads(audit_json.read_text(encoding="utf-8"))
        totals = data["totals"]
        self.assertGreaterEqual(totals["totalActs"], 1500)
        self.assertGreaterEqual(totals["totalParagraffer"], 45000)
        self.assertGreaterEqual(totals["validRefs"], 120000)
        self.assertGreaterEqual(totals["crossActRefs"], 13000)


if __name__ == "__main__":
    unittest.main()
