"""Prepare reviewed tenancy core; unresolved1963 waqf provisions remain held.

Default preview; --write updates local corpus/evidence with backups, never the DB.
"""

import argparse
import copy
import hashlib
import json
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import check_article_counts, is_searchable, read_jsonl
from legal_rag.normalize import normalize_search_text
from legal_rag.paragraphs import extract
from legal_rag.verify_execution import source_articles
from legal_rag.verify_tenancy import DATE, audit, snapshot

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "landlords_and_tenants_law"
PDF_HASH = "3809f6e78d090fdb7f5c65b512acd8c22353d82cc0ae4b4824ea146b67b8c169"
PUBLISHER = "https://mjr.ogb.gov.ps/MergedLegislations/ViewText/119/"
COURT = "https://maqam.najah.edu/judgments/11058/"
HOLD_FLAGS = {"staging_only", "current_law_review", "paragraphs_pending", "provisional_consolidation",
              "waqf_temporal_relationship_review"}
DEPOSIT = "يعتبر إيداع الأجرة إلى صندوق المحكمة التي يقع العقار ضمن منطقتها إيداعاً قانونياً ووفاءً، ويرسل ديوان المحكمة إشعاراً إلى المالك بالإيداع ودعوته للاستلام، مقابل الرسم المستحق استناداً إلى قانون رسوم المحاكم النظامية النافذ، يدفعه المودع."
ACT = {
    1: "يشار إلى قانون المالكين والمستأجرين رقم (62) لسنة 1953م وتعديلاته، لغايات إجراء هذا التعديل بالقانون الأصلي.",
    2: "تضاف مادة جديدة إلى القانون الأصلي تحمل الرقم (4) مكرر على النحو التالي:\n" + DEPOSIT,
    3: "يلغى كل ما يتعارض مع أحكام هذا القرار بقانون.",
    4: "على الجهات المختصة كافة، كل فيما يخصه، تنفيذ أحكام هذا القرار بقانون، ويعمل به من تاريخ نشره في الجريدة الرسمية.",
}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def reconcile_definitions(original, order):
    """Apply explicit definition operations to corroborated main3, not main2."""
    lines = original.splitlines()
    starts = ["وتعني لفظة (المالك)", "وتشمل لفظة (المستأجر)", "وتعني عبارة (بدل الإيجار)"]
    for start in starts:
        if sum(line.startswith(start) for line in lines) != 1:
            raise ValueError("Ambiguous main3 definition boundaries")
    required = ['"المالك"', '"المستأجر"', '"بدل الإيجار"', '"بدل الإيجار الأصلي', '"يوم التعديل"']
    if any(term not in order for term in required):
        raise ValueError("Order definition operation changed")
    owner = order.split('يأتي: "المالك" - ', 1)[1].split('".', 1)[0]
    tenant = order.split('"المستأجر"- ', 1)[1].split('".', 1)[0]
    rent_extension = order.split('(3) في نهاية تعريف "بدل الإيجار" يأتي:', 1)[1].split('"')[1]
    extra = order.split('"بدل الإيجار الأصلي- ', 1)[1].split('\n"يوم التعديل"', 1)[0].rstrip()
    #Keep the source's literal إرادة wording; the court corroborates mapping and
    #applicability, not permission to silently rewrite the legislative quotation.
    for i, line in enumerate(lines):
        if line.startswith(starts[0]):
            lines[i] = "وتعني لفظة (المالك) " + owner.rstrip(".") + "."
        elif line.startswith(starts[1]):
            lines[i] = "وتشمل لفظة (المستأجر) " + tenant.rstrip(".") + "."
        elif line.startswith(starts[2]):
            lines[i] += " " + rent_extension
    return "\n".join(lines) + "\nبدل الإيجار الأصلي: " + extra + '\nيوم التعديل: "25 آذار ب 5749 (1 نيسان 1989)".'


