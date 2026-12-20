"""Verify supplied tenancy source fidelity without clearing applicability holds.

Includes scoped1958 phrase substitution and1989 inserted-provision extraction.
No legal wording rewrite, database writes or model API calls.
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
DOMAIN = "landlords_and_tenants_law"
COUNTS = {39: 8, 40: 3, 41: 6, 42: 6, 43: 5}


def snapshot(doc):
    return ROOT / f"data/raw/maqam/legislation/{doc}/{DATE}/verification-page.html"


def insertions(source):
    """Extract the four explicitly labelled additions, preserving each full span."""
    matches = list(re.finditer(r"(?m)^5([أبجد])\.\s*", source["text"]))
    if [m[1] for m in matches] != list("أبجد"):
        raise ValueError("Expected exactly5أ/5ب/5ج/5د in order1271 article3")
    if source["number"] != 3 or "بعد المادة 5 من القانون يأتي:" not in source["text"][:matches[0].start()]:
        raise ValueError("Insertion instructions changed")
    return {match[1]: source["text"][match.end():matches[i + 1].start()
            if i + 1 < len(matches) else len(source["text"])].strip()
            for i, match in enumerate(matches)}


def audit(unit, source, amendment=None, insertion_source=None):
    doc, n = unit["legislation"]["maqam_id"], unit["article_no"]
    suffix = unit.get("article_suffix") or ""
    proof = None
    if doc == 39 and n == 5 and suffix:
        if insertion_source is None:
            return ["missing_insertion_source"], None
        bodies = insertions(insertion_source)
        issues = []
        if suffix not in bodies or unit["unit_id"] != f"maqam:39:art:5{suffix}":
            issues.append("insertion_identity_mismatch")
        if whitespace(unit["text"]) != whitespace(bodies.get(suffix, "")):
            issues.append("insertion_body_mismatch")
        if unit.get("source_item_url") != insertion_source["url"]:
            issues.append("insertion_citation_mismatch")
        expected_item = int(insertion_source["url"].rstrip("/").rsplit("/", 1)[1])
        if unit.get("source_item_id") != expected_item:
            issues.append("insertion_source_item_identity_mismatch")
        if unit.get("sha256") != hashlib.sha256(unit["text"].encode("utf-8")).hexdigest():
            issues.append("stored_text_hash_mismatch")
        proof = {"maqam_id": 43, "article_no": 3, "inserted_number": 5,
                 "article_suffix": suffix, "source_url": insertion_source["url"],
                 "scope": "Explicit inserted wording only; applicability remains held"}
        return issues, proof
    issues = compare(unit, source)
    if doc == 39 and n == 4 and source and amendment:
        instruction = amendment["text"]
        if (amendment["number"] != 2 or "المادة (4)" not in instruction
                or "البند (أ) من الفقرة (1)" not in instruction
                or "خمسة عشر يوماً" not in instruction or "ثلاثين يوماً" not in instruction
                or source["text"].count("خمسة عشر يوماً") != 1):
            raise ValueError("Unexpected1958 amendment operation")
        expected = source["text"].replace("خمسة عشر يوماً", "ثلاثين يوماً", 1)
        combined = "\n".join(t for t in [unit.get("article_title"), unit["text"]] if t)
        if whitespace(combined) == whitespace(expected):
            issues = [i for i in issues if i != "text_or_title_mismatch"]
            proof = {"maqam_id": 40, "article_no": 2, "source_url": amendment["url"],
                     "scope": "Explicit4(1)(a) phrase substitution only"}
        else:
            issues.append("amended_notice_period_text_mismatch")
    return issues, proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    units, legs = [read_jsonl(folder / f"{name}.jsonl") for name in ["units", "legislation"]]
    if len(units) != 32 or len({u["unit_id"] for u in units}) != 32:
        raise ValueError("Expected32 unique supplied records")
    check_article_counts(legs, units)
    pages = {doc: source_articles(snapshot(doc).read_bytes(), doc) for doc in COUNTS}
    for doc, count in COUNTS.items():
        if (len(pages[doc]) != count
                or {s["number"] for s in pages[doc].values()} != set(range(1, count + 1))):
            raise ValueError("Unexpected ordinary source coverage")
    ids = {leg["maqam_id"] for leg in legs}
    for other in (ROOT / "data/corpus").glob("*/legislation.jsonl"):
        if other.parent != folder and ids.intersection(l["maqam_id"] for l in read_jsonl(other)):
            raise ValueError("Shared legislation ownership requires review")
    amendment = next(s for s in pages[40].values() if s["number"] == 2)
    addition = next(s for s in pages[43].values() if s["number"] == 3)
    fingerprints = {doc: hashlib.sha256(snapshot(doc).read_bytes()).hexdigest() for doc in pages}
    originals = copy.deepcopy(units)
    rows = []
    for unit in units:
        doc = unit["legislation"]["maqam_id"]
        issues, proof = audit(unit, pages[doc].get(unit.get("source_item_id")), amendment, addition)
        unit["verification"] = "unverified" if issues else ("verified_page_text" if proof else "verified_html")
        unit["needs_review"] = True
        unit["flags"] = list(dict.fromkeys([*unit["flags"], "staging_only", "current_law_review"]))
        unit["verification_evidence"] = {"method": "tenancy_source_fidelity_v1", "review_date": DATE,
            "issues": issues, "source_html_sha256": fingerprints[doc], "selected_operation": proof,
            "scope": "Supplied text fidelity only; source numbering/temporal/territorial applicability still held"}
        if proof:
            unit["verification_evidence"]["amendment_html_sha256"] = fingerprints[proof["maqam_id"]]
            if unit.get("article_suffix"):
                #The summary heading is derived metadata, not part of order43's
                #literal inserted body. Keep its existing value but label honestly.
                unit["title_inferred"] = True
        source_doc = proof["maqam_id"] if unit.get("article_suffix") and proof else doc
        unit["raw_snapshot"] = snapshot(source_doc).relative_to(ROOT).as_posix()
        rows.append({"unit_id": unit["unit_id"], "issues": issues, "proof": proof})
    if any((a["text"], a["sha256"]) != (b["text"], b["sha256"])
           for a, b in zip(originals, units)):
        raise ValueError("Verification must not rewrite supplied legal bodies/hashes")
    lm = {leg["maqam_id"]: leg for leg in legs}
    summary = {"review_date": DATE, "applied": args.write, "units": len(units),
        "verified_html": sum(u["verification"] == "verified_html" for u in units),
        "verified_page_text": sum(u["verification"] == "verified_page_text" for u in units),
        "unmatched": [r["unit_id"] for r in rows if r["issues"]],
        "current_eligible": sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units),
        "pending": ["Order43art2 references definition article2 but main39 definitions are in3; no silent renumbering",
                    "Waqf1963/1964 applicability and temporal relationship",
                    "Inserted rent-increase provisions applicability and commencement",
                    "Paragraph/reference extraction before current-law preparation"],
        "database_changed": False, "records": rows}
    if args.write:
        if summary["unmatched"]:
            raise ValueError(f"Refusing write with mismatches:{summary['unmatched']}")
        for leg in legs:
            leg.update(requires_review=True,
                content_issue="Supplied text source-verified; staging retained for numbering/applicability/temporal reconciliation")
        for unit in units:
            unit["legislation"] = copy.deepcopy(lm[unit["legislation"]["maqam_id"]])
        for name, records in [("units", units), ("legislation", legs)]:
            path = folder / f"{name}.jsonl"
            backup = folder / f"{name}.before-source-verification.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    report = ROOT / "data/verification" / DOMAIN / "source-comparison.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
