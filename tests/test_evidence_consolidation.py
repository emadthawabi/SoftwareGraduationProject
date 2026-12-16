import copy
import unittest

from legal_rag.load import is_searchable
from legal_rag.reconcile_evidence import append_paragraph, build, replace_state_terms


class EvidenceConsolidationTests(unittest.TestCase):
    def fixture(self):
        legs = [{"maqam_id": n, "article_count": 194 if n == 8 else 0,
                 "superseded_by": None, "jurisdiction": "west_bank_and_gaza"}
                for n in [8, 1244, 1551]]
        units = [{"unit_id": f"maqam:8:art:{n}", "legislation": legs[0], "article_no": n,
                  "kind": "article", "article_suffix": "", "order": n,
                  "article_title": "Heading", "text": f"Unchanged provision {n}.",
                  "verification": "verified_html", "flags": ["amendment_pending"],
                  "needs_review": True} for n in range(1, 195)]
        for n, count in [(19, 2), (83, 2), (95, 3), (132, 3)]:
            units[n - 1]["text"] = "\n".join(f"{i}- Retained condition {i}." for i in range(1, count + 1))
        return units, legs

    def test_insertions_do_not_overwrite_ordinary_articles_or_commencement(self):
        original, legs = self.fixture()
        before = copy.deepcopy(original)
        units, legislation, substitutions = build(original, legs, {1244: "https://example.org/2022.pdf", 1551: "https://example.org/2023.pdf"})
        byid = {u["unit_id"]: u for u in units}
        self.assertEqual(original, before)
        self.assertEqual(len(units), 217)
        self.assertEqual(len(byid), 217)
        for n in [24, 194]:
            self.assertEqual(byid[f"maqam:8:art:{n}"]["text"], original[n - 1]["text"])
        self.assertIn("maqam:8:art:24:bis", byid)
        self.assertIn("maqam:8:art:131:bis", byid)
        self.assertNotEqual(byid["maqam:8:art:131"]["text"], byid["maqam:8:art:131:bis"]["text"])
        lm = {l["maqam_id"]: l for l in legislation}
        self.assertEqual(sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units), 196)
        self.assertEqual(substitutions, [])
        for n in [1244, 1551]:
            self.assertTrue(all(not is_searchable(u, lm[n]) for u in units if u["legislation"]["maqam_id"] == n))

    def test_retained_conditions_and_critical_2023_negation_survive(self):
        original, legs = self.fixture()
        units, _, _ = build(original, legs, {1244: "pdf2022", 1551: "pdf2023"})
        byid = {u["unit_id"]: u for u in units}
        for n in [19, 83, 95, 132]:
            self.assertTrue(byid[f"maqam:8:art:{n}"]["text"].startswith(original[n - 1]["text"] + "\n"))
        self.assertIn("ما كان يجوز", byid["maqam:8:art:130"]["text"])
        self.assertEqual(byid["maqam:8:art:130"]["historical_text"], original[129]["text"])
        self.assertEqual(byid["maqam:8:art:130"]["amendment_provenance"][0]["maqam_id"], 1551)

    def test_global_substitution_uses_longer_phrase_first(self):
        text = "رئيس السلطة الوطنية الفلسطينية؛ السلطة الوطنية الفلسطينية"
        result, count = replace_state_terms(text)
        self.assertEqual(result, "رئيس دولة فلسطين؛ دولة فلسطين")
        self.assertEqual(count, 2)
        self.assertEqual(replace_state_terms(result), (result, 0))

    def test_duplicate_additions_are_rejected(self):
        with self.assertRaises(ValueError):
            append_paragraph("1- First\n2- Existing", "2. Another", 2)
        with self.assertRaises(ValueError):
            append_paragraph("1- Already numbered", "2. Addition", 2, renumber=True)
