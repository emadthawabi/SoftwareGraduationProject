"""Audit the supplied criminal corpus against dated, locally saved sources.

Text fidelity is separate from eligibility. No network or database writes.
The 2026 amendment still requires transcription and temporal consolidation.
"""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import check_article_counts, read_jsonl
from legal_rag.source_policy import current_text_allowed

DATE = "2026-12-09"
DOMAIN = "criminal_procedure"
ROOT = Path(__file__).resolve().parents[1]
ARCHIVAL = {1242, 73, 71, 1373}
# Reviewed operations in 2014 act 17, with the later 2018 replacement of 302.
REPLACEMENTS = {5: 3, 137: 4, 169: 6, 281: 7, 328: 9, 334: 10, 339: 11}
FUTURE_TARGETS = {72, 186, 229, 231, 244, 245, 247, 302, 304, 306,
                  319, 324, 329, 333, 372}
# These existing holds were not operative changes to the ordinary articles.
RELEASED_HOLDS = {
    313: "Act2165 article12 inserts a SEPARATE313 bis, without replacing ordinary313",
    369: "No operation on369 in the reviewed2014/2018/2026 acts; supplied hold had no amendment note",
    486: "Act2165 article12 inserts a chapter in BookII; the note at486 does not amend486",
}
# Gazette PDF page numbers are one-based file pages, not printed page numbers.
FUTURE_OPERATIONS = [
    {"act_article": 2, "target": 72, "operation": "replace_paragraph2_add3", "pdf_pages": [1, 2]},
    {"act_article": 3, "target": 186, "operation": "replace", "pdf_pages": [2]},
    {"act_article": 4, "target": 229, "operation": "add_paragraphs5_6", "pdf_pages": [2, 3]},
    {"act_article": 5, "target": 231, "operation": "replace", "pdf_pages": [3]},
    {"act_article": 6, "target": 244, "operation": "replace", "pdf_pages": [3]},
    {"act_article": 7, "target": 245, "operation": "repeal", "pdf_pages": [3]},
    {"act_article": 8, "target": 247, "operation": "repeal", "pdf_pages": [3]},
    {"act_article": 9, "target": 302, "operation": "replace", "pdf_pages": [4]},
    {"act_article": 10, "target": 304, "operation": "replace", "pdf_pages": [4]},
    {"act_article": 11, "target": 306, "operation": "repeal", "pdf_pages": [4]},
    {"act_article": 12, "target": 313, "article_suffix": "bis", "operation": "insert_separate_article_and_chapter", "pdf_pages": [4, 5, 6]},
    {"act_article": 13, "target": 319, "operation": "replace_paragraph2", "pdf_pages": [6]},
    {"act_article": 14, "target": 324, "operation": "replace", "pdf_pages": [6, 7]},
    {"act_article": 15, "target": 329, "operation": "replace", "pdf_pages": [7]},
    {"act_article": 16, "target": 333, "operation": "renumber_existing_as1_add2", "pdf_pages": [7]},
    {"act_article": 17, "target": 372, "operation": "delete_specified_phrase", "pdf_pages": [7]},
]
# Visually checked against both pages of Gazette 193, printed pages 76-77.
PDF_HASHES = {
    1: "99ea7a908f5c9aeb8d0d26d40de81a938c7684fb3815d0f5537b4fab619584ab",
    2: "ac7dcd2c6c26fbe21a456e09fd4894102ac5ffc66dd562fb0dc6d0167cf5bcef",
    3: "ed28a038452ee476871377dc817b738a4a48c5752cbff9b6cefceadca6cc4dd7",
}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def space(text):
    return re.sub(r"\s+", " ", text or "").strip()


def numbered(text):
    # Only paragraph markers at actual line starts; never normalize Arabic letters.
    return space(re.sub(r"(?m)^\s*(\d+)\s*[-.]\s*", r"\1. ", text))


def snapshot(number):
    return ROOT / f"data/raw/maqam/legislation/{number}/{DATE}/verification-page.html"


