"""Prepare the reviewed insurance core for loading; default preview, --write saves.

Retain older fund decision177 under an applicability hold and related metadata-only
documents as explicit coverage gaps. No database or embedding API calls.
"""

import argparse
import copy
import json
from pathlib import Path

from legal_rag.load import check_article_counts, is_searchable, read_jsonl
from legal_rag.paragraphs import DEFINITION, extract, slice_paragraphs
from legal_rag.verify_execution import source_articles
from legal_rag.verify_insurance import (
    DATE,
    PDF_TEXT,
    REVIEWED_PDF_SHA256,
    digest,
    repair_and_compare,
    snapshot,
)

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "insurance_law"
EFFECTIVE = "2018-12-20"  # Act1088 art7: effective on issuance, not publication.
ACT = {
    1: "يشار إلى قانون التأمين رقم (20) لسنة 2005م وتعديلاته، لغايات إجراء هذا التعديل بالقانون الأصلي.",
    2: "يلغى نص المادة (170) من القانون الأصلي، ويستعاض عنه بالنص الآتي:\n" + PDF_TEXT[170],
    3: "يلغى نص المادة (171) من القانون الأصلي، ويستعاض عنه بالنص الآتي:\n" + PDF_TEXT[171],
    4: """1. يعين مدير عام الصندوق بقرار من مجلس إدارة الصندوق ويتولى المهام التنفيذية الآتية:
أ. تنفيذ السياسات والقرارات الصادرة عن مجلس إدارة الصندوق.
ب. رفع التقارير الدورية لمجلس إدارة الصندوق عن أعمال الصندوق.
ج. أي مهام أو صلاحيات أخرى تنص عليها الأنظمة الخاصة بالصندوق.
2. تكون مدة تعيين مدير عام الصندوق ثلاث سنوات قابلة للتجديد مرة واحدة فقط.""",
    5: """1. يلغى القرار بقانون رقم (30) لسنة 2018م، بشأن تعديل قانون التأمين رقم (20) لسنة 2005م وتعديلاته.
2. يلغى كل ما يتعارض مع أحكام هذا القرار بقانون.""",
    6: "يعرض هذا القرار بقانون على المجلس التشريعي في أول جلسة يعقدها لإقراره.",
    7: "على الجهات المختصة كافة، كل فيما يخصه، تنفيذ أحكام هذا القرار بقانون، ويعمل به من تاريخ صدوره، وينشر في الجريدة الرسمية.",
}
PAGES = {1: [1], 2: [1], 3: [1, 2], 4: [2], 5: [2], 6: [2], 7: [2]}
ACTIVE_ACT = {4, 5, 7}
HOLDS = {"staging_only", "current_law_review", "exclude_from_current_law"}


def structure(unit):
    """Preserve definition scope before nested numbers; do not alter text."""
    if unit["unit_id"] != "maqam:9:art:1":
        return extract(unit)
    result = copy.deepcopy(unit)
    text = unit["text"]
    colon = text.find(":")
    matches = [m for m in DEFINITION.finditer(text) if m.start() > colon]
    labels = [m[1] for m in matches]
    if len(matches) < 2 or len(set(labels)) != len(labels):
        raise ValueError("Ambiguous insurance definitions")
    result.update(paragraphs=slice_paragraphs(text, matches, labels),
                  paragraph_kind="definitions", lead_in=text[:matches[0].start()].strip())
    result["flags"] = [f for f in result["flags"] if f != "paragraph_structure_review"]
    result["paragraph_extraction"] = {"version": "insurance-definitions-v1", "review_reason": None}
    return result


