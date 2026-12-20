"""Offline source fidelity, insertion boundaries and notice-period checks."""

import hashlib
import unittest

from legal_rag.verify_tenancy import audit, insertions


def unit(doc, number, text, suffix=""):
    return {"unit_id": f"maqam:{doc}:art:{number}{suffix}", "legislation": {"maqam_id": doc},
            "article_no": number, "article_suffix": suffix, "article_title": "Heading",
            "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "source_item_url": "https://example.org/10/", "source_item_id": 10}


def source(number, text):
    return {"number": number, "label": f"المادة ({number})", "text": text,
            "url": "https://example.org/10/"}


INSERTION = source(3, "بعد المادة 5 من القانون يأتي:\n5أ. Rate30%.\n5ب. Rate75%.\n5ج. Condition.\n5د. Authority.")


class TenancyVerificationTests(unittest.TestCase):
    def test_plain_copy_and_hash_are_both_checked(self):
        record = unit(39, 1, "Original condition.")
        src = source(1, "Heading\nOriginal condition.")
        self.assertEqual(audit(record, src)[0], [])
        record["sha256"] = "invalid"
        self.assertIn("stored_text_hash_mismatch", audit(record, src)[0])

    def test_notice_substitution_does_not_accept_other_changed_conditions(self):
        src = source(4, "Heading\nأ- خمسة عشر يوماً.\nب- Other condition.")
        amendment = source(2, "تعدل المادة (4) بحذف خمسة عشر يوماً في البند (أ) من الفقرة (1) والاستعاضة بعبارة ثلاثين يوماً.")
        record = unit(39, 4, "أ- ثلاثين يوماً.\nب- Other condition.")
        self.assertEqual(audit(record, src, amendment)[0], [])
        record["text"] = record["text"].replace("Other condition", "Different condition")
        record["sha256"] = hashlib.sha256(record["text"].encode("utf-8")).hexdigest()
        self.assertIn("amended_notice_period_text_mismatch", audit(record, src, amendment)[0])

    def test_inserted_suffixes_remain_separate_from_ordinary_article5(self):
        self.assertEqual(insertions(INSERTION)["ب"], "Rate75%.")
        record = unit(39, 5, "Rate75%.", "ب")
        self.assertEqual(audit(record, None, insertion_source=INSERTION)[0], [])
        record["text"] = "Rate50%."
        record["sha256"] = hashlib.sha256(record["text"].encode("utf-8")).hexdigest()
        self.assertIn("insertion_body_mismatch", audit(record, None, insertion_source=INSERTION)[0])
        self.assertIn("missing_source_item", audit(unit(39, 5, "Rate75%."), None,
            insertion_source=INSERTION)[0])

    def test_ambiguous_insertion_boundary_and_wrong_citation_are_rejected(self):
        with self.assertRaises(ValueError):
            insertions(source(3, INSERTION["text"] + "\n5أ. Duplicate."))
        record = unit(39, 5, "Authority.", "د")
        record["source_item_id"] = 99
        self.assertIn("insertion_source_item_identity_mismatch",
                      audit(record, None, insertion_source=INSERTION)[0])