def sources(number):
    soup = BeautifulSoup(snapshot(number).read_bytes(), "html.parser")
    result = {}
    for dt in soup.find_all("dt"):
        a = dt.find("a", href=re.compile(rf"^/legislation/{number}/item/\d+/?$"))
        if not a:
            continue
        dd = dt.find_next_sibling()
        if dd is None or dd.name != "dd":
            raise ValueError("Missing immediate article body")
        lines = "\n".join(p.get_text("\n", strip=True)
                          for p in dd.find_all("p", recursive=False))
        title, _, body = lines.partition("\n")
        # Keep by item ID: the source itself has repeated article numbers.
        item = int(re.search(r"/item/(\d+)", a["href"])[1])
        nums = re.findall(r"\d+", a.get_text())
        result[item] = {"number": int(nums[0]), "title": title, "body": body,
                        "combined": lines, "url": "https://maqam.najah.edu" + a["href"]}
    return result


def operative(source):
    # Reviewed amendment clauses introduce replacement wording with a colon.
    prefix, sep, body = source["body"].partition(":")
    if not sep:
        raise ValueError(f"Missing replacement boundary: {prefix}")
    return body.strip()


def replace_paragraph(text, number, replacement):
    pattern = rf"(?ms)^\s*{number}\s*[-.]\s*.*?(?=^\s*\d+\s*[-.]\s*|\Z)"
    result, count = re.subn(pattern, lambda _: replacement.rstrip() + "\n", text)
    if count != 1:
        raise ValueError("Ambiguous paragraph replacement")
    return result.strip()


