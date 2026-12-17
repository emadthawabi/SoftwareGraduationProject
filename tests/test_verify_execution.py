import hashlib
import unittest

from legal_rag.verify_execution import compare, source_articles


class ExecutionSourceTests(unittest.TestCase):
    def test_repeated_article_label_is_identity_metadata_not_an_extra_body_line(self):
        unit = {"unit_id": "maqam:1247:art:1", "legislation": {"maqam_id": 1247},
                "article_no": 1, "article_title": "المادة (1)", "text": "Original amendment text.",
                "article_suffix": "", "source_item_url": "source",
                "sha256": hashlib.sha256(b"Original amendment text.").hexdigest()}
        source = {"number": 1, "label": "المادة (1)", "text": unit["text"], "url": "source"}
        self.assertEqual(compare(unit, source), [])
        unit["text"] = "Changed amendment text."
        self.assertIn("text_or_title_mismatch", compare(unit, source))
        self.assertIn("stored_text_hash_mismatch", compare(unit, source))

    def test_known_trailing_website_label_is_omitted_without_editing_legal_words(self):
        html = '''<dt><a href="/legislation/3/item/10/">المادة (58)</a></dt>
        <dd><p>Heading<br>Original legal condition.<br>تطبيقات قضائية</p></dd>'''
        record = source_articles(html, 3)[10]
        self.assertEqual(record["text"], "Heading\nOriginal legal condition.")
        self.assertEqual(record["artifact"], "trailing_case_law_heading_omitted")

    def test_other_articles_are_not_subject_to_the_source_exception(self):
        html = '''<dt><a href="/legislation/3/item/10/">المادة (57)</a></dt>
        <dd><p>Original text<br>تطبيقات قضائية</p></dd>'''
        record = source_articles(html, 3)[10]
        self.assertTrue(record["text"].endswith("تطبيقات قضائية"))
        self.assertIsNone(record["artifact"])
