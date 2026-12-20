"""Retirement reconciliation checks independent of ignored local corpus files."""

import copy
import unittest

from legal_rag.chunk import build_chunks
from legal_rag.load import is_searchable, unit_row
from legal_rag.reconcile_retirement import build, change_paragraph, structure
from legal_rag.retirement_amendment_text import ADDITION_2023, REPLACEMENTS
from legal_rag.verify_retirement import sha


def fixture():
    legs = [{"maqam_id": doc, "title": f"Document{doc}", "article_count": count,
             "relations": [], "superseded_by": None, "superseded_verified": None,
             "jurisdiction": "unknown", "content_issue": None}
            for doc, count in [(102, 126), (206, 21), (108, 0), (1568, 0)]]
    special = {1: "Intro:\nالموظف: تعريف الموظف.\nالمشترك: تعريف المشترك.",
        8: "1. Intro:\nأ. Original.\nج. Old local bodies.\n2. Old institutions.",
        12: "Accounts:\n1. Account.\n2. Account.",
        27: "Intro:\n1. Mandatory age.\n2. Old rule2.\n3. Old rule3.\n4. Unchanged rule4.",
        29: "Intro:\n1. Age.\n2. Old eligibility.\n3. Medical condition.",
        31: "1. Entitlement.\n2. Old distribution.",
        36: "1. Old retirement rule.\n2. Unchanged military rule.",
        39: "1. Board:\nأ. Members.\nد. يشترط في جميع أعضاء المجلس النزاهة.\nذ. يكون مجلس الإدارة مسؤولاً أمام المجلس.",
        41: "Intro:\n1. Unchanged investment policy.\n2. Old budget rule.\n3. Unchanged supervision.",
        57: "Intro:\n1. Unchanged task.\n2. Old records rule.\n3. Unchanged task3.",
        109: "Intro:\n1. Original loan.\n5. Old deductions.\n6. Unchanged limits.",
        110: "Original scope:\n1. Unchanged financial condition.\n2. Unchanged second condition.",
        24: "1. Every three years.\n2. Unchanged actuarial expert condition."}
    pages = {doc: {n: {"number": n, "text": f"Clause{n}.",
                       "url": f"https://example.org/{doc}/{n}"} for n in range(1, count + 1)}
             for doc, count in [(102, 126), (206, 21), (108, 18)]}
    units = []
    for doc, count in [(102, 126), (206, 21)]:
        for n in range(1, count + 1):
            text = special.get(n, f"Original{n}.") if doc == 102 else f"Amendment{n}."
            unit = {"unit_id": f"maqam:{doc}:art:{n}", "legislation": {"maqam_id": doc},
                "kind": "article", "article_no": n, "article_suffix": "", "article_title": "H",
                "title_inferred": False, "part": None, "chapter": None, "order": n,
                "text": text, "lead_in": None, "paragraphs": [], "paragraph_kind": None,
                "verification": "verified_html", "pdf_compared": False, "flags": ["staging_only"],
                "sha256": sha(text), "text_source": "source", "source_item_id": n,
                "source_item_url": f"https://example.org/{doc}/{n}", "source_page_url": "original",
                "raw_snapshot": None, "transcription": None, "snapshot_date": "2026-12-20",
                "judgment_count": 0, "refs_out": [], "refs_in": [], "delegates_to": [],
                "delegated_from": [], "amendment_notes": []}
            units.append(unit)
            pages[doc][n]["text"] = "H\n" + text
    pages[206][5]["text"] = 'Replacement:\n"3% contribution".'
    pages[206][9]["text"] = 'Replaced بالجدول التالي:\nHeader\nRow1\tHalf\tHalf'
    pages[206][10]["text"] = 'Changed التالي"5% reduction.'
    pages[206][12]["text"] = 'Replacement:\nأ. Scope.\nب. Recipients.'
    for article, text in {2: 'Definition:\nNew definition: wording.',
        3: 'Addition:\n3. Accepted service.\n4. Prior service.\n5. Repayment condition.',
        4: 'Replacement:\nTax exemption.', 6: 'Replacement:\n1. Every five years.',
        8: 'Replacement:\n1. Contribution account.\n2. Inheritance condition.',
        10: 'Replacement:\n2. Recalculation condition.',
        12: 'Addition:\nWithout prejudice to25.',
        14: 'Addition:\nه. Larger pension.\nو. Average last three years.'}.items():
        pages[108][article]["text"] = text
    return units, legs, pages, {doc: f"https://example.org/{doc}.pdf" for doc in [1398, 1568, 381, 360, 520]}


