"""Verify supplied public-retirement text; preserve all current-law staging holds.

Uses saved2026-12-20 HTML, explicit2007/2018 operations and immutable backups.
No database/model API calls and no full amendment consolidation.
"""

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import check_article_counts, is_searchable, read_jsonl
from legal_rag.verify_execution import compare, source_articles, whitespace

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-20"
DOMAIN = "public_retirement_law"
SELECTED = {1: (108, 2), 13: (108, 4), 16: (206, 3), 17: (206, 3),
            18: (206, 5), 19: (206, 3), 22: (108, 5), 24: (108, 6)}


def snapshot(doc):
    return ROOT / f"data/raw/maqam/legislation/{doc}/{DATE}/verification-page.html"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def typography(text):
    # Scoped transcription comparison only: quotes/commas/layout and a terminal
    # full stop, not numbers, letters, internal decimal points or legal conditions.
    return whitespace(text.translate(str.maketrans("", "", '“”"،,'))).rstrip(".")


def body(unit, source):
    title = unit.get("article_title")
    if title and source["text"].startswith(title + "\n"):
        return source["text"][len(title) + 1:]
    raise ValueError("Expected source title boundary")


def expected_selected(unit, source, amendments):
    number = unit["article_no"]
    original = body(unit, source)
    doc, article = SELECTED[number]
    amendment = next(s["text"] for s in amendments[doc].values() if s["number"] == article)
    if number == 1:
        return original + "\n" + amendment.split(":", 1)[1].strip()
    if number == 13:
        return amendment.split(":", 1)[1].strip()
    if number in {16, 17, 19}:
        if "(16، 17، 18، 19، 26، 28)" not in amendment or "(المشغل)" not in amendment:
            raise ValueError("Unexpected employer-term operation")
        return original.replace("الحكومة", "المشغل")
    if number == 18:
        return amendment.split(":", 1)[1].strip()
    if number == 22:
        if "ثلاثة أشهر، وربع السنة" not in amendment or "سنة ميلادية" not in amendment:
            raise ValueError("Unexpected reporting-period operation")
        return original.replace("ثلاثة أشهر", "سنة ميلادية").replace("ربع السنة", "سنة ميلادية")
    if number == 24:
        first = amendment.split(":", 1)[1].strip()
        remainder = re.search(r"(?m)^2\.[\s\S]*", original)
        if remainder is None:
            raise ValueError("Missing unchanged second paragraph")
        return first + "\n" + remainder[0]
    raise ValueError("Unsupported selected amendment")


