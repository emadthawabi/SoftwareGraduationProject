"""Regression checks for replacement, partial amendment, insertion and repeal."""

import unittest
from pathlib import Path

from legal_rag.load import read_jsonl, is_searchable
from legal_rag.procedure_2024_text import BODIES, PAGES, act_text
from legal_rag.reconcile_procedure import DOMAIN, reconcile, replace_from


class ProcedureTests(unittest.TestCase):
    def test_transcription_coverage_and_replacement_boundaries(self):
        self.assertEqual(set(BODIES), set(range(1, 41)))
        self.assertEqual(set(PAGES), set(BODIES))
        self.assertIn("(16) مكرر", act_text(11))
        self.assertIn("(125) مكرر", act_text(27))
        self.assertEqual(replace_from("1- Retained\n2- Old", 2, "2. New"), "1- Retained\n2. New")
        with self.assertRaises(ValueError):
            replace_from("Old", 2, "New")

    def test_local_consolidation_preserves_ordinary_articles_and_applies_known_changes(self):
        root = Path(__file__).resolve().parents[1]
        corpus = root / "data/corpus" / DOMAIN
        baseline = corpus / "units.before-source-audit.jsonl"
        if not baseline.exists():
            self.skipTest("Local source evidence not supplied")
        original = read_jsonl(baseline)
        legs, rows = reconcile(root, original, read_jsonl(corpus / "legislation.jsonl"))
        by = {u["unit_id"]: u for u in rows}
        base = {u["unit_id"]: u for u in original}
        self.assertEqual(len(rows), 359)
        self.assertEqual(by["maqam:4:art:125"]["text"], base["maqam:4:art:125"]["text"])
        self.assertEqual(by["maqam:4:art:9"]["text"], BODIES[5])
        self.assertEqual(by["maqam:4:art:16:bis"]["text"], BODIES[11])
        self.assertEqual(by["maqam:4:art:125:bis"]["text"], BODIES[27])
        self.assertEqual(by["maqam:4:art:8"]["text"].split("\n")[0], base["maqam:4:art:8"]["text"].split("\n")[0])
        self.assertIn("3.", by["maqam:4:art:84"]["text"])
        self.assertIn("عشرة آلاف", by["maqam:4:art:38"]["text"])
        for n in [10, 11, 120, 241, *range(283, 292)]:
            self.assertEqual(by[f"maqam:4:art:{n}"]["article_status"], "repealed")
            self.assertFalse(is_searchable(by[f"maqam:4:art:{n}"], legs[0]))
        lookup = {l["maqam_id"]: l for l in legs}
        active = [u for u in rows if is_searchable(u, lookup[u["legislation"]["maqam_id"]])]
        self.assertEqual(len(active), 282)
        self.assertTrue(all(u["legislation"]["maqam_id"] == 4 for u in active))
        for u in active:
            self.assertNotIn("current_law_review", u["flags"])
            if "محكمة النقض" in u["text"]:
                self.assertEqual(u["text"].count("محكمة النقض"), u["text"].count("المحكمة العليا/ محكمة النقض"))
        self.assertEqual(reconcile(root, original, legs), (legs, rows))


if __name__ == "__main__":
    unittest.main()