def build(originals, legislation, pages, pdf_url):
    units, legs = copy.deepcopy(originals), copy.deepcopy(legislation)
    if len(units) != 32 or len({u["unit_id"] for u in units}) != 32:
        raise ValueError("Expected32 verified source records")
    lm = {leg["maqam_id"]: leg for leg in legs}
    source_by_number = {doc: {s["number"]: s for s in data.values()} for doc, data in pages.items()}
    order = source_by_number[43][2]
    template = copy.deepcopy(units[0])
    for index, unit in enumerate(units):
        doc, number, suffix = unit["legislation"]["maqam_id"], unit["article_no"], unit.get("article_suffix") or ""
        if doc == 41:
            #No invented blanket repeal; retain independently verified evidence.
            unit.update(needs_review=True, article_status="applicability_held")
            unit["flags"] = list(dict.fromkeys([*unit["flags"], "current_law_review"]))
            continue
        unit["needs_review"] = False
        unit["flags"] = [f for f in unit["flags"] if f not in HOLD_FLAGS]
        if doc in {40, 43}:
            unit.update(article_status="amendment_record")
            unit["flags"].append("amendment_act_only")
            continue
        unit["article_status"] = "effective_source_checked"
        if doc == 39 and number == 3:
            unit["historical_text"] = unit["text"]
            unit["text"] = reconcile_definitions(unit["text"], order["text"])
            unit.update(verification="verified_page_text", source_item_url=order["url"],
                source_url=order["url"], original_source_item_url=unit["source_item_url"],
                source_item_id=None, raw_snapshot=snapshot(43).relative_to(ROOT).as_posix(),
                amendment_provenance=[{"maqam_id": 43, "article_no": 2,
                    "source_url": order["url"], "source_target_label": 2, "resolved_target_article": 3,
                    "corroboration": [PUBLISHER, COURT], "method": "publisher_and_court_definition_mapping"}])
        elif doc == 39 and number == 4 and not suffix:
            src = source_by_number[39][4]["text"]
            title = unit.get("article_title")
            unit["historical_text"] = src[len(title) + 1:] if title and src.startswith(title + "\n") else src
            evidence = source_by_number[40][2]
            unit["amendment_provenance"] = [{"maqam_id": 40, "article_no": 2, "source_url": evidence["url"]}]
            unit.update(original_source_item_url=unit["source_item_url"], source_item_url=evidence["url"],
                        source_url=evidence["url"], source_item_id=None,
                        raw_snapshot=snapshot(40).relative_to(ROOT).as_posix())
        elif doc == 39 and number == 5 and suffix:
            unit["amendment_provenance"] = [{"maqam_id": 43, "article_no": 3,
                "source_url": unit["source_item_url"], "corroboration": PUBLISHER}]
            if suffix == "أ":
                old = "ما بين 3 كانون ثاني وبين 31 كانون أول 1964"
                if unit["text"].count(old) != 1:
                    raise ValueError("Unexpected rent-period source gap")
                unit["historical_text"] = unit["text"]
                unit["text"] = unit["text"].replace(old, "ما بين 3 كانون ثاني 1955 وبين 31 كانون أول 1964", 1)
                unit["amendment_provenance"].append({"source_url": PUBLISHER,
                    "method": "official_publisher_missing_year_corroboration", "restored_year": 1955})
                unit["verification"] = "verified_page_text"
        if doc == 42:
            unit["applicability_evidence"] = {"source_url": "https://www.courts.gov.ps/userfiles/file/العقارات الوقفية.pdf",
                "pages": [8, 9], "scope": "Court discussion confirms1964 statute and its defined waqf tenancy exception; not blanket coverage of every waqf lease"}
        unit["sha256"] = sha(unit["text"])
        units[index] = extract(unit)
    new_leg = copy.deepcopy(lm[40])
    new_leg.update(maqam_id=1364, title="قرار بقانون رقم (35) لسنة 2022م بشأن تعديل قانون المالكين والمستأجرين رقم (62) لسنة 1953م وتعديلاته",
        number=35, year=2022, kind="قرار بقانون", article_count=4, relations=[],
        source_url="https://maqam.najah.edu/legislation/1364/", pdf_href=pdf_url,
        text_source="reviewed_pdf_transcription", status_source="reviewed_source",
        sha256=PDF_HASH, superseded_by=None, superseded_verified=None, requires_review=False)
    legs.append(new_leg)
    lm[1364] = new_leg
    for number, text in ACT.items():
        unit = copy.deepcopy(template)
        evidence = {"maqam_id": 1364, "article_no": number, "pdf_sha256": PDF_HASH,
            "pdf_pages": [2] if number == 4 else [1],
            "source_url": pdf_url + ("#page=2" if number == 4 else "#page=1")}
        unit.update(unit_id=f"maqam:1364:art:{number}", legislation={"maqam_id": 1364},
            article_no=number, article_suffix="", article_title=None, title_inferred=False,
            part=None, chapter=None, order=number, text=text, lead_in=None, paragraphs=[],
            paragraph_kind=None, historical_text=None, amendment_notes=[],
            flags=["references_not_extracted"] if number in {3, 4} else ["amendment_act_only"],
            needs_review=False, article_status="operative_act_provision" if number in {3, 4} else "amendment_record",
            verification="pdf_transcribed_checked", pdf_compared=True, text_source="reviewed_pdf_transcription",
            source_page_url="https://maqam.najah.edu/legislation/1364/", source_item_url=evidence["source_url"],
            source_url=evidence["source_url"], source_item_id=None, raw_snapshot=snapshot(1364).with_name("source.pdf").relative_to(ROOT).as_posix(),
            transcription="data/transcriptions/tenancy_2022_reviewed.json", amendment_provenance=[evidence],
            valid_from="2022-07-24", valid_until=None, refs_in=[], refs_out=[], delegates_to=[],
            delegated_from=[], judgment_count=0, sha256=sha(text),
            verification_evidence={"method": "reviewed_2022_pdf", "review_date": DATE})
        units.append(extract(unit))
    inserted = copy.deepcopy(next(u for u in units if u["unit_id"] == "maqam:1364:art:2"))
    inserted.update(unit_id="maqam:39:art:4:bis", legislation={"maqam_id": 39},
        article_no=4, article_suffix="مكرر", article_title=None, order=4, text=DEPOSIT,
        flags=["references_not_extracted"], article_status="effective_source_checked", needs_review=False,
        sha256=sha(DEPOSIT), historical_text=None)
    units.append(extract(inserted))
    lm[39]["article_count"] = 13
    lm[39]["relations"].append({"to": 1364, "relation": "amended_by", "verified": True,
                               "derived_from": "reviewed_pdf_insertion"})
    for leg in legs:
        leg["requires_review"] = leg["maqam_id"] == 41
        leg["content_issue"] = ("1963 temporary waqf text: source verified, relationship to1964 still held; no blanket repeal inferred"
                                if leg["maqam_id"] == 41 else
                                "Reviewed tenancy core; West Bank scope and contract-date/waqf conditions must be preserved; not complete historical coverage")
    for unit in units:
        unit["legislation"] = copy.deepcopy(lm[unit["legislation"]["maqam_id"]])
    check_article_counts(legs, units)
    return units, legs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    bases = [folder / f"{name}.before-reconciliation.jsonl" for name in ["units", "legislation"]]
    original, legs = [read_jsonl(base if base.exists() else folder / f"{name}.jsonl")
                      for name, base in zip(["units", "legislation"], bases)]
    pages = {doc: source_articles(snapshot(doc).read_bytes(), doc) for doc in [39, 40, 41, 42, 43]}
    amendment = next(s for s in pages[40].values() if s["number"] == 2)
    insertion = next(s for s in pages[43].values() if s["number"] == 3)
    for unit in original:
        doc = unit["legislation"]["maqam_id"]
        if audit(unit, pages[doc].get(unit.get("source_item_id")), amendment, insertion)[0]:
            raise ValueError(f"Baseline source verification failed:{unit['unit_id']}")
    pdf = snapshot(1364).with_name("source.pdf")
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != PDF_HASH:
        raise ValueError("2022 PDF differs from reviewed source")
    proof_folder = ROOT / "data/verification" / DOMAIN
    corroboration = json.loads((proof_folder / "publisher-corroboration.json").read_text(encoding="utf-8"))
    if corroboration.get("definition_target") != 3 or corroboration.get("rent_period_start") != "3 كانون ثاني 1955":
        raise ValueError("Missing publisher corroboration")
    court = normalize_search_text(BeautifulSoup((proof_folder / "judgment-11058.html").read_bytes(), "html.parser").get_text(" ", strip=True))
    if "اكثر من نصف" not in court or "المادة الثالثة" not in court:
        raise ValueError("Court corroboration changed")
    units, legs = build(original, legs, pages, pdf.with_name("source-url.txt").read_text(encoding="utf-8"))
    lm = {leg["maqam_id"]: leg for leg in legs}
    for other in (ROOT / "data/corpus").glob("*/legislation.jsonl"):
        if other.parent != folder and set(lm).intersection(l["maqam_id"] for l in read_jsonl(other)):
            raise ValueError("Shared legislation ownership conflict")
    if len({u["unit_id"] for u in units}) != len(units):
        raise ValueError("Duplicate IDs")
    summary = {"applied": args.write, "units": len(units),
        "searchable": sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units),
        "held": [u["unit_id"] for u in units if u["needs_review"]],
        "inserted": "maqam:39:art:4:bis", "definition_target": 3,
        "unresolved_scope": "Six1963 waqf records held; no invented repeal; complete historical applicability not certified",
        "database_changed": False}
    if len(units) != 37 or summary["searchable"] != 21:
        raise ValueError("Unexpected prepared coverage")
    if args.write:
        for name, records, backup in zip(["units", "legislation"], [units, legs], bases):
            path = folder / f"{name}.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        for path, record in [(proof_folder / "reconciliation.json", summary),
            (ROOT / "data/transcriptions/tenancy_2022_reviewed.json", {"pdf_sha256": PDF_HASH, "texts": ACT})]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        readme = folder / "README_FIRST.txt"
        backup = folder / "README_FIRST.before-reconciliation.txt"
        if not backup.exists():
            backup.write_bytes(readme.read_bytes())
        readme.write_text("PREPARED CORE:37 records,21 searchable. Definition mapping resolved to main3; missing rent-period year1955 corroborated by official publisher;2022act1364 adds4bis.1964 waqf scope reviewed;6 older1963 records remain held, not declared repealed. Sources/history/backups retained. No DB changes or embeddings. Load --expect-searchable 21; chunk/token checks still required. See docs/TENANCY_VERIFICATION.md.\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