def audit(original, source, amendments):
    unit = copy.deepcopy(original)
    repairs = []
    doc, number = unit["legislation"]["maqam_id"], unit["article_no"]
    if source and doc == 206 and number == 14:
        fixed = unit["text"].replace("\\_", "_")
        expected = "\n".join(t for t in [unit.get("article_title"), fixed] if t)
        if fixed != unit["text"] and whitespace(expected) == whitespace(source["text"]):
            unit["text"] = fixed
            unit["sha256"] = sha(fixed)
            for paragraph in unit.get("paragraphs", []):
                paragraph["text"] = paragraph["text"].replace("\\_", "_")
            if unit.get("lead_in"):
                unit["lead_in"] = unit["lead_in"].replace("\\_", "_")
            repairs.append("markdown_underscore_escapes_removed")
    issues = compare(unit, source)
    if original.get("sha256") != sha(original["text"]):
        issues.append("original_text_hash_mismatch")
    proof = None
    if source and doc == 102 and number in SELECTED:
        expected = expected_selected(unit, source, amendments)
        if typography(expected) == typography(unit["text"]):
            issues = [i for i in issues if i != "text_or_title_mismatch"]
            amending_doc, article = SELECTED[number]
            amendment = next(s for s in amendments[amending_doc].values() if s["number"] == article)
            proof = {"maqam_id": amending_doc, "article_no": article,
                     "source_url": amendment["url"], "operation": "selected_source_text_operation",
                     "scope": "Fidelity of selected supplied wording, not complete current-law consolidation"}
        else:
            issues.append("selected_amendment_text_mismatch")
    return unit, issues, repairs, proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    units, legs = [read_jsonl(folder / f"{name}.jsonl") for name in ["units", "legislation"]]
    if len(units) != 147 or len({u["unit_id"] for u in units}) != 147:
        raise ValueError("Expected147 distinct supplied retirement articles")
    check_article_counts(legs, units)
    pages = {doc: source_articles(snapshot(doc).read_bytes(), doc) for doc in [102, 206, 108]}
    for doc, count in [(102, 126), (206, 21), (108, 18)]:
        if (len(pages[doc]) != count
                or {s["number"] for s in pages[doc].values()} != set(range(1, count + 1))):
            raise ValueError(f"Unexpected source coverage for{doc}")
    ids = {leg["maqam_id"] for leg in legs}
    for other in (ROOT / "data/corpus").glob("*/legislation.jsonl"):
        if other.parent != folder and ids.intersection(x["maqam_id"] for x in read_jsonl(other)):
            raise ValueError("Shared document ownership needs review")
    hashes = {doc: hashlib.sha256(snapshot(doc).read_bytes()).hexdigest() for doc in pages}
    output, records = [], []
    for original in units:
        doc = original["legislation"]["maqam_id"]
        unit, issues, repairs, proof = audit(original, pages[doc].get(original.get("source_item_id")), pages)
        unit["verification"] = "unverified" if issues else ("verified_page_text" if proof else "verified_html")
        unit["needs_review"] = True
        unit["flags"] = list(dict.fromkeys([*unit["flags"], "staging_only",
            "amendment_act_only" if doc == 206 else "current_law_review"]))
        unit["raw_snapshot"] = snapshot(doc).relative_to(ROOT).as_posix()
        unit["verification_evidence"] = {"method": "retirement_source_fidelity_v1",
            "review_date": DATE, "original_html_sha256": hashes[doc], "issues": issues,
            "extraction_repairs": repairs, "selected_amendment": proof,
            "scope": "Supplied text fidelity, not current/historical/territorial applicability"}
        if proof:
            unit["verification_evidence"]["amendment_html_sha256"] = hashes[proof["maqam_id"]]
        output.append(unit)
        records.append({"unit_id": unit["unit_id"], "issues": issues, "repairs": repairs, "proof": proof})
    #1568 is27/2023, NOT48/2022, even where main-page annotations link it wrongly.
    soup = BeautifulSoup(snapshot(1568).read_bytes(), "html.parser")
    identity = whitespace(soup.get_text(" ", strip=True))
    if not re.search(r"السنة\s+2023\s+الرقم\s+27", identity):
        raise ValueError("Cannot confirm actual identity of1568")
    lm = {leg["maqam_id"]: leg for leg in legs}
    old_identity = {key: lm[1568][key] for key in ["title", "number", "year"]}
    lm[1568].update(title="قرار بقانون رقم (27) لسنة 2023م بتعديل قانون التقاعد العام رقم (7) لسنة 2005م وتعديلاته",
                    number=27, year=2023, status_source="verified_maqam_identity")
    for leg in legs:
        leg["requires_review"] = True
        leg["content_issue"] = ("Supplied text fidelity reviewed; current-law reconciliation pending; staging excluded"
                                if leg["article_count"] else "Metadata only; amendment text not ingested")
        for relation in leg.get("relations", []):
            if relation["to"] == 1568:
                relation["title"] = lm[1568]["title"]
                relation["verified"] = False
                relation["derived_from"] = "source_link_identity_corrected_scope_pending"
    for unit in output:
        unit["legislation"] = copy.deepcopy(lm[unit["legislation"]["maqam_id"]])
    pending_path = folder / "related_metadata_pending.jsonl"
    pending = read_jsonl(pending_path)
    for row in pending:
        if row.get("year") == 2023 and row.get("number") == 27:
            row.update(maqam_id=1568, status="identity_resolved_text_pending")
    if not any(r.get("year") == 2022 and r.get("number") == 48 for r in pending):
        pending.append({"title": "قرار بقانون رقم (48) لسنة 2022م بشأن تعديل قانون التقاعد العام رقم (7) لسنة 2005م وتعديلاته",
                        "year": 2022, "number": 48, "maqam_id": None, "status": "identity_and_reconciliation_pending",
                        "source_url": "https://maqam.najah.edu/media/uploads/2022/10/legislations/تعديل_قانون_تقاعد.pdf"})
    summary = {"review_date": DATE, "applied": args.write, "units": len(output),
        "verified_html": sum(u["verification"] == "verified_html" for u in output),
        "verified_page_text": sum(u["verification"] == "verified_page_text" for u in output),
        "unmatched": [r["unit_id"] for r in records if r["issues"]],
        "current_eligible": sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in output),
        "metadata_identity_correction": {"maqam_id": 1568, "before": old_identity,
                                         "after": {k: lm[1568][k] for k in old_identity}},
        "pending": ["Full2007/2018/2022/2023 reconciliation including obsolete116",
                    "2020 repealed act/repeal and2008 temporal review",
                    "Paragraph/table structure and commencement review"],
        "database_changed": False, "records": records}
    if args.write:
        if summary["unmatched"]:
            raise ValueError(f"Refusing write: {summary['unmatched']}")
        for name, data in [("units", output), ("legislation", legs), ("related_metadata_pending", pending)]:
            path = folder / f"{name}.jsonl"
            backup = folder / f"{name}.before-source-verification.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8")
    report = ROOT / "data/verification/public_retirement_law/source-comparison.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