def build(originals, legislation, source_main, source_old_act, pdf_url):
    units, legs = copy.deepcopy(originals), copy.deepcopy(legislation)
    if (len(units) != 206 or len({u["unit_id"] for u in units}) != 206
            or {u["legislation"]["maqam_id"] for u in units} != {9, 10, 177}):
        raise ValueError("Expected verified206-record baseline")
    lm = {leg["maqam_id"]: leg for leg in legs}

    def proof(article):
        return {"maqam_id": 1088, "article_no": article, "effective_from": EFFECTIVE,
                "pdf_pages": PAGES[article], "pdf_sha256": REVIEWED_PDF_SHA256,
                "source_url": pdf_url + f"#page={PAGES[article][0]}",
                "raw_snapshot": f"data/raw/maqam/legislation/1088/{DATE}/source.pdf",
                "method": "reviewed_insurance_pdf_v1"}

    for index, unit in enumerate(units):
        doc, n = unit["legislation"]["maqam_id"], unit["article_no"]
        if doc == 9:
            unit["flags"] = [f for f in unit["flags"] if f not in HOLDS]
            unit.update(needs_review=False, article_status="effective_source_checked")
            if n in {170, 171}:
                evidence = proof(n - 168)
                unit.update(verification="pdf_transcribed_checked", pdf_compared=True,
                    valid_from=EFFECTIVE, valid_until=None,
                    historical_text=source_main[unit["source_item_id"]]["text"],
                    amendment_provenance=[evidence],
                    original_source_item_url=unit["source_item_url"],
                    source_item_url=evidence["source_url"], source_url=evidence["source_url"],
                    source_item_id=None, raw_snapshot=evidence["raw_snapshot"],
                    text_source="consolidated_from_reviewed_pdf",
                    transcription="data/transcriptions/insurance_amendment_reviewed.json")
            units[index] = structure(unit)
        elif doc == 10:
            unit.update(needs_review=False, article_status="historical")
            unit["flags"] = list(dict.fromkeys([*unit["flags"], "amendment_act_only"]))
        else:
            unit.update(needs_review=True)
            unit["applicability_review"] = {
                "reason": "Older fund decision overlaps law9 articles170-177 and act1088; no blanket repeal inferred",
                "source_policy": "Retain historical evidence; exclude pending article-level applicability review",
            }

    template = originals[0]
    for n, text in ACT.items():
        evidence = proof(n)
        unit = copy.deepcopy(template)
        unit.update(unit_id=f"maqam:1088:art:{n}", legislation={"maqam_id": 1088},
            article_no=n, article_suffix="", article_title=None, title_inferred=False,
            part=None, chapter=None, order=n, text=text, lead_in=None, paragraphs=[],
            paragraph_kind=None, historical_text=None,
            verification="pdf_transcribed_checked", pdf_compared=True,
            article_status="operative_act_provision" if n in ACTIVE_ACT else "amendment_record",
            flags=["references_not_extracted"] if n in ACTIVE_ACT else ["amendment_act_only"],
            needs_review=False, valid_from=EFFECTIVE, valid_until=None,
            source_page_url=pdf_url, source_item_url=evidence["source_url"],
            source_url=evidence["source_url"], source_item_id=None,
            raw_snapshot=evidence["raw_snapshot"], amendment_provenance=[evidence],
            transcription="data/transcriptions/insurance_amendment_reviewed.json",
            text_source="reviewed_pdf_transcription", sha256=digest(text.encode("utf-8")),
            amendment_notes=[], refs_in=[], refs_out=[], delegates_to=[], delegated_from=[],
            judgment_count=0, verification_evidence={"method": "reviewed_insurance_pdf_v1", "review_date": DATE})
        units.append(structure(unit))
    # Keep the superseded30/2018 act as historical evidence under its OWN IDs.
    for source in sorted(source_old_act.values(), key=lambda s: s["number"]):
        n, text = source["number"], source["text"]
        unit = copy.deepcopy(template)
        unit.update(unit_id=f"maqam:232:art:{n}", legislation={"maqam_id": 232},
            article_no=n, article_suffix="", article_title=None, title_inferred=False,
            part=None, chapter=None, order=n, text=text, lead_in=None, paragraphs=[],
            paragraph_kind=None, historical_text=None, verification="verified_html",
            pdf_compared=False, article_status="historical", flags=["amendment_act_only"],
            needs_review=False, valid_from=None, valid_until=None,
            source_page_url="https://maqam.najah.edu/legislation/232/",
            source_item_url=source["url"], source_url=source["url"],
            source_item_id=int(source["url"].rstrip("/").rsplit("/", 1)[1]),
            raw_snapshot=f"data/raw/maqam/legislation/232/{DATE}/verification-page.html",
            transcription=None, amendment_provenance=[], amendment_notes=[],
            text_source="verified_source_html", sha256=digest(text.encode("utf-8")),
            refs_in=[], refs_out=[], delegates_to=[], delegated_from=[], judgment_count=0,
            verification_evidence={"method": "saved_dt_dd_transcription", "review_date": DATE})
        units.append(unit)
    lm[1088].update(article_count=7, text_source="reviewed_pdf_transcription", pdf_href=pdf_url,
                    requires_review=False, content_issue="Reviewed2018 amendment; broader related-instrument coverage incomplete")
    lm[232].update(article_count=5, text_source="verified_source_html", requires_review=False)
    lm[9].update(requires_review=False,
        content_issue="Reviewed supplied core/2018 amendment; related instruments and territorial/current-law completeness not exhaustive")
    for leg in legs:
        if leg["maqam_id"] == 177:
            leg["content_issue"] = "Source-verified older fund decision; applicability held against2005/2018 provisions"
        for relation in leg.get("relations", []):
            if leg["maqam_id"] == 9 and relation["to"] in {1088, 232, 10}:
                relation["verified"] = True
                relation["derived_from"] = "reviewed_amendment_chain"
    for doc, successor in [(10, 232), (232, 1088)]:
        lm[doc].update(superseded_by=successor, superseded_verified=True,
                       status_source="reviewed_explicit_repeal", requires_review=False,
                       content_issue="Historical amendment excluded from current retrieval")
        # No revival of act10 is inferred from the later repeal of act232.
    for unit in units:
        unit["legislation"] = copy.deepcopy(lm[unit["legislation"]["maqam_id"]])
    check_article_counts(legs, units)
    return units, legs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    baselines = [folder / f"{name}.before-reconciliation.jsonl" for name in ["units", "legislation"]]
    original, legs = [read_jsonl(base if base.exists() else folder / f"{name}.jsonl")
                      for name, base in zip(["units", "legislation"], baselines)]
    pages = {doc: source_articles(snapshot(doc).read_bytes(), doc) for doc in [9, 10, 177, 232]}
    for unit in original:
        doc = unit["legislation"]["maqam_id"]
        if unit["verification"] not in {"verified_html", "pdf_checked"}:
            raise ValueError("Expected source-verified baseline before reconciliation")
        if repair_and_compare(unit, pages[doc].get(unit.get("source_item_id")))[1]:
            raise ValueError(f"Baseline source fidelity failed: {unit['unit_id']}")
    if digest(snapshot(1088).with_name("source.pdf").read_bytes()) != REVIEWED_PDF_SHA256:
        raise ValueError("Amendment PDF differs from visually reviewed evidence")
    if {s["number"] for s in pages[232].values()} != set(range(1, 6)):
        raise ValueError("Unexpected historical act coverage")
    pdf_url = snapshot(1088).with_name("source-url.txt").read_text(encoding="utf-8")
    units, legs = build(original, legs, pages[9], pages[232], pdf_url)
    lm = {leg["maqam_id"]: leg for leg in legs}
    if len({u["unit_id"] for u in units}) != len(units):
        raise ValueError("Duplicate unit IDs")
    summary = {"applied": args.write, "units": len(units),
        "searchable": sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units),
        "main_articles": 191, "operative_amendment_articles": [4, 5, 7],
        "applicability_held": [u["unit_id"] for u in units if u["needs_review"]],
        "metadata_only": [leg["maqam_id"] for leg in legs if not leg["article_count"]],
        "database_changed": False}
    if summary["searchable"] != 194 or len(units) != 218:
        raise ValueError("Unexpected coverage/searchable count")
    if args.write:
        for name, records, backup in zip(["units", "legislation"], [units, legs], baselines):
            path = folder / f"{name}.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        for path, records in [
            (ROOT / "data/verification/insurance_law/reconciliation.json", summary),
            (ROOT / "data/transcriptions/insurance_amendment_reviewed.json",
             {"pdf_sha256": REVIEWED_PDF_SHA256, "pages": PAGES, "texts": ACT})]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        readme = folder / "README_FIRST.txt"
        backup = folder / "README_FIRST.before-reconciliation.txt"
        if not backup.exists():
            backup.write_bytes(readme.read_bytes())
        readme.write_text("PREPARED CORE:218 records;194 searchable (191 main +1088 articles4/5/7).12 older fund provisions177 held for applicability; historical acts10/232 and replacement instructions archived. Seven related documents remain metadata-only. No new original-law article numbers invented;191 unchanged. Load with --expect-searchable 194. Chunks/token checks/embeddings pending. See docs/INSURANCE_VERIFICATION.md.\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
