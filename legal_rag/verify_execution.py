"""Verify execution-law source fidelity while retaining staging/historical holds.

Saved2026-12-16 sources only; --write preserves all original legal text/title/hash
fields and creates backups. No database or model API calls.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import check_article_counts, is_searchable, read_jsonl

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-16"
DOMAIN = "execution_law"


def whitespace(text):
    return re.sub(r"\s+", " ", text or "").strip()


def snapshot(number):
    return ROOT / f"data/raw/maqam/legislation/{number}/{DATE}/verification-page.html"


def source_articles(html, doc):
    soup = BeautifulSoup(html, "html.parser")
    result = {}
    for dt in soup.find_all("dt"):
        a = dt.find("a", href=re.compile(rf"^/legislation/{doc}/item/\d+/?$"))
        if not a:
            continue
        dd = dt.find_next_sibling()
        if dd is None or dd.name != "dd":
            raise ValueError("Missing immediate source article boundary")
        numbers = re.findall(r"\d+", a.get_text())
        item = int(re.search(r"/item/(\d+)", a["href"])[1])
        if len(numbers) != 1 or item in result:
            raise ValueError("Ambiguous source identity")
        paragraphs = dd.find_all("p", recursive=False)
        text = "\n".join(p.get_text("\n", strip=True) for p in paragraphs)
        artifact = None
        # Reviewed website artifact, not a legal clause. Remove only this exact
        # terminal heading in the known article; preserve raw HTML unchanged.
        prefix, separator, last = text.rpartition("\n")
        if (doc == 3 and int(numbers[0]) == 58 and separator
                and last == "تطبيقات قضائية"):
            text = prefix
            artifact = "trailing_case_law_heading_omitted"
        result[item] = {"number": int(numbers[0]), "label": a.get_text(" ", strip=True),
            "text": text,
            "url": "https://maqam.najah.edu" + a["href"], "artifact": artifact}
    return result


def compare(unit, source):
    if source is None:
        return ["missing_source_item"]
    issues = []
    doc, n = unit["legislation"]["maqam_id"], unit["article_no"]
    if source["number"] != n or unit["unit_id"] != f"maqam:{doc}:art:{n}" or unit.get("article_suffix"):
        issues.append("article_identity_mismatch")
    # Draft amendment records store the dt article label as their title. This is
    # valid identity metadata, not an extra line of operative amendment wording.
    title = unit.get("article_title")
    expected = (unit["text"] if whitespace(title) == whitespace(source["label"])
                else "\n".join(t for t in [title, unit["text"]] if t))
    if whitespace(expected) != whitespace(source["text"]):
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
    if (len(units) != 195 or len({u["unit_id"] for u in units}) != 195
            or {u["legislation"]["maqam_id"] for u in units} != {3, 1247}):
        raise ValueError("Expected172 original main articles plus23 historical amendment articles")
    check_article_counts(legs, units)
    pages = {n: source_articles(snapshot(n).read_bytes(), n) for n in [3, 1247]}
    for n, count in [(3, 172), (1247, 23)]:
        if len(pages[n]) != count or {r["number"] for r in pages[n].values()} != set(range(1, count + 1)):
            raise ValueError("Source coverage differs from supplied corpus")
    fingerprints = {n: hashlib.sha256(snapshot(n).read_bytes()).hexdigest() for n in pages}
    original = [(u["text"], u["article_title"], u["sha256"]) for u in units]
    rows = []
    for u in units:
        doc = u["legislation"]["maqam_id"]
        source = pages[doc].get(u.get("source_item_id"))
        issues = compare(u, source)
        u["verification"] = "unverified" if issues else "verified_html"
        u["raw_snapshot"] = snapshot(doc).relative_to(ROOT).as_posix()
        # Even a faithful original copy must remain outside current retrieval
        # until the2024 act has been consolidated. Retain explicit staging flags.
        u["needs_review"] = doc == 3 or bool(issues)
        u["flags"] = list(dict.fromkeys([*u.get("flags", []),
            *(["amendment_act_only"] if doc == 1247 else ["current_law_review"])]))
        u["verification_evidence"] = {"method": "execution_dt_dd_fidelity_v1", "review_date": DATE,
            "snapshot_sha256": fingerprints[doc], "issues": issues,
            "source_url": source["url"] if source else None,
            "source_artifact": source["artifact"] if source else None,
            "scope": "Original article identity/title/body/citation/hash fidelity; not current-law consolidation"}
        rows.append({"unit_id": u["unit_id"], "matched": not issues, "issues": issues,
            "source_artifact": source["artifact"] if source else None,
            "source_text": source["text"] if source and issues else None})
    assert original == [(u["text"], u["article_title"], u["sha256"]) for u in units]
    lm = {l["maqam_id"]: l for l in legs}
    summary = {"review_date": DATE, "applied": args.write, "total": len(units),
        "source_verified": sum(r["matched"] for r in rows),
        "unmatched": [r["unit_id"] for r in rows if r["issues"]],
        "main_original_articles": 172, "repealed_amendment_articles": 23,
        "current_eligible": sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units),
        "main_staging_review": [u["unit_id"] for u in units if u["legislation"]["maqam_id"] == 3 and u["needs_review"]],
        "missing_insertions": ["maqam:3:art:164:bis", "maqam:3:art:165:bis"],
        "pdf_scope_review": {
            "1813": {"pages": 10, "visually_reviewed_pages": [1, 4, 10], "act_articles": 32,
                "status": "Scope/commencement checked; full PDF transcription and reconciliation pending"},
            "352": {"visually_reviewed_pages": [1], "scope": "Emergency-bound imprisonment postponement, not an unconditional current rule"},
            "1345": {"visually_reviewed_pages": [1], "scope": "2022 suspension with an explicit dated limit; temporal review pending"},
            "1373": {"visually_reviewed_pages": [1], "scope": "Article1(3) repeals2022 act12; shared legislation already owned by another domain"}},
        "pdf_hashes": {str(n): hashlib.sha256(snapshot(n).with_name("source.pdf").read_bytes()).hexdigest()
                       for n in [1813, 352, 1345, 1373]},
        "database_changed": False, "records": rows}
    if args.write:
        for leg in legs:
            leg["requires_review"] = True
            leg["content_issue"] = "Source fidelity reviewed;2024 operative and temporal reconciliation pending; staging remains excluded."
        for name, data in [("units", units), ("legislation", legs)]:
            path = folder / f"{name}.jsonl"
            backup = folder / f"{name}.before-source-verification.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8")
    out = ROOT / "data/verification/execution_law/source-comparison.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in {"records", "main_staging_review"}}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
