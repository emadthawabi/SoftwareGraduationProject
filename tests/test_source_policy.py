import unittest

from legal_rag.chunk import eligible
from legal_rag.load import is_searchable


class SourcePolicyTests(unittest.TestCase):
    def test_verified_label_does_not_override_repeal_or_pending_amendment(self):
        leg = {"superseded_by": None, "jurisdiction": "unknown"}
        base = {"text": "Source text", "kind": "article", "verification": "verified_html"}
        self.assertTrue(is_searchable(base, leg))
        for changes in [{"article_status": "repealed"}, {"article_status": "amendment_pending"},
                        {"flags": ["current_law_review"]}, {"flags": ["amendment_act_only"]},
                        {"flags": ["staging_only"]}, {"flags": ["exclude_from_current_law"]},
                        {"text": ""}]:
            with self.subTest(changes=changes):
                self.assertFalse(is_searchable({**base, **changes}, leg))
                self.assertFalse(eligible({**base, **changes}, leg))
