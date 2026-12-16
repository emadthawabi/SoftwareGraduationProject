import hashlib
import unittest

from legal_rag.verify_evidence import compare, source_articles


class EvidenceSourceTests(unittest.TestCase):
    def fixture(self):
        text = "A legal condition."
        return ({"unit_id": "maqam:8:art:1", "kind": "article", "article_no": 1,
                 "article_title": "Heading", "text": text, "article_suffix": "",
                 "source_item_url": "https://maqam.najah.edu/legislation/8/item/740/",
                 "sha256": hashlib.sha256(text.encode()).hexdigest()},
                {"article_no": 1, "text": "Heading\nA legal condition.",
                 "url": "https://maqam.najah.edu/legislation/8/item/740/"})

    def test_whitespace_only_changes_pass_but_changed_conditions_do_not(self):
        unit, source = self.fixture()
        source["text"] = "Heading\n\nA   legal condition."
        self.assertEqual(compare(unit, source), [])
        unit["text"] = "A different legal condition."
        self.assertIn("text_or_title_mismatch", compare(unit, source))
        self.assertIn("stored_text_hash_mismatch", compare(unit, source))

    def test_same_text_wrong_article_or_citation_is_not_verified(self):
        unit, source = self.fixture()
        source["article_no"] = 2
        source["url"] = "https://example.org/unrelated"
        self.assertIn("article_identity_mismatch", compare(unit, source))
        self.assertIn("citation_url_mismatch", compare(unit, source))

    def test_only_immediate_article_paragraphs_are_compared(self):
        html = '''<dt><a href="/legislation/8/item/740/">Article (1)</a></dt>
        <dd><div class="alert">Amendment website note</div><p>Heading<br>A legal condition.</p></dd>
        <footer>Unrelated text</footer>'''
        self.assertEqual(source_articles(html, 8)[740]["text"], "Heading\nA legal condition.")
        self.assertNotIn("Amendment", source_articles(html, 8)[740]["text"])
