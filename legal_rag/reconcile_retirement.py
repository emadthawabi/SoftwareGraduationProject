"""Prepare the reviewed retirement core with source history; no DB/API writes."""

import argparse
import copy
import html
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import check_article_counts, is_searchable, read_jsonl
from legal_rag.paragraphs import DEFINITION, extract, slice_paragraphs
from legal_rag.retirement_amendment_text import (
    ADDITION_2023,
    EFFECTIVE,
    HASHES,
    MAP,
    PAGES,
    PARTIAL,
    REPLACEMENTS,
    texts,
)
from legal_rag.verify_execution import source_articles
from legal_rag.verify_retirement import DATE, audit, sha, snapshot

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "public_retirement_law"
HOLDS = {"staging_only", "current_law_review", "provisional_amendment", "paragraphs_pending"}
ACTIVE = {206: {13, 15, 18, 19, 21}, 108: {15, 16, 18}, 1398: {17, 19, 20},
          1568: {3, 4}, 381: {1, 2, 3}}


def change_paragraph(text, number, replacement):
    """Replace exactly one top-level paragraph, preserving all other bytes."""
    matches = list(re.finditer(r"(?m)^\s*" + str(number) + r"[.\-]\s*", text))
    if len(matches) != 1:
        raise ValueError(f"Expected one top-level paragraph{number}")
    start = matches[0].start()
    following = re.search(r"(?m)^\s*\d+[.\-]\s*", text[matches[0].end():])
    end = matches[0].end() + following.start() if following else len(text)
    return text[:start] + (replacement.rstrip() + "\n" if replacement and end < len(text)
                          else replacement) + text[end:]


def clean_quote(text):
    #Curly quotation delimiters drift into line middles in extracted2018 HTML.
    return text.replace("“", "").replace("”", "").strip().strip('"').rstrip(".").strip() + "."


def structure(unit):
    if unit["unit_id"] != "maqam:102:art:1":
        return extract(unit)
    result = copy.deepcopy(unit)
    text = unit["text"]
    matches = [m for m in DEFINITION.finditer(text) if m.start() > text.find(":")]
    labels = [m[1] for m in matches]
    if len(matches) < 2 or len(labels) != len(set(labels)):
        raise ValueError("Ambiguous retirement definitions")
    result.update(paragraphs=slice_paragraphs(text, matches, labels),
                  paragraph_kind="definitions", lead_in=text[:matches[0].start()].strip())
    return result


def metadata(template, doc, title, number, year, count, pdf_url=None):
    leg = copy.deepcopy(template)
    leg.update(maqam_id=doc, title=title, number=number, year=year, kind="قرار بقانون",
        article_count=count, relations=[], sha256=sha(title), source_url=f"https://maqam.najah.edu/legislation/{doc}/",
        text_source="reviewed_pdf_transcription", pdf_href=pdf_url, requires_review=False,
        status_source="reviewed_source", superseded_by=None, superseded_verified=None,
        content_issue="Reviewed retirement amendment scope; not exhaustive ancillary-law coverage")
    return leg


