import unittest

from legal_rag.verify_penal import amended_match, repair


class PenalSourceTests(unittest.TestCase):
    def test_only_independently_matched_website_prefix_is_removed(self):
        unit = {"article_title": "**4 أحكام قضائية**",
                "text": "Source note: [https://example.org](https://example.org)\nArticle heading\nOriginal legal condition."}
        source = {"text": "Article heading\nOriginal legal condition.",
                  "alerts": ["Source note: https://example.org"]}
        cleaned, changes = repair(unit, source)
        self.assertEqual(cleaned["text"], source["text"])
        self.assertIsNone(cleaned["article_title"])
        self.assertEqual(len(changes), 2)
        self.assertIn("Source note", unit["text"])

    def test_extra_legal_condition_cannot_be_deleted_as_a_website_note(self):
        unit = {"article_title": None, "text": "Additional legal condition.\nRetained text."}
        source = {"text": "Retained text.", "alerts": ["Website note"]}
        cleaned, changes = repair(unit, source)
        self.assertEqual(cleaned["text"], unit["text"])
        self.assertEqual(changes, [])

    def test_changed_legal_text_does_not_match_even_with_known_prefix(self):
        unit = {"article_title": None, "text": "Website note\nAltered legal wording."}
        source = {"text": "Original legal wording.", "alerts": ["Website note"]}
        cleaned, changes = repair(unit, source)
        self.assertEqual(cleaned["text"], unit["text"])
        self.assertEqual(changes, [])

    def test_amendment_check_preserves_unaffected_words(self):
        unit = {"article_no": 94, "article_title": "Heading", "text": "Person under التاسعة has specified condition."}
        source = {"text": "Heading\nPerson under السابعة has specified condition."}
        acts = {216: {2: {"text": "Replace السابعة with التاسعة", "url": "source"}}}
        self.assertTrue(amended_match(unit, source, acts)[0])
        unit["text"] = "Person under التاسعة has a different condition."
        self.assertFalse(amended_match(unit, source, acts)[0])
