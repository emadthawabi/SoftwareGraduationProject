"""Offline retirement source audit and scoped operation checks."""

import unittest

from legal_rag.verify_retirement import audit, expected_selected, sha, typography


def unit(doc, number, text):
    return {"unit_id": f"maqam:{doc}:art:{number}", "legislation": {"maqam_id": doc},
            "article_no": number, "article_title": "Heading", "text": text,
            "sha256": sha(text), "source_item_url": "original", "article_suffix": "",
            "paragraphs": []}


def source(number, text, url="original"):
    return {"number": number, "label": f"المادة ({number})", "text": text, "url": url}


class RetirementVerificationTests(unittest.TestCase):
    def test_direct_source_match_does_not_change_input(self):
        original = unit(102, 2, "Original condition.")
        updated, issues, repairs, proof = audit(original, source(2, "Heading\nOriginal condition."), {})
        self.assertEqual(updated, original)
        self.assertEqual(issues, [])
        self.assertEqual(repairs, [])
        self.assertIsNone(proof)

    def test_selected_amendment_requires_actual_text_identity_and_hash(self):
        original = unit(102, 13, "تعفى المساهمات.")
        old = source(13, "Heading\nOld rule.")
        amendments = {108: {4: source(4, "تعدل المادة (13):\n“تعفى المساهمات”.", "amendment")}}
        _, issues, _, proof = audit(original, old, amendments)
        self.assertEqual(issues, [])
        self.assertEqual(proof["article_no"], 4)
        original["text"] = "لا تعفى المساهمات."
        original["sha256"] = sha(original["text"])
        self.assertIn("selected_amendment_text_mismatch", audit(original, old, amendments)[1])
        original["sha256"] = "invalid"
        self.assertIn("original_text_hash_mismatch", audit(original, old, amendments)[1])

    def test_partial_operation_preserves_the_original_second_paragraph(self):
        original = unit(102, 24, "unused")
        old = source(24, "Heading\n1. Old paragraph.\n2. Unchanged condition.")
        amendments = {108: {6: source(6, "تعدل الفقرة (1):\n1. New paragraph.")}}
        self.assertEqual(expected_selected(original, old, amendments),
                         "1. New paragraph.\n2. Unchanged condition.")

    def test_escape_repair_is_identity_scoped_and_preserves_table_numbers(self):
        original = unit(206, 14, "46 سنة \\_50 15%")
        old = source(14, "Heading\n46 سنة _50\t15%")
        updated, issues, repairs, _ = audit(original, old, {})
        self.assertEqual(issues, [])
        self.assertEqual(updated["text"], "46 سنة _50 15%")
        self.assertEqual(original["text"], "46 سنة \\_50 15%")
        self.assertTrue(repairs)
        other = unit(206, 13, original["text"])
        self.assertIn("text_or_title_mismatch", audit(other, source(13, old["text"]), {})[1])
        self.assertNotEqual(typography("3.5%"), typography("35%"))
        self.assertNotEqual(typography("15%"), typography("5%"))
