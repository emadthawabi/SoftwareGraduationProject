"""Offline checks for narrowly scoped insurance source verification."""

import unittest

from legal_rag.verify_insurance import PDF_TEXT, digest, repair_and_compare


def fixture(doc, number, text):
    return {"unit_id": f"maqam:{doc}:art:{number}", "legislation": {"maqam_id": doc},
            "article_no": number, "article_title": None, "text": text,
            "sha256": digest(text.encode("utf-8")), "source_item_url": "source",
            "paragraphs": [], "article_suffix": ""}


def source(number, text):
    return {"number": number, "label": f"المادة ({number})", "text": text, "url": "source"}


class InsuranceVerificationTests(unittest.TestCase):
    def test_missing_heading_restored_without_rewriting_body_or_input(self):
        original = fixture(177, 1, "Body.")
        unit, issues, repairs = repair_and_compare(original, source(1, "Heading\nBody."))
        self.assertEqual(issues, [])
        self.assertEqual(unit["article_title"], "Heading")
        self.assertEqual(unit["text"], original["text"])
        self.assertIsNone(original["article_title"])
        self.assertTrue(repairs)

    def test_bullet_escape_repair_requires_exact_reviewed_identity_and_body(self):
        original = fixture(9, 117, "\\- Condition.")
        unit, issues, _ = repair_and_compare(original, source(117, "- Condition."))
        self.assertEqual(issues, [])
        self.assertEqual(unit["text"], "- Condition.")
        self.assertEqual(original["text"], "\\- Condition.")
        other = fixture(9, 116, "\\- Condition.")
        self.assertIn("text_or_title_mismatch", repair_and_compare(other, source(116, "- Condition."))[1])
        original["sha256"] = "invalid"
        self.assertIn("original_text_hash_mismatch", repair_and_compare(original, source(117, "- Condition."))[1])

    def test_pdf_override_requires_exact_reviewed_words_and_identity(self):
        original = fixture(9, 170, PDF_TEXT[170])
        original["verification_evidence"] = {"amending_legislation": 1088, "amending_article": 2}
        old = source(170, "Old wording.")
        self.assertEqual(repair_and_compare(original, old)[1], [])
        original["text"] = original["text"].replace("3.", "4.")
        original["sha256"] = digest(original["text"].encode("utf-8"))
        self.assertIn("reviewed_pdf_text_or_amendment_identity_mismatch", repair_and_compare(original, old)[1])

    def test_website_heading_exception_is_not_general(self):
        old = source(7, "Heading\nBody.\nتطبيقات قضائية")
        self.assertEqual(repair_and_compare(fixture(177, 7, "Body."), old)[1], [])
        self.assertIn("text_or_title_mismatch", repair_and_compare(fixture(177, 6, "Body."),
            source(6, old["text"]))[1])
