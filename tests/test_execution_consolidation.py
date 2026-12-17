import copy
import unittest

from legal_rag.load import is_searchable
from legal_rag.reconcile_execution import build, paragraph_bounds, repeal_nested_item


class ExecutionConsolidationTests(unittest.TestCase):
    def fixture(self):
        legs = [{"maqam_id": n, "article_count": 172 if n == 3 else 23 if n == 1247 else 0,
                 "superseded_by": 1373 if n == 1247 else None,
                 "jurisdiction": "west_bank_and_gaza"} for n in [3, 1247, 1813, 352, 1345]]
        by_leg = {l["maqam_id"]: l for l in legs}
        units = [{"unit_id": f"maqam:3:art:{n}", "legislation": by_leg[3], "article_no": n,
                  "kind": "article", "article_title": "Heading", "text": f"Original provision {n}.",
                  "order": n, "verification": "verified_html", "article_status": "effective",
                  "flags": ["staging_only"], "needs_review": True} for n in range(1, 173)]
        for n, count in [(2, 4), (9, 3), (10, 4), (30, 2), (34, 2), (85, 4), (125, 3), (155, 3)]:
            units[n - 1]["text"] = "\n".join(f"{i}- Original condition {i}." for i in range(1, count + 1))
        units[33]["article_status"] = "repealed"  # Incorrect draft whole-article classification.
        units[155]["text"] = "Intro\n1- Retained first\n2- Retained parent\nأ) Retained A\nب) Retained B\nج) Repealed C"
        units[5]["text"] = "قاضي التنفيذ applies an unchanged rule."
        for n in range(1, 24):
            units.append({"unit_id": f"maqam:1247:art:{n}", "legislation": by_leg[1247],
                          "kind": "article", "article_no": n, "text": f"Historical replacement {n}",
                          "flags": ["staging_only"], "article_status": "repealed", "needs_review": True})
        return units, legs

    def test_partial_repeals_preserve_unaffected_paragraphs_and_nested_conditions(self):
        original, legs = self.fixture()
        units, _, _ = build(original, legs, {n: f"pdf{n}" for n in [1813, 352, 1345]})
        current = {u["unit_id"]: u for u in units}
        self.assertEqual(current["maqam:3:art:34"]["text"], "2- Original condition 2.")
        self.assertEqual(current["maqam:3:art:34"]["article_status"], "partially_repealed")
        text = current["maqam:3:art:156"]["text"]
        self.assertIn("1- Retained first", text)
        self.assertIn("أ) Retained A", text)
        self.assertIn("ب) Retained B", text)
        self.assertNotIn("ج) Repealed C", text)
        for n, first in [(9, 1), (10, 2), (30, 1), (155, 2)]:
            self.assertIn(f"{first}- Original condition {first}.", current[f"maqam:3:art:{n}"]["text"])
        self.assertEqual(current["maqam:3:art:6"]["text"], original[5]["text"])

    def test_insertions_transitions_and_archival_exclusion_have_distinct_identities(self):
        original, legs = self.fixture()
        saved = copy.deepcopy(original)
        units, legislation, _ = build(original, legs, {n: f"pdf{n}" for n in [1813, 352, 1345]})
        self.assertEqual(original, saved)
        byid = {u["unit_id"]: u for u in units}
        self.assertEqual(len(units), 235)
        self.assertEqual(len(byid), 235)
        for n in [164, 172]:
            self.assertEqual(byid[f"maqam:3:art:{n}"]["text"], original[n - 1]["text"])
        for n in [164, 165]:
            self.assertIn(f"maqam:3:art:{n}:bis", byid)
        for n in [28, 31, 33]:
            self.assertEqual(byid[f"maqam:3:art:{n}"]["text"], "")
            self.assertEqual(byid[f"maqam:3:art:{n}"]["historical_text"], original[n - 1]["text"])
        lm = {l["maqam_id"]: l for l in legislation}
        active = [u for u in units if is_searchable(u, lm[u["legislation"]["maqam_id"]])]
        self.assertEqual(len(active), 174)
        self.assertEqual({u["article_no"] for u in active if u["legislation"]["maqam_id"] == 1813}, {29, 30, 32})
        self.assertFalse(any(u["legislation"]["maqam_id"] in {1247, 352, 1345} for u in active))
        self.assertFalse(any(u["legislation"]["maqam_id"] == 1373 for u in units))

    def test_missing_or_duplicate_partial_repeal_boundaries_are_rejected(self):
        for text in ["Missing paragraph", "2- First\n2- Duplicate"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                paragraph_bounds(text, 2)
        with self.assertRaises(ValueError):
            repeal_nested_item("1- First\n2- Parent\nأ) A\nب) B", 2, "ج")

    def test_two_year_period_retains_explicit_transition_as_a_searchable_source(self):
        original, legs = self.fixture()
        units, _, _ = build(original, legs, {n: f"pdf{n}" for n in [1813, 352, 1345]})
        byid = {u["unit_id"]: u for u in units}
        self.assertTrue(byid["maqam:3:art:165"]["text"].startswith("1. " + original[164]["text"]))
        self.assertEqual(byid["maqam:3:art:165"]["related_transition_source"]["unit_id"], "maqam:1813:art:29")
        self.assertIn("إلا من تاريخ العمل به", byid["maqam:1813:art:29"]["text"])
        self.assertEqual(byid["maqam:1813:art:29"]["article_status"], "effective_transitional_provision")