def build(originals, legislation, pages, urls):
    """Build current main126 plus source acts; no invented amendment article IDs."""
    if len(originals) != 147 or len({u["unit_id"] for u in originals}) != 147:
        raise ValueError("Expected verified147-record baseline")
    originals, legs = copy.deepcopy(originals), copy.deepcopy(legislation)
    lm = {leg["maqam_id"]: leg for leg in legs}
    for doc, number, year, count, title in [
        (1398, 48, 2022, 20, "قرار بقانون رقم (48) لسنة 2022م بشأن تعديل قانون التقاعد العام رقم (7) لسنة 2005م وتعديلاته"),
        (381, 15, 2020, 3, "قرار بقانون رقم (15) لسنة 2020م بشأن إلغاء قرار بقانون رقم (12) لسنة 2020م بشأن تعديل قانون التقاعد العام"),
        (360, 12, 2020, 0, "قرار بقانون رقم (12) لسنة 2020م بشأن تعديل قانون التقاعد العام رقم (7) لسنة 2005م"),
        (520, 7, 2020, 0, "مرسوم رقم (7) لسنة 2020م بشأن استبدال ممثل وزارة المالية في عضوية مجلس إدارة هيئة التقاعد الفلسطينية")]:
        if doc in lm:
            raise ValueError("Unexpected duplicate amendment metadata")
        leg = metadata(lm[102], doc, title, number, year, count, urls.get(doc))
        if doc == 360:
            leg.update(superseded_by=381, superseded_verified=True, status="مُلغى",
                       text_source="metadata_only", content_issue="Repealed by381art1; no current provisions applied")
        if doc == 520:
            leg.update(kind="مرسوم", text_source="metadata_only", requires_review=True,
                       content_issue="Individual appointment; metadata only, not a general current board-composition rule")
        legs.append(leg)
        lm[doc] = leg
    sources = {doc: {s["number"]: s for s in data.values()} for doc, data in pages.items()}
    acts = texts()
    acts[108] = {n: s["text"] for n, s in sources[108].items()}
    # Correct the known bidirectional date extraction; no signature in operative text.
    acts[108][18] = "على الجهات المختصة كافة، كل فيما يخصه، تنفيذ أحكام هذا القرار بقانون، ويعمل به من تاريخ 01/09/2006م، بعد نشره في الجريدة الرسمية."
    main = {u["article_no"]: u for u in originals if u["legislation"]["maqam_id"] == 102}
    changes = {n: [] for n in main}

    def proof(doc, article):
        evidence = {"maqam_id": doc, "article_no": article, "valid_from": EFFECTIVE[doc]}
        if doc in HASHES:
            evidence.update(pdf_sha256=HASHES[doc], pdf_pages=PAGES[doc][article],
                source_url=urls[doc] + f"#page={PAGES[doc][article][0]}",
                raw_snapshot=f"data/raw/maqam/legislation/{doc}/{DATE}/source.pdf")
        else:
            evidence.update(source_url=sources[doc][article]["url"],
                raw_snapshot=snapshot(doc).relative_to(ROOT).as_posix())
        return evidence

    def set_text(n, text, doc, article):
        main[n]["text"] = text
        changes[n].append(proof(doc, article))

    # Start from each saved main-page body, not the8 provisionally edited inputs.
    for n, unit in main.items():
        source = sources[102][n]["text"]
        title = unit.get("article_title")
        if title and not source.startswith(title + "\n"):
            raise ValueError("Main source title/body boundary changed")
        unit["text"] = source[len(title) + 1:] if title else source
        unit["historical_text"] = unit["text"]
    #2007 operations still material after the2022 full replacements.
    text = main[8]["text"]
    c = re.search(r"(?m)^ج\. .*", text)
    if c is None:
        raise ValueError("Missing main8 paragraph1(c)")
    text = text[:c.start()] + "ج. موظفو الهيئات المحلية والمؤسسات العامة." + text[c.end():]
    text = change_paragraph(text, 2, "2. موظفو مؤسسات العمل الأهلي والمجتمع المدني والقطاع الخاص والعمال الخاضعين لأحكام قانون العمل وموظفو وأعضاء النقابات المهنية ومنتسبوها، وينظم ذلك بلائحة تصدر عن مجلس الوزراء.")
    set_text(8, text, 206, 2)
    set_text(12, "أولاً: " + main[12]["text"] + "\nثانياً: تتولى إدارة التقاعد العام إدارة كافة هذه الحسابات والإشراف عليها وتؤول إليها كافة الصلاحيات المخولة لأية إدارة سابقة، وتنفيذ أحكام القوانين السارية بهذا الخصوص وفقاً لأحكام هذا القانون.", 206, 4)
    for n in [16, 17, 18, 19, 26, 28]:
        set_text(n, main[n]["text"].replace("الحكومة", "المشغل"), 206, 3)
    set_text(18, clean_quote(sources[206][5]["text"].split(":", 1)[1]), 206, 5)
    for n, replacement in [
        (2, "2. المشتركون الذين أكملوا عشرين سنة خدمة مقبولة لأغراض التقاعد من الذكور وخمسة عشر سنة للإناث وبلوغ سن (55) سنة يحصلون على تقاعد شيخوخة."),
        (3, "3. الحد الأدنى من سنوات المساهمة للحصول على تقاعد شيخوخة هو (25) سنة خدمة للذكور و(20) سنة خدمة للإناث مقبولة لأغراض التقاعد وبلوغ سن (50) سنة.")]:
        set_text(27, change_paragraph(main[27]["text"], n, replacement), 206, 7)
    # Retain tab-delimited source table verbatim, preserving its headings/cell text.
    table = sources[206][9]["text"].split("بالجدول التالي:", 1)[1].strip()
    set_text(34, "يوزع الراتب التقاعدي على الورثة وفقاً للجدول التالي:\nجدول رقم (2)\n" + table, 206, 9)
    replacement = sources[206][10]["text"].split('التالي"', 1)[1].strip()
    set_text(36, change_paragraph(main[36]["text"], 1, "1. " + replacement), 206, 10)
    set_text(118, sources[206][12]["text"].split(":", 1)[1].strip(), 206, 12)
    #2018 surviving operations;2022 fully supersedes its25/110/113/116 changes.
    set_text(1, main[1]["text"] + "\n" + clean_quote(sources[108][2]["text"].split(":", 1)[1]), 108, 2)
    set_text(8, main[8]["text"].rstrip() + "\n" + clean_quote(sources[108][3]["text"].split(":", 1)[1]), 108, 3)
    set_text(13, clean_quote(sources[108][4]["text"].split(":", 1)[1]), 108, 4)
    set_text(22, main[22]["text"].replace("ثلاثة أشهر", "سنة ميلادية").replace("ربع السنة", "سنة ميلادية"), 108, 5)
    set_text(24, change_paragraph(main[24]["text"], 1, clean_quote(sources[108][6]["text"].split(":", 1)[1])), 108, 6)
    set_text(26, clean_quote(sources[108][8]["text"].split(":", 1)[1]), 108, 8)
    set_text(29, change_paragraph(change_paragraph(main[29]["text"], 1, "1. دون سن التقاعد الإلزامي."), 2, ""), 108, 9)
    set_text(31, change_paragraph(main[31]["text"], 2, clean_quote(sources[108][10]["text"].split(":", 1)[1])), 108, 10)
    set_text(115, clean_quote(sources[108][12]["text"].split(":", 1)[1]).rstrip(".") + " " + main[115]["text"], 108, 12)
    set_text(118, main[118]["text"] + "\n" + clean_quote(sources[108][14]["text"].split(":", 1)[1]), 108, 14)
    #2022 operations. Whole replacements override earlier instructions; partial
    #changes preserve every other paragraph without renumbering.
    for n, text in REPLACEMENTS.items():
        set_text(n, text, 1398, MAP[n])
    for n, text in PARTIAL.items():
        if n == 110:
            boundary = re.search(r"(?m)^1[.\-]", main[n]["text"])
            if boundary is None:
                raise ValueError("Missing110 paragraph boundary")
            changed = text + "\n" + main[n]["text"][boundary.start():]
        else:
            changed = change_paragraph(main[n]["text"], int(text.split(".", 1)[0]), text)
        set_text(n, changed, 1398, MAP[n])
    # Main source flattened39(2)/(3) into lettered items. Corroborated against the
    # official consolidated39: integrity requirement is2; accountability clause3
    #is repealed. Preserve the board membership list, move only its final boundary.
    text = main[39]["text"]
    integrity = re.search(r"(?m)^د[‌]?\. (يشترط في جميع أعضاء المجلس.*)$", text)
    accountability = re.search(r"(?m)^ذ[‌]?\. يكون مجلس الإدارة.*$", text)
    if integrity is None or accountability is None:
        raise ValueError("Unexpected flattened39 source boundaries")
    set_text(39, text[:integrity.start()].rstrip() + "\n2. " + integrity[1], 1398, 8)
    set_text(25, main[25]["text"] + "\n" + ADDITION_2023, 1568, 2)
    output = []
    for n, unit in main.items():
        applied = changes[n]
        unit.update(article_status="effective_source_checked", needs_review=False,
                    flags=[f for f in unit["flags"] if f not in HOLDS],
                    chapter=html.unescape(unit.get("chapter") or "").strip() or None)
        if applied:
            last = applied[-1]
            if n in REPLACEMENTS or (unit.get("article_title") and "الحكومة" in unit["article_title"]):
                unit["original_article_title"] = unit["article_title"]
                unit["article_title"] = None
            unit.update(amendment_provenance=applied, valid_from=max(p["valid_from"] for p in applied),
                valid_until=None, original_source_item_url=unit.get("source_item_url"),
                source_item_url=last["source_url"], source_url=last["source_url"], source_item_id=None,
                raw_snapshot=last["raw_snapshot"], verification="pdf_transcribed_checked"
                if any(p["maqam_id"] in HASHES for p in applied) else "verified_page_text",
                pdf_compared=any(p["maqam_id"] in HASHES for p in applied),
                text_source="reconciled_from_reviewed_sources",
                transcription="data/transcriptions/retirement_amendments_reviewed.json")
        else:
            unit["historical_text"] = None
        unit["sha256"] = sha(unit["text"])
        output.append(structure(unit))
    template = originals[0]
    for doc in [206, 108, 1398, 1568, 381]:
        data = {n: s["text"] for n, s in sources[206].items()} if doc == 206 else acts[doc]
        for n, text in data.items():
            evidence = proof(doc, n)
            unit = copy.deepcopy(template)
            unit.update(unit_id=f"maqam:{doc}:art:{n}", legislation={"maqam_id": doc},
                article_no=n, article_suffix="", article_title=None, title_inferred=False,
                part=None, chapter=None, order=n, text=text, lead_in=None, paragraphs=[],
                paragraph_kind=None, historical_text=None, amendment_notes=[],
                flags=["references_not_extracted"] if n in ACTIVE[doc] else ["amendment_act_only"],
                needs_review=False, article_status="operative_act_provision" if n in ACTIVE[doc] else "amendment_record",
                verification="pdf_transcribed_checked" if doc in HASHES else "verified_html",
                pdf_compared=doc in HASHES, sha256=sha(text), text_source="reviewed_amendment_text",
                source_page_url=f"https://maqam.najah.edu/legislation/{doc}/",
                source_item_url=evidence["source_url"], source_url=evidence["source_url"], source_item_id=None,
                raw_snapshot=evidence["raw_snapshot"], valid_from=EFFECTIVE[doc], valid_until=None,
                amendment_provenance=[evidence], refs_in=[], refs_out=[], delegates_to=[], delegated_from=[],
                judgment_count=0, verification_evidence={"method": "reviewed_retirement_amendment_v1", "review_date": DATE})
            #206 source headings remain in its full archival/operative text.
            output.append(structure(unit))
        lm[doc].update(article_count=len(data), requires_review=False,
            pdf_href=urls.get(doc), text_source="reviewed_amendment_text")
    for leg in legs:
        if leg["maqam_id"] not in {360, 520}:
            leg.update(content_issue="Reviewed supplied2007/2018/2022/2023 core; ancillary/historical/territorial completeness not guaranteed", requires_review=False)
    lm[102]["relations"] = [r for r in lm[102]["relations"] if r["to"] != 1568] + [
        {"to": doc, "relation": "amended_by", "derived_from": "reviewed_source_identity", "verified": True}
        for doc in [1398, 1568]]
    for unit in output:
        unit["legislation"] = copy.deepcopy(lm[unit["legislation"]["maqam_id"]])
    check_article_counts(legs, output)
    return output, legs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    bases = [folder / f"{name}.before-reconciliation.jsonl" for name in ["units", "legislation"]]
    original, legs = [read_jsonl(base if base.exists() else folder / f"{name}.jsonl")
                      for name, base in zip(["units", "legislation"], bases)]
    pages = {doc: source_articles(snapshot(doc).read_bytes(), doc) for doc in [102, 206, 108]}
    for unit in original:
        doc = unit["legislation"]["maqam_id"]
        if audit(unit, pages[doc].get(unit.get("source_item_id")), pages)[1]:
            raise ValueError(f"Baseline verification failed:{unit['unit_id']}")
    urls = {}
    for doc, fingerprint in HASHES.items():
        if sha_bytes(snapshot(doc).with_name("source.pdf")) != fingerprint:
            raise ValueError("Reviewed PDF fingerprint mismatch")
        urls[doc] = snapshot(doc).with_name("source-url.txt").read_text(encoding="utf-8")
    for doc in [360, 520]:
        urls[doc] = snapshot(doc).with_name("source-url.txt").read_text(encoding="utf-8")
    #Primary2008 act expressly ends31/03/2008. Do not invent a Maqam ID or apply
    #its special military-retirement conditions as a current general rule.
    expired = ROOT / "data/raw/retirement/2026-12-20/act1-2008-president.html"
    text = BeautifulSoup(expired.read_bytes(), "html.parser").get_text(" ", strip=True)
    if "31/03/2008" not in text:
        raise ValueError("Cannot establish2008 temporal exclusion")
    units, legs = build(original, legs, pages, urls)
    ids = {leg["maqam_id"] for leg in legs}
    for other in (ROOT / "data/corpus").glob("*/legislation.jsonl"):
        if other.parent != folder and ids.intersection(l["maqam_id"] for l in read_jsonl(other)):
            raise ValueError("Shared amendment ownership requires review")
    lm = {leg["maqam_id"]: leg for leg in legs}
    if len({u["unit_id"] for u in units}) != len(units):
        raise ValueError("Duplicate IDs")
    summary = {"applied": args.write, "units": len(units), "main_provisions": 126,
        "searchable": sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units),
        "held": [u["unit_id"] for u in units if u["needs_review"]],
        "metadata_only": [leg["maqam_id"] for leg in legs if not leg["article_count"]],
        "excluded2008_until": "2008-03-31 inclusive",
        "reviewed_scope": "2007/2018/2022/2023 amendments and2020 repeal, not exhaustive ancillary-law certification",
        "database_changed": False}
    if args.write:
        for name, records, backup in zip(["units", "legislation"], [units, legs], bases):
            path = folder / f"{name}.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        pending_path = folder / "related_metadata_pending.jsonl"
        pending_backup = folder / "related_metadata_pending.before-reconciliation.jsonl"
        if not pending_backup.exists():
            pending_backup.write_bytes(pending_path.read_bytes())
        pending = read_jsonl(pending_backup)
        for row in pending:
            identity = (row.get("number"), row.get("year"))
            doc = {(15, 2020): 381, (12, 2020): 360, (7, 2020): 520,
                   (27, 2023): 1568, (48, 2022): 1398}.get(identity)
            if doc:
                row.update(maqam_id=doc, status="resolved_reviewed_core" if doc not in {360, 520}
                           else "repealed_metadata_only" if doc == 360 else "individual_appointment_metadata_only")
            if identity == (1, 2008):
                row.update(status="expired_temporal_provision", valid_until="2008-04-01",
                           source_url="https://president.ps/Main/ContentPage/873")
        pending_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in pending), encoding="utf-8")
        readme = folder / "README_FIRST.txt"
        backup = folder / "README_FIRST.before-reconciliation.txt"
        if not backup.exists():
            backup.write_bytes(readme.read_bytes())
        readme.write_text("PREPARED REVIEWED CORE:192 records;142 searchable (126 main +16 operative act provisions). Correct2022ID1398;1568 is2023. Article116 replaced;25 includes2023 paragraphs12/13.2008 expired;2020act360 repealed by381 and excluded;520 individual appointment metadata only. Original backups retained. No DB load or embeddings yet. Load --expect-searchable 142; chunks/token validation still required. See docs/RETIREMENT_VERIFICATION.md.\n", encoding="utf-8")
        for path, records in [
            (ROOT / "data/verification/public_retirement_law/reconciliation.json", summary),
            (ROOT / "data/transcriptions/retirement_amendments_reviewed.json",
             {"pdf_hashes": HASHES, "pages": PAGES, "texts": texts()})]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))


def sha_bytes(path):
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    main()
