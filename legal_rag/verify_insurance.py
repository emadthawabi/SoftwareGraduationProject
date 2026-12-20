"""Audit supplied insurance articles against saved HTML and reviewed amendment PDF.

--write records fidelity labels with backups. Staging holds remain: this command
does not establish current-law completeness, load a database or generate vectors.
"""

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path

from legal_rag.load import check_article_counts, is_searchable, read_jsonl
from legal_rag.verify_execution import compare, source_articles, whitespace

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-20"
DOMAIN = "insurance_law"
COUNTS = {9: 191, 10: 3, 177: 12}
REVIEWED_PDF_SHA256 = "1aa5006eefd309f6ac2800a80b1f68be036c2d8509decb0efc50342e2eb5b876"
# Visually transcribed from act41/2018, articles2/3, Gazette special19 pp42/43.
# These are replacement texts, not extra numbered articles of the original law.
PDF_TEXT = {
    170: '''1. ينشأ بمقتضى أحكام هذا القانون صندوق يسمى "الصندوق الفلسطيني لتعويض مصابي حوادث الطرق"، يتمتع بالشخصية الاعتبارية والاستقلال المالي والإداري، والأهلية القانونية الكاملة لمباشرة كافة الأعمال والنشاطات التي تكفل تحقيق مهام الصندوق.
2. يصدر مجلس الوزراء الأنظمة المالية والإدارية اللازمة لتنظيم أعمال الصندوق.
3. تخضع أعمال الصندوق لرقابة وإشراف الهيئة وفقاً لتعليمات تصدر عن الهيئة بهذا الخصوص.''',
    171: '''1. يتولى إدارة الصندوق مجلس إدارة يتكون من:
أ. وكيل وزارة المالية والتخطيط رئيساً
ب. موظف من موظفي الفئة العليا في وزارة الاقتصاد الوطني يتم تسميته من قبل وزير الاقتصاد الوطني عضواً
ج. مدير عام إدارة التأمين في هيئة سوق رأس المال عضواً
د. أحد خبراء التأمين تعينه الهيئة عضواً
هـ. أمين عام الاتحاد الفلسطيني لشركات التأمين عضواً
2. يصدر مجلس الوزراء نظاماً يحدد مهام مجلس إدارة الصندوق، وآلية عمله، وتنظيم انعقاد جلساته.''',
}


def snapshot(doc):
    return ROOT / f"data/raw/maqam/legislation/{doc}/{DATE}/verification-page.html"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pdf_words(text):
    # Only layout and optional Arabic vowel marks; do not normalize letters,
    # remove punctuation/numbers, or alter the legal wording.
    return whitespace(re.sub(r"[\u064b-\u0652]", "", text))


