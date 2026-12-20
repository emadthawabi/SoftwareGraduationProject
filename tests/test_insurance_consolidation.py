"""Insurance identity, coverage and unchanged source-text regression checks."""

import copy
import unittest

from legal_rag.chunk import build_chunks, segments
from legal_rag.load import is_searchable, legislation_row, unit_row
from legal_rag.reconcile_insurance import ACTIVE_ACT, build, structure
from legal_rag.verify_insurance import digest


def fixtures():
    legs = [{"maqam_id": doc, "title": f"Document{doc}", "kind": "قانون",
             "number": 1, "year": 2005, "status": "source", "status_source": "source",
             "jurisdiction": "unknown", "superseded_by": None, "superseded_verified": None,
             "article_count": count, "content_issue": None, "issued_under": None,
             "basis_articles": [], "pdf_href": None, "text_source": "source",
             "sha256": "metadata", "snapshot_date": "2026-12-20", "relations": []}
            for doc, count in [(9, 191), (10, 3), (177, 12), (1088, 0), (232, 0)]]
    units, main = [], {}
    for leg in legs:
        for n in range(1, leg["article_count"] + 1):
            text = ("Intro:\nالمؤمن: تعريف المؤمن.\nالمصاب: تعريف المصاب."
                    if leg["maqam_id"] == 9 and n == 1 else f"Original{n}.")
            unit = {"unit_id": f"maqam:{leg['maqam_id']}:art:{n}", "kind": "article",
                "legislation": copy.deepcopy(leg), "article_no": n, "article_suffix": "",
                "article_title": None, "title_inferred": False, "part": None, "chapter": None,
                "order": n, "text": text, "lead_in": None, "paragraphs": [], "paragraph_kind": None,
                "flags": ["staging_only", "current_law_review"], "verification": "verified_html",
                "pdf_compared": False, "text_source": "source", "sha256": digest(text.encode()),
                "source_item_id": n, "source_item_url": "original", "source_page_url": "original",
                "raw_snapshot": None, "transcription": None, "snapshot_date": "2026-12-20",
                "judgment_count": 0, "refs_in": [], "refs_out": [], "delegates_to": [],
                "delegated_from": [], "amendment_notes": [], "verification_evidence": {}}
            units.append(unit)
            if leg["maqam_id"] == 9:
                main[n] = {"text": f"Old main{n}."}
    old_act = {n: {"number": n, "text": f"Historical{n}.",
                   "url": f"https://maqam.najah.edu/legislation/232/item/{n}/"} for n in range(1, 6)}
    return units, legs, main, old_act


class InsuranceConsolidationTests(unittest.TestCase):
    def test_scope_identity_holds_and_loader_mappings(self):
        original, metadata, main, old = fixtures()
        before = copy.deepcopy(original)
        units, legs = build(original, metadata, main, old, "https://example.org/act.pdf")
        lm = {leg["maqam_id"]: leg for leg in legs}
        self.assertEqual(len(units), 218)
        self.assertEqual(len({u["unit_id"] for u in units}), 218)
        searchable = [u for u in units if is_searchable(u, lm[u["legislation"]["maqam_id"]])]
        self.assertEqual(len(searchable), 194)
        self.assertEqual({u["article_no"] for u in searchable if u["legislation"]["maqam_id"] == 1088}, ACTIVE_ACT)
        self.assertFalse(any(u["legislation"]["maqam_id"] in {177, 10, 232} for u in searchable))
        for unit in units:
            unit_row(unit, is_searchable(unit, lm[unit["legislation"]["maqam_id"]]))
        for leg in legs:
            legislation_row(leg, "insurance_law")
        self.assertEqual(original, before)

    def test_source_bodies_and_ordinary_commencement_are_preserved(self):
        original, metadata, main, old = fixtures()
        units, _ = build(original, metadata, main, old, "https://example.org/act.pdf")
        current = {u["unit_id"]: u for u in units}
        for unit in original:
            self.assertEqual(current[unit["unit_id"]]["text"], unit["text"])
        self.assertNotIn("maqam:9:art:192", current)
        self.assertEqual(current["maqam:9:art:170"]["valid_from"], "2018-12-20")
        self.assertEqual(current["maqam:9:art:171"]["source_item_url"], "https://example.org/act.pdf#page=1")
        self.assertEqual(current["maqam:9:art:170"]["historical_text"], main[170]["text"])

    def test_definitions_keep_nested_numbers_inside_governing_definition(self):
        original = fixtures()[0][0]
        original["text"] = "Intro:\nالمؤمن: تعريف.\nاستعمال المركبة: الحالات:\n1. أولى.\n2. ثانية.\nالمصاب: تعريف آخر."
        unit = structure(original)
        self.assertEqual(unit["text"], original["text"])
        self.assertEqual([p["label"] for p in unit["paragraphs"]], ["المؤمن", "استعمال المركبة", "المصاب"])
        prefix, spans, labels, warning = segments(unit)
        self.assertIsNone(warning)
        self.assertEqual(prefix + "".join(spans), original["text"])
        self.assertIn("2. ثانية.", spans[labels.index("استعمال المركبة")])
        unit["verification"] = "verified_html"
        unit["flags"] = []
        self.assertTrue(build_chunks(unit, unit["legislation"], "insurance_law"))
