"""Verify original evidence-law source fidelity without applying amendments.

Saved2026-12-16 sources only. --write records trust labels and retains all review
holds. No legal text, database or model API changes.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import check_article_counts, is_searchable, read_jsonl

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "evidence_law"
DATE = "2026-12-16"
TARGETS = {4, 19, 73, 83, 87, 88, 95, 130, 131, 132, 133, 140}
OLD_TERMS = ("السلطة الوطنية الفلسطينية", "رئيس السلطة الوطنية الفلسطينية")


def whitespace(text):
    return re.sub(r"\s+", " ", text or "").strip()


def snapshot(number):
    return ROOT / f"data/raw/maqam/legislation/{number}/{DATE}/verification-page.html"


def source_articles(html, number):
    soup = BeautifulSoup(html, "html.parser")
    result = {}
    for dt in soup.find_all("dt"):
        a = dt.find("a", href=re.compile(rf"^/legislation/{number}/item/\d+/?$"))
        if not a:
            continue
        dd = dt.find_next_sibling()
        if dd is None or dd.name != "dd":
            raise ValueError("Missing immediate dt/dd article boundary")
        nums = re.findall(r"\d+", a.get_text())
        item = int(re.search(r"/item/(\d+)", a["href"])[1])
        if len(nums) != 1 or item in result:
            raise ValueError("Ambiguous source article identity")
        result[item] = {"article_no": int(nums[0]),
            "text": "\n".join(p.get_text("\n", strip=True) for p in dd.find_all("p", recursive=False)),
            "url": "https://maqam.najah.edu" + a["href"]}
    return result


def compare(unit, source):
    if source is None:
        return ["source_item_missing"]
    issues = []
    number = unit["article_no"]
    if (source["article_no"] != number or unit["unit_id"] != f"maqam:8:art:{number}"
            or unit.get("article_suffix") or unit["kind"] != "article"):
        issues.append("article_identity_mismatch")
    combined = "\n".join(s for s in [unit.get("article_title"), unit["text"]] if s)
    if whitespace(combined) != whitespace(source["text"]):
        issues.append("text_or_title_mismatch")
    if unit.get("source_item_url") != source["url"]:
        issues.append("citation_url_mismatch")
    if unit.get("sha256") != hashlib.sha256(unit["text"].encode("utf-8")).hexdigest():
        issues.append("stored_text_hash_mismatch")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    units = read_jsonl(folder / "units.jsonl")
    legs = read_jsonl(folder / "legislation.jsonl")
    if (len(units) != 194 or len({u["unit_id"] for u in units}) != 194
            or any(u["legislation"]["maqam_id"] != 8 for u in units)):
        raise ValueError("Expected194 original main-law records; do not rerun on a reconciled corpus")
    check_article_counts(legs, units)
    snapshots = {n: snapshot(n).read_bytes() for n in [8, 1244, 1551]}
    pages = {n: source_articles(html, n) for n, html in snapshots.items()}
    if {s["article_no"] for s in pages[8].values()} != set(range(1, 195)):
        raise ValueError("Source coverage differs from articles1-194")
    before = [(u["article_title"], u["text"], u["sha256"]) for u in units]
    records = []
    for u in units:
        source = pages[8].get(u.get("source_item_id"))
        issues = compare(u, source)
        reasons = []
        if u["article_no"] in TARGETS:
            reasons.append("operative_amendment_not_reconciled")
        if any(term in u["text"] for term in OLD_TERMS):
            reasons.append("global_terminology_amendment_not_reconciled")
        # Preserve staging holds, including notes at ordinary24 and194. Their
        # release requires deciding insertion/global scope, not text matching alone.
        if u.get("article_status") == "amendment_pending" or "amendment_pending" in u.get("flags", []):
            reasons.append("existing_amendment_review_hold")
        flags = list(u.get("flags", []))
        if issues or reasons:
            flags = list(dict.fromkeys([*flags, "current_law_review"]))
        u["flags"] = flags
        u["verification"] = "verified_html" if not issues else "unverified"
        u["needs_review"] = bool(issues or reasons)
        u["raw_snapshot"] = snapshot(8).relative_to(ROOT).as_posix()
        u["verification_evidence"] = {"method": "evidence_dt_dd_source_fidelity_v1",
            "review_date": DATE, "snapshot_sha256": hashlib.sha256(snapshots[8]).hexdigest(),
            "source_url": source["url"] if source else None,
            "issues": issues, "current_law_hold_reasons": reasons,
            "scope": "Original article identity/text/title/citation/hash fidelity; not amendment consolidation, paragraph structure or exhaustive currency"}
        records.append({"unit_id": u["unit_id"], "source_verified": not issues,
            "issues": issues, "held": u["needs_review"], "hold_reasons": reasons,
            "source_text": source["text"] if source and issues else None})
    assert before == [(u["article_title"], u["text"], u["sha256"]) for u in units]
    legmap = {l["maqam_id"]: l for l in legs}
    summary = {"review_date": DATE, "applied": args.write, "total": len(units),
        "source_verified": sum(r["source_verified"] for r in records),
        "unmatched": [r["unit_id"] for r in records if r["issues"]],
        "held_ids": [r["unit_id"] for r in records if r["held"]],
        "partial_eligible": sum(is_searchable(u, legmap[8]) for u in units),
        "missing_insertions": ["maqam:8:art:24:bis", "maqam:8:art:131:bis"],
        "amendments": {"1244": {"html_articles": len(pages[1244]), "pdf_pages_reviewed": 4,
            "scope": "global terminology, replacements/additions and24bis/131bis; PDF transcription/reconciliation pending",
            "html_quality": "PDF differs in several words/list markers; do not blindly consolidate HTML wording"},
            "1551": {"html_articles": len(pages[1551]), "pdf_pages_reviewed": 1,
                "scope": "4 PDF articles; article2 replaces main130; transcription/reconciliation pending"}},
        "snapshots": {str(n): hashlib.sha256(html).hexdigest() for n, html in snapshots.items()},
        "database_changed": False, "records": records}
    if args.write:
        for leg in legs:
            leg["requires_review"] = True
            leg["content_issue"] = "Original194 articles source-checked; amendment consolidation and missing inserted provisions pending. Do not load as completed current law."
        for name, data in [("units", units), ("legislation", legs)]:
            path = folder / f"{name}.jsonl"
            backup = folder / f"{name}.before-source-verification.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8")
    out = ROOT / "data/verification/evidence_law/source-comparison.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