def repair_and_compare(original, source):
    """Return an auditable copy; repairs are narrowly scoped to reviewed records."""
    unit = copy.deepcopy(original)
    repairs = []
    source = copy.deepcopy(source)
    doc, number = unit["legislation"]["maqam_id"], unit["article_no"]
    if source is None:
        return unit, ["missing_source_item"], repairs
    if doc == 177 and number in {7, 12}:
        prefix, separator, last = source["text"].rpartition("\n")
        if separator and last == "تطبيقات قضائية":
            source["text"] = prefix
            repairs.append("comparison_omitted_terminal_website_heading")
    if doc in {10, 177} and unit.get("article_title") is None:
        title, separator, body = source["text"].partition("\n")
        if separator and whitespace(body) == whitespace(unit["text"]):
            unit["article_title"] = title
            repairs.append("source_heading_restored_to_title_metadata")
    if doc == 9 and number == 117:
        repaired = unit["text"].replace("\\-", "-")
        if repaired != unit["text"] and whitespace(repaired) == whitespace(source["text"]):
            unit["text"] = repaired
            unit["sha256"] = digest(repaired.encode("utf-8"))
            # Keep the derived paragraph representation consistent as well.
            for paragraph in unit.get("paragraphs", []):
                paragraph["text"] = paragraph["text"].replace("\\-", "-")
            if unit.get("lead_in"):
                unit["lead_in"] = unit["lead_in"].replace("\\-", "-")
            repairs.append("markdown_bullet_escapes_removed")
    issues = compare(unit, source)
    if original.get("sha256") != digest(original["text"].encode("utf-8")):
        issues.append("original_text_hash_mismatch")
    if doc == 9 and number in PDF_TEXT:
        evidence = original.get("verification_evidence") or {}
        if (pdf_words(unit["text"]) == pdf_words(PDF_TEXT[number])
                and evidence.get("amending_legislation") == 1088
                and evidence.get("amending_article") == number - 168):
            issues = [issue for issue in issues if issue != "text_or_title_mismatch"]
        else:
            issues.append("reviewed_pdf_text_or_amendment_identity_mismatch")
    return unit, issues, repairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    units, legs = (read_jsonl(folder / f"{name}.jsonl") for name in ["units", "legislation"])
    if len(units) != 206 or len({u["unit_id"] for u in units}) != 206:
        raise ValueError("Expected206 unique supplied insurance articles")
    check_article_counts(legs, units)
    pages = {n: source_articles(snapshot(n).read_bytes(), n) for n in COUNTS}
    for n, count in COUNTS.items():
        if (len(pages[n]) != count
                or {r["number"] for r in pages[n].values()} != set(range(1, count + 1))):
            raise ValueError(f"Unexpected article coverage in source{n}")
    ids = {leg["maqam_id"] for leg in legs}
    for other in (ROOT / "data/corpus").glob("*/legislation.jsonl"):
        if other.parent != folder and ids.intersection(x["maqam_id"] for x in read_jsonl(other)):
            raise ValueError(f"Shared legislation needs ownership review: {other.parent.name}")
    pdf = snapshot(1088).with_name("source.pdf")
    pdf_hash = digest(pdf.read_bytes())
    if pdf_hash != REVIEWED_PDF_SHA256:
        raise ValueError("Amendment PDF differs from visually reviewed evidence")
    hashes = {n: digest(snapshot(n).read_bytes()) for n in COUNTS}
    output, rows = [], []
    for original in units:
        doc, number = original["legislation"]["maqam_id"], original["article_no"]
        unit, issues, repairs = repair_and_compare(original, pages[doc].get(original.get("source_item_id")))
        is_pdf = doc == 9 and number in PDF_TEXT
        unit["verification"] = "unverified" if issues else ("pdf_checked" if is_pdf else "verified_html")
        unit["pdf_compared"] = is_pdf and not issues
        unit["needs_review"] = True
        unit["raw_snapshot"] = snapshot(doc).relative_to(ROOT).as_posix()
        unit["flags"] = list(dict.fromkeys([*unit.get("flags", []), "staging_only",
            "amendment_act_only" if doc == 10 else "current_law_review"]))
        unit["verification_evidence"] = {
            "method": "insurance_source_fidelity_v1", "review_date": DATE,
            "html_sha256": hashes[doc], "issues": issues, "extraction_repairs": repairs,
            "scope": "Article fidelity only; staging/current applicability holds retained",
        }
        if is_pdf:
            unit["verification_evidence"].update({
                "amending_legislation": 1088, "amending_article": number - 168,
                "pdf_sha256": pdf_hash, "pdf_pages": [1] if number == 170 else [1, 2],
                "gazette_pages": [42] if number == 170 else [42, 43],
                "source_url": pdf.with_name("source-url.txt").read_text(encoding="utf-8"),
                "raw_pdf": pdf.relative_to(ROOT).as_posix(),
            })
        rows.append({"unit_id": unit["unit_id"], "matched": not issues,
                     "issues": issues, "repairs": repairs})
        output.append(unit)
    lm = {l["maqam_id"]: l for l in legs}
    summary = {"review_date": DATE, "applied": args.write, "units": len(output),
        "verified_html": sum(u["verification"] == "verified_html" for u in output),
        "pdf_checked": sum(u["verification"] == "pdf_checked" for u in output),
        "unmatched": [r["unit_id"] for r in rows if r["issues"]],
        "current_eligible": sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in output),
        "metadata_only_documents": [l["maqam_id"] for l in legs if not l["article_count"]],
        "pending": ["Ingest standalone1088 articles4/5 and remaining act clauses",
                    "Review1995 fund decision177 against2005/2018 provisions",
                    "Review missing related texts and confirmed repeal chain",
                    "Validate paragraph boundaries before chunking"],
        "database_changed": False, "records": rows}
    if args.write:
        if summary["unmatched"]:
            raise ValueError(f"Refusing write with unmatched articles: {summary['unmatched']}")
        for leg in legs:
            leg["requires_review"] = True
            leg["content_issue"] = ("Supplied article fidelity reviewed; staging retained pending applicability/reconciliation"
                                    if leg["article_count"] else "Full text missing; metadata only, not source-text verified")
        lm = {leg["maqam_id"]: leg for leg in legs}
        for unit in output:
            unit["legislation"] = copy.deepcopy(lm[unit["legislation"]["maqam_id"]])
        for name, records in [("units", output), ("legislation", legs)]:
            path = folder / f"{name}.jsonl"
            backup = folder / f"{name}.before-source-verification.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    report = ROOT / "data/verification/insurance_law/source-comparison.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
