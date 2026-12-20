"""Tenancy preparation and source-scope regression checks without local corpus."""

import copy
import unittest

from legal_rag.chunk import build_chunks
from legal_rag.load import is_searchable, unit_row
from legal_rag.reconcile_tenancy import DEPOSIT, build, reconcile_definitions, sha
from legal_rag.paragraphs import extract


ORDER = '''في المادة 2 من القانون:
(1) بدل التعرفة "المالك" يأتي: "المالك" - New owner".
(2) بدل تعريف "المستأجر" يأتي:
"المستأجر"- New tenant".
(3) في نهاية تعريف "بدل الإيجار" يأتي:
"Extra rent".
(4) بعد تعريف بدل الإيجار يأتي:
"بدل الإيجار الأصلي- Original rent definition.
"يوم التعديل"- "25 آذار ب 5749 (1 نيسان 1989)".'''
DEFINITIONS = '''Intro:
وتعني لفظة (المالك) Old owner.
وتشمل لفظة (المستأجر) Old tenant.
وتعني عبارة (بدل الإيجار) Old rent.
وتعني عبارة (مستأجر فرعي) Unchanged subtenant.'''


def fixtures():
    legs = [{"maqam_id": doc, "title": f"Doc{doc}", "article_count": count, "relations": [],
             "superseded_by": None, "jurisdiction": "west_bank"}
            for doc, count in [(39, 12), (40, 3), (41, 6), (42, 6), (43, 5)]]
    units, pages = [], {doc: {} for doc in [39, 40, 41, 42, 43]}
    for doc, count in [(39, 8), (40, 3), (41, 6), (42, 6), (43, 5)]:
        for n in range(1, count + 1):
            text = DEFINITIONS if (doc, n) == (39, 3) else ORDER if (doc, n) == (43, 2) else f"Original{n}."
            record = {"unit_id": f"maqam:{doc}:art:{n}", "legislation": {"maqam_id": doc},
                "kind": "article", "article_no": n, "article_suffix": "", "article_title": "H",
                "title_inferred": False, "part": None, "chapter": None, "order": n,
                "text": text, "lead_in": None, "paragraphs": [], "paragraph_kind": None,
                "flags": ["staging_only", "current_law_review"], "verification": "verified_html",
                "pdf_compared": False, "source_item_url": f"https://example.org/{doc}/{n}/",
                "source_page_url": "source", "source_item_id": n, "raw_snapshot": None,
                "transcription": None, "text_source": "source", "snapshot_date": "2026-12-20",
                "judgment_count": 0, "sha256": sha(text), "refs_out": [], "refs_in": [],
                "delegates_to": [], "delegated_from": [], "amendment_notes": []}
            units.append(record)
            pages[doc][n] = {"number": n, "text": "H\n" + text, "url": record["source_item_url"]}
    for letter in "أبجد":
        record = copy.deepcopy(units[0])
        text = "ما بين 3 كانون ثاني وبين 31 كانون أول 1964" if letter == "أ" else f"Inserted{letter}."
        record.update(unit_id=f"maqam:39:art:5{letter}", article_no=5, article_suffix=letter,
                      text=text, sha256=sha(text))
        units.append(record)
    pages[43][2]["text"] = ORDER
    return units, legs, pages, "https://example.org/2022.pdf"


class TenancyConsolidationTests(unittest.TestCase):
    def test_identities_current_scope_and_archival_holds(self):
        baseline, legs, pages, url = fixtures()
        preserved = copy.deepcopy(baseline)
        units, metadata = build(baseline, legs, pages, url)
        lm = {leg["maqam_id"]: leg for leg in metadata}
        self.assertEqual(len(units), 37)
        self.assertEqual(len({u["unit_id"] for u in units}), 37)
        self.assertEqual(sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units), 21)
        self.assertEqual(len([u for u in units if u["needs_review"]]), 6)
        self.assertIsNone(lm[41]["superseded_by"])
        for record in units:
            self.assertEqual(record["sha256"], sha(record["text"]))
            unit_row(record, is_searchable(record, lm[record["legislation"]["maqam_id"]]))
        self.assertEqual(baseline, preserved)

    def test_definition_mapping_deposit_suffix_and_year_correction(self):
        units, _ = build(*fixtures())
        current = {u["unit_id"]: u for u in units}
        self.assertIn("New owner", current["maqam:39:art:3"]["text"])
        self.assertIn("Unchanged subtenant", current["maqam:39:art:3"]["text"])
        self.assertEqual(current["maqam:39:art:2"]["text"], "Original2.")
        self.assertEqual(current["maqam:39:art:4:bis"]["text"], DEPOSIT)
        self.assertEqual(current["maqam:39:art:4:bis"]["valid_from"], "2022-07-24")
        self.assertIn("3 كانون ثاني 1955", current["maqam:39:art:5أ"]["text"])
        self.assertEqual(current["maqam:39:art:5"]["text"], "Original5.")
        self.assertEqual(current["maqam:39:art:3"]["historical_text"], DEFINITIONS)

    def test_ambiguous_definition_boundaries_rejected(self):
        with self.assertRaises(ValueError):
            reconcile_definitions(DEFINITIONS + "\nوتعني لفظة (المالك) Duplicate.", ORDER)
        with self.assertRaises(ValueError):
            reconcile_definitions("No known definitions.", ORDER)

    def test_eviction_chunks_keep_governing_introduction(self):
        record = fixtures()[0][3]
        intro = "1. لا يجوز الإخراج إلا في الحالات التالية:\n"
        record.update(text=intro + "أ- " + "A " * 450 + "\nب- " + "B " * 450 + "\n2. Other condition.",
                      flags=[], verification="verified_html")
        record = extract(record)
        chunks = build_chunks(record, {"title": "Tenancy", "superseded_by": None,
                                      "jurisdiction": "west_bank"}, "landlords_and_tenants_law")
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(c["embedding_ready"] for c in chunks))
        parent_chunks = [c for c in chunks if c["paragraph_labels"] == ["1"]]
        self.assertGreater(len(parent_chunks), 1)
        self.assertTrue(all(c["requires_parent_context"] for c in parent_chunks))
        self.assertTrue(all(c["content"].startswith(intro) for c in parent_chunks))