def audit(units):
    pages = {n: sources(n) for n in [20, 1242, 73, 71, 254]}
    by_no = {n: {r["number"]: r for r in page.values()} for n, page in pages.items()}
    rows = []
    for u in units:
        doc, num = u["legislation"]["maqam_id"], u["article_no"]
        method, match, evidence = "html-exact-whitespace", False, []
        source = pages.get(doc, {}).get(u.get("source_item_id"))
        combined = "\n".join(s for s in [u.get("article_title"), u["text"]] if s)
        if source and source["number"] == num:
            match = space(combined) == space(source["combined"])
            evidence = [source["url"]]
        if doc == 20 and num in {*REPLACEMENTS, 4, 153, 302}:
            base = by_no[20][num]
            if num == 302:
                amended = by_no[71][1]
                expected = operative(amended)
            else:
                actnum = {4: 2, 153: 5}.get(num, REPLACEMENTS.get(num))
                amended = by_no[73][actnum]
                expected = operative(amended)
                if num in {4, 153}:
                    para = 2 if num == 4 else 3
                    replacement = expected if num == 4 else "3- " + expected
                    expected = replace_paragraph(base["body"], para, replacement)
            match = (space(u.get("article_title")) == space(base["title"])
                     and numbered(u["text"]) == numbered(expected))
            method = "reviewed-amendment-reconstruction"
            evidence = [base["url"], amended["url"]]
        elif doc == 73 and num in {2, 3, 4, 5, 8, 9, 11}:
            # Independently reviewed wrapper differences. Operative bodies MUST match.
            candidate = u["text"].partition(":")[2]
            match = bool(candidate) and space(candidate) == space(operative(source))
            match = match and space(u.get("article_title")) == space(source["title"])
            method = "reviewed-wrapper-variation-operative-body-exact"
        elif doc == 73 and num == 12:
            match = space(u["text"]) == space(source["body"])
            match = match and u.get("article_title") == "الإلغاء" and source["title"] == "الالغاء"
            method = "reviewed-title-spelling-variation"
        elif doc == 71 and num == 4:
            match = (space(u["text"]) == space(source["body"])
                     and u.get("article_title") == "التنفيذ والسريان"
                     and source["title"] == "السريان والنفاذ")
            method = "reviewed-title-variation"
        elif doc == 1373:
            match = digest(u["text"]) == PDF_HASHES.get(num)
            method = "visually-reviewed-pdf-body-sha256"
            evidence = ["https://maqam.najah.edu/legislation/1373/"]
        rows.append({"unit_id": u["unit_id"], "matched": match, "method": method,
                     "evidence_urls": evidence, "text_sha256": digest(u["text"]),
                     "source_text": source["combined"] if source and not match else None})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    units = read_jsonl(folder / "units.jsonl")
    legs = read_jsonl(folder / "legislation.jsonl")
    if any(u["legislation"]["maqam_id"] == 2165 for u in units):
        raise ValueError("Corpus is temporally reconciled; use reconcile_criminal, not the baseline verifier")
    if len(units) != len({u["unit_id"] for u in units}):
        raise ValueError("Duplicate unit IDs")
    check_article_counts(legs, units)
    original_texts = [u["text"] for u in units]
    report = audit(units)
    for u, row in zip(units, report, strict=True):
        doc, num = u["legislation"]["maqam_id"], u["article_no"]
        flags = list(u.get("flags", []))
        # Archive amendment wrappers even when their transcription is verified.
        if doc in ARCHIVAL:
            flags = list(dict.fromkeys([*flags, "amendment_act_only"]))
        if doc == 20 and num in RELEASED_HOLDS and row["matched"]:
            u["article_status"] = "effective_source_checked"
            flags = [f for f in flags if f != "amendment_pending"]
            u["temporal_review"] = {
                "review_date": DATE, "decision": "misplaced_hold_removed",
                "reason": RELEASED_HOLDS[num],
                "scope": "Reviewed supplied acts only; not assurance of amendment completeness",
                "source": "https://maqam.najah.edu/legislation/2165/",
            }
        if doc == 20 and num in FUTURE_TARGETS:
            # Do not silently apply a repeal before its commencement date.
            u["article_status"] = "amendment_pending"
            flags = [f for f in flags if f != "repealed"]
            flags = list(dict.fromkeys([*flags, "amendment_pending"]))
        held = not row["matched"] or u.get("article_status") == "amendment_pending"
        u["verification"] = ("pdf_transcribed_checked" if doc == 1373 else "verified_html") if row["matched"] else "unverified"
        u["flags"] = flags
        u["needs_review"] = held
        u["pdf_compared"] = doc == 1373 and row["matched"]
        path = snapshot(doc) if doc != 1373 else snapshot(doc).with_name("amendment.pdf")
        u["raw_snapshot"] = path.relative_to(ROOT).as_posix()
        u["verification_evidence"] = {
            **row, "review_date": DATE, "snapshot_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "scope": "Text/title fidelity to specified sources, not all-amendments completeness or jurisdiction validation",
            "current_retrieval_allowed": current_text_allowed(u) and row["matched"],
        }
        row["held_for_current_retrieval"] = not u["verification_evidence"]["current_retrieval_allowed"]
    assert original_texts == [u["text"] for u in units]
    summary = {"review_date": DATE, "total": len(units),
               "source_verified": sum(r["matched"] for r in report),
               "unverified_ids": [r["unit_id"] for r in report if not r["matched"]],
               "eligible": sum(not r["held_for_current_retrieval"] for r in report),
               "released_unrelated_holds": [u["unit_id"] for u in units
                   if u["legislation"]["maqam_id"] == 20
                   and u["article_no"] in RELEASED_HOLDS and not u["needs_review"]],
               "main_law_review_ids": [u["unit_id"] for u in units if u["legislation"]["maqam_id"] == 20 and u["needs_review"]],
               "2026_amendment": {"maqam_id": 2165, "published": "2026-10-20",
                   "commencement_clause": "article 19: ninety days after publication",
                   "ninety_day_date": "2027-01-18", "status_as_of_review": "not_yet_in_force",
                   "transcription_pending": True, "inserted_313_bis_missing": True,
                   "operations": FUTURE_OPERATIONS},
               "records": report}
    out = ROOT / "data/verification" / DOMAIN / "source-comparison.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.write:
        for leg in legs:
            leg["requires_review"] = True
            leg["content_issue"] = ("Source-fidelity review completed; see source-comparison.json. "
                                    "2026 amendment not yet in force on review date; temporal consolidation pending. "
                                    "No assurance of amendment completeness.")
            if leg["maqam_id"] == 2165:
                leg["effective_date_review"] = summary["2026_amendment"]
        for name, records in [("units", units), ("legislation", legs)]:
            path = folder / f"{name}.jsonl"
            backup = folder / f"{name}.before-source-verification.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, ensure_ascii=True, indent=2))
    print("Verification labels:", dict(Counter(u["verification"] for u in units)))
    print("Applied:", args.write)


if __name__ == "__main__":
    main()
