#!/usr/bin/env python3
"""Unit and integration tests for the lean-danish-law pipeline."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from generate import audit_corpus
from lex_dania import (
    expand_paragraf_range,
    extract_references,
    normalize_kapitel_id,
    normalize_paragraf_id,
    parse_lexdania_xml,
)

ROOT = Path(__file__).resolve().parent.parent
XML_DIR = ROOT / "data" / "xml"


class TestDanishCitationGrammar(unittest.TestCase):
    def test_normalization(self) -> None:
        self.assertEqual(normalize_kapitel_id("Kapitel 8 b"), "8b")
        self.assertEqual(normalize_kapitel_id("12. kapitel"), "12")
        self.assertEqual(normalize_paragraf_id("§\xa09 a."), "9a")
        self.assertEqual(normalize_paragraf_id("§§ 28-30."), "28-30")
        self.assertEqual(expand_paragraf_range("19", "21"), ["19", "20", "21"])
        self.assertEqual(expand_paragraf_range("152c", "152f"), ["152c", "152d", "152e", "152f"])

    def test_no_word_bleed_into_paragraf_letter(self) -> None:
        refs = extract_references("Bestemmelserne i § 3 gælder ikke for § 12 interne dokumenter.", "forvaltningsloven", "4")
        pids = sorted(r.paragraf for r in refs if r.paragraf)
        self.assertEqual(pids, ["12", "3"])

    def test_cross_act_genitive_chain(self) -> None:
        text = "har tavshedspligt, jf. straffelovens § 152 og §§ 152 c-152 f, med hensyn til oplysninger"
        refs = extract_references(text, "forvaltningsloven", "27")
        self.assertTrue(all(r.scope == "cross_act" and r.target_act == "straffeloven" for r in refs))
        self.assertEqual(sorted(r.paragraf for r in refs), ["152", "152c", "152d", "152e", "152f"])

    def test_external_trailing_statute_list(self) -> None:
        text = "tilladelse efter § 50, stk. 1, nr. 2, 3 og 5, i lov nr. 429 af 31. maj 2000 om behandling"
        refs = extract_references(text, "databeskyttelsesloven", "47")
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].scope, "external")
        self.assertEqual(refs[0].paragraf, "50")

    def test_self_stk_reference(self) -> None:
        text = "Afgørelser efter stk. 1, nr. 2, kan påklages."
        refs = extract_references(text, "forvaltningsloven", "10")
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].scope, "internal")
        self.assertEqual(refs[0].paragraf, "10")
        self.assertEqual(refs[0].stk, 1)
        self.assertEqual(refs[0].nummer, "2")


class TestLiveCorpusIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        manifest = json.loads((XML_DIR / "manifest.json").read_text(encoding="utf-8"))
        cls.acts = [
            parse_lexdania_xml(XML_DIR / m["file"], m["slug"], m["module"], m["eli_used"])
            for m in manifest
        ]
        cls.by_slug = {a.slug: a for a in cls.acts}
        cls.stats, cls.findings = audit_corpus(cls.acts)

    def test_grundloven_pre2007_meta_only(self) -> None:
        gl = self.by_slug["grundloven"]
        self.assertFalse(gl.has_body)
        self.assertEqual(gl.accession_number, "A19530016930")

    def test_unique_paragraf_ids_in_all_acts(self) -> None:
        for act in self.acts:
            ids = [p.id for p in act.paragraffer]
            self.assertEqual(len(ids), len(set(ids)), f"Duplicate § id in {act.slug}")

    def test_zero_missing_refs(self) -> None:
        missing = [f for f in self.findings if f[4] == "missing"]
        self.assertEqual(missing, [])

    def test_straffeloven_repealed_range_findings(self) -> None:
        rep = [(f[0], f[1], f[2], f[3].paragraf) for f in self.findings if f[4] == "targetRepealed"]
        self.assertEqual(
            rep,
            [
                ("straffeloven", "93b", 2, "221"),
                ("straffeloven", "225", 1, "221"),
            ],
        )

    def test_generated_lean_files_exist(self) -> None:
        for act in self.acts:
            p = ROOT / "DanishLaw" / "Acts" / f"{act.module_name}.lean"
            self.assertTrue(p.exists(), f"Missing generated Lean file: {p}")
            content = p.read_text(encoding="utf-8")
            self.assertGreater(len(content), 200)
            self.assertNotIn(",\n]", content, f"Trailing comma in Lean list literal: {p}")
        self.assertTrue((ROOT / "DanishLaw" / "Corpus.lean").exists())
        self.assertTrue((ROOT / "reports" / "audit.md").exists())


if __name__ == "__main__":
    unittest.main()
