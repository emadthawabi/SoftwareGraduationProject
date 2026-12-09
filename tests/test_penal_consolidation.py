import unittest

from legal_rag.reconcile_penal import replace_paragraph, split_insertions


class PenalConsolidationTests(unittest.TestCase):
    def test_partial_amendment_preserves_other_paragraphs_and_heading(self):
        original = "Heading\n1- Old first condition.\n2- Old second condition.\n3- Retained third.\n4- Retained fourth."
        changed = replace_paragraph(original, 1, "1. New first condition.")
        changed = replace_paragraph(changed, 2, "2. New second condition.")
        self.assertTrue(changed.startswith("Heading\n1. New first condition.\n2. New second condition."))
        self.assertTrue(changed.endswith("3- Retained third.\n4- Retained fourth."))
        self.assertIn("Old first condition", original)

    def test_missing_or_duplicate_replacement_boundary_is_rejected(self):
        for text in ["No paragraph marker", "1- First\n1- Duplicate"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                replace_paragraph(text, 1, "1. Replacement")

    def test_inserted_letter_identity_keeps_nested_conditions_in_its_own_article(self):
        text = "Amendment wrapper\n27أ. (أ) First condition\n(ب) Exception to first\n27ب. (أ) Second condition"
        inserted = split_insertions(text, 27, ["أ", "ب"])
        self.assertEqual(inserted, [("أ", "(أ) First condition\n(ب) Exception to first"),
                                    ("ب", "(أ) Second condition")])
        self.assertEqual(len(inserted), 2)

    def test_compound_vehicle_article_suffixes_are_not_collapsed(self):
        text = "407 ي. First provision\n407 ي أ. Second provision\n407 ي ب. Third provision\n407 ي ج. Fourth provision"
        entries = split_insertions(text, 407, ["ي", "يأ", "يب", "يج"])
        self.assertEqual([label for label, _ in entries], ["ي", "يأ", "يب", "يج"])
        with self.assertRaises(ValueError):
            split_insertions(text, 407, ["ي", "أ", "ب", "ج"])