class RetirementConsolidationTests(unittest.TestCase):
    def test_current_count_identities_and_source_archive(self):
        original, legs, pages, urls = fixture()
        baseline = copy.deepcopy(original)
        units, metadata = build(original, legs, pages, urls)
        lm = {leg["maqam_id"]: leg for leg in metadata}
        self.assertEqual(len(units), 192)
        self.assertEqual(len({u["unit_id"] for u in units}), 192)
        self.assertEqual(sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units), 142)
        self.assertEqual(lm[360]["superseded_by"], 381)
        self.assertEqual(lm[1398]["year"], 2022)
        for unit in units:
            self.assertEqual(unit["sha256"], sha(unit["text"]))
            unit_row(unit, is_searchable(unit, lm[unit["legislation"]["maqam_id"]]))
        self.assertEqual(original, baseline)

    def test116_replaced25_extended_and_unrelated_paragraphs_preserved(self):
        units, _ = build(*fixture())
        current = {u["unit_id"]: u for u in units}
        self.assertEqual(current["maqam:102:art:116"]["text"], REPLACEMENTS[116])
        self.assertIsNone(current["maqam:102:art:116"]["article_title"])
        self.assertTrue(current["maqam:102:art:25"]["text"].endswith(ADDITION_2023))
        self.assertEqual(current["maqam:102:art:25"]["valid_from"], "2023-09-06")
        self.assertIn("Unchanged task3", current["maqam:102:art:57"]["text"])
        self.assertIn("Unchanged actuarial expert condition", current["maqam:102:art:24"]["text"])
        self.assertIn("3. Medical condition.", current["maqam:102:art:29"]["text"])
        self.assertNotIn("2. Old eligibility", current["maqam:102:art:29"]["text"])
        self.assertIn("2. يشترط", current["maqam:102:art:39"]["text"])
        self.assertNotIn("مسؤولاً", current["maqam:102:art:39"]["text"])
        self.assertNotIn("maqam:102:art:127", current)

    def test_partial_replacement_rejects_missing_and_duplicate_boundaries(self):
        self.assertEqual(change_paragraph("1. A\n2. B\n3. C", 2, "2. New"), "1. A\n2. New\n3. C")
        for text in ["1. A", "2. A\n2. B"]:
            with self.assertRaises(ValueError):
                change_paragraph(text, 2, "2. New")

    def test25_table_values_and_parent_context_survive_chunking(self):
        unit = fixture()[0][0]
        unit.update(unit_id="maqam:102:art:25", article_no=25, flags=[],
                    text=REPLACEMENTS[25] + "\n" + ADDITION_2023)
        unit = structure(unit)
        chunks = build_chunks(unit, {"title": "Retirement", "superseded_by": None,
                                    "jurisdiction": "unknown"}, "public_retirement_law")
        self.assertTrue(all(c["embedding_ready"] for c in chunks))
        table = next(c["content"] for c in chunks if "| 60 | 33 |" in c["content"])
        self.assertIn("| 25 | 267 |", table)
        self.assertIn("نسبة مبلغ التأمين", table)
        self.assertTrue(any(c["requires_parent_context"] for c in chunks))
        self.assertIn("1970/09/01", unit["text"])
        self.assertIn("(6%)", unit["text"])
