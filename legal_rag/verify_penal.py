"""Source-fidelity audit for penal_code; unresolved amendments remain held.

Uses saved2026-12-09 Maqam HTML. --write applies only evidence-backed extraction
repairs/labels with backups. No database, model API or automatic consolidation.
"""

import argparse
import copy
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import check_article_counts, is_searchable, read_jsonl

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-09"
DOMAIN = "penal_code"
# Explicit operation targets in the reviewed supplied amendments. Missing inserted
# provisions27a-e,407 letters and20bis are reported separately, not conflated with
# ordinary articles. Territorial/application review of military orders is pending.
TARGETS = {14, 15, 24, 26, 27, 94, 98, 99, 114, 120, 124, 125, 126,
           185, 187, 208, 421}
REPEALS = {308: (38, 3), 340: (35, 1)}
PROVISIONAL = {24, 94, 98, 99, 114, 120, 124, 125, 126}


def space(text):
    return re.sub(r"\s+", " ", text or "").strip()


def snapshot(number):
    return ROOT / f"data/raw/maqam/legislation/{number}/{DATE}/verification-page.html"


def sources(number):
    soup = BeautifulSoup(snapshot(number).read_bytes(), "html.parser")
    records = {}
    for dt in soup.find_all("dt"):
        a = dt.find("a", href=re.compile(rf"^/legislation/{number}/item/\d+/?$"))
        if a is None:
            continue
        dd = dt.find_next_sibling()
        if dd is None or dd.name != "dd":
            raise ValueError("Missing immediate article boundary")
        item = int(re.search(r"/item/(\d+)", a["href"])[1])
        if item in records:
            raise ValueError("Repeated item identity")
        records[item] = {
            "number": int(re.findall(r"\d+", a.get_text())[0]),
            "text": "\n".join(p.get_text("\n", strip=True) for p in dd.find_all("p", recursive=False)),
            "alerts": [p.get_text(" ", strip=True) for p in dd.select(".alert")],
            "url": "https://maqam.najah.edu" + a["href"],
        }
    return records


def note_text(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return space(text.replace("\\", "").replace("**", ""))


def repair(unit, source):
    """Remove only independently matched website metadata; retain legal wording."""
    result = copy.deepcopy(unit)
    changes = []
    if re.fullmatch(r"\*\*\d+\s+أحكام قضائية\*\*", unit.get("article_title") or ""):
        result["article_title"] = None
        changes.append("judgment_counter_removed_from_title")
    title = result.get("article_title")
    target = source["text"]
    if title:
        first, sep, rest = target.partition("\n")
        if sep and space(first) == space(title):
            target = rest
    # Do not perform broad regex deletion of legal references. Require the complete
    # independently extracted source passage as suffix and exact alert-prefix match.
    pattern = r"\s+".join(re.escape(w) for w in target.split()) + r"\s*\Z"
    match = re.search(pattern, result["text"]) if target.strip() else None
    if match and result["text"][:match.start()].strip():
        prefix = result["text"][:match.start()]
        if source["alerts"] and note_text(prefix) == note_text(" ".join(source["alerts"])):
            result["text"] = result["text"][match.start():]
            changes.append("matched_website_alert_prefix_removed")
    return result, changes


def body(source, title):
    first, sep, rest = source["text"].partition("\n")
    return rest if sep and space(first) == space(title) else source["text"]


def amended_match(unit, source, acts):
    n = unit["article_no"]
    evidence = []
    expected = None
    base = body(source, unit.get("article_title"))
    if n == 24:
        act = acts[219][2]
        match = re.search(r"(?m)^24-\s*(.+)$", act["text"])
        expected = match[1] if match else None
        evidence = [act["url"]]
    elif n == 94:
        act = acts[216][2]
        if "السابعة" not in act["text"] or "التاسعة" not in act["text"] or base.count("السابعة") != 1:
            raise ValueError("Reviewed94 substitution boundary changed")
        expected = base.replace("السابعة", "التاسعة", 1)
        evidence = [act["url"]]
    elif n in {98, 114}:
        act = acts[37 if n == 98 else 36][1]
        expected = act["text"].partition(":")[2].strip()
        if n == 98:
            quoted = re.fullmatch(r'"(.*)"\.', expected, re.S)
            expected = quoted[1] + "." if quoted else expected
        evidence = [act["url"]]
    elif n == 99:
        act = acts[38][2]
        addition = act["text"].partition(":")[2].strip()
        phrase = "ولها أن تخفض كل عقوبة جنائية أخرى إلى النصف"
        if phrase not in acts[215][3]["text"]:
            raise ValueError("Reviewed99 paragraph3 replacement changed")
        amended, count = re.subn(r"(?m)^3\s*[-.]\s*.*$", "3- " + phrase + ".", base)
        if count != 1:
            raise ValueError("Ambiguous99 paragraph3 boundary")
        expected = amended + "\n" + addition
        evidence = [act["url"], acts[215][3]["url"]]
    elif n in {120, 124, 125, 126}:
        act = acts[217][2]
        phrase = "واذا كانت الدولة الاجنبية عدوة فتكون العقوبة الاعدام"
        if phrase not in act["text"]:
            raise ValueError("Reviewed addition changed")
        expected = base.rstrip() + "\n" + phrase
        evidence = [act["url"]]
    def normalize(text):
        return space(re.sub(r"(?m)^\s*(\d+)\s*[-.]\s*", r"\1. ", text))

    return expected is not None and normalize(expected) == normalize(unit["text"]), evidence


def audit(units, legs):
    pages = {leg["maqam_id"]: sources(leg["maqam_id"]) for leg in legs}
    acts = {n: {r["number"]: r for r in page.values()} for n, page in pages.items() if n != 33}
    hashes = {n: hashlib.sha256(snapshot(n).read_bytes()).hexdigest() for n in pages}
    result, rows = [], []
    for original in units:
        if original["legislation"]["maqam_id"] != 33:
            raise ValueError("Expected main-law-only baseline; review new act records separately")
        source = pages[33].get(original.get("source_item_id"))
        if not source or source["number"] != original["article_no"]:
            raise ValueError("Missing or ambiguous article source identity")
        u, changes = repair(original, source)
        combined = "\n".join(t for t in [u.get("article_title"), u["text"]] if t)
        match = space(combined) == space(source["text"])
        method, evidence = "structural_html_whitespace_comparison", [source["url"]]
        if not match and u["article_no"] in PROVISIONAL:
            match, links = amended_match(u, source, acts)
            evidence.extend(links)
            method = "explicit_supplied_amendment_comparison"
        flags = [f for f in u.get("flags", []) if not f.startswith("source_review:")]
        held = u["article_no"] in TARGETS or u.get("article_status") == "amendment_pending"
        if held and "current_law_review" not in flags:
            flags.append("current_law_review")
        if not match:
            flags.append("source_review:text_mismatch")
            if "current_law_review" not in flags:
                flags.append("current_law_review")
        u["verification"] = "verified_html" if match else "unverified"
        u["flags"] = flags
        u["needs_review"] = held or not match
        u["raw_snapshot"] = snapshot(33).relative_to(ROOT).as_posix()
        u["sha256"] = hashlib.sha256(u["text"].encode("utf-8")).hexdigest()
        # Repaired passages retain exact source wording but old derived paragraph
        # boundaries cannot be trusted after removing website prefixes.
        if "matched_website_alert_prefix_removed" in changes:
            u.update(paragraphs=[], paragraph_kind=None, lead_in=None)
        u["verification_evidence"] = {"method": method, "review_date": DATE,
            "source_match": match, "evidence_urls": evidence,
            "snapshots": {str(n): hashes[n]
                          for n in {33, *[int(re.search(r"/legislation/(\d+)", url)[1]) for url in evidence]}},
            "scope": "Text fidelity only; unresolved amendments remain excluded; no amendment completeness assurance",
            "extraction_repairs": changes}
        rows.append({"unit_id": u["unit_id"], "matched": match, "method": method,
                     "repairs": changes, "amendment_hold": held,
                     "before_title": original.get("article_title"), "after_title": u.get("article_title"),
                     "before_text": original["text"] if changes else None,
                     "after_text": u["text"] if changes else None,
                     "source_text": source["text"] if not match else None,
                     "evidence_urls": evidence})
        result.append(u)
    return result, rows, acts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    units = read_jsonl(folder / "units.jsonl")
    legs = read_jsonl(folder / "legislation.jsonl")
    if len(units) != 476 or any(u["legislation"]["maqam_id"] != 33 for u in units):
        raise ValueError("Corpus is no longer the476-record baseline; use reconcile_penal instead")
    check_article_counts(legs, units)
    if len(units) != len({u["unit_id"] for u in units}):
        raise ValueError("Duplicate unit IDs")
    updated, records, acts = audit(units, legs)
    legmap = {l["maqam_id"]: l for l in legs}
    summary = {"review_date": DATE, "total": len(units), "source_verified": sum(r["matched"] for r in records),
               "unmatched": [r["unit_id"] for r in records if not r["matched"]],
               "eligible": sum(is_searchable(u, legmap[33]) for u in updated),
               "repairs": dict(Counter(reason for r in records for reason in r["repairs"])),
               "held_ids": [u["unit_id"] for u in updated if u["needs_review"]],
               "repealed_retained_ids": [u["unit_id"] for u in updated if u.get("article_status") == "repealed"],
               "missing_insertions": ["maqam:33:art:20:bis", "27 lettered provisions", "407 lettered provisions"],
               "amendment_source_article_counts": {n: len(r) for n, r in acts.items()},
               "duplicate_sources": {"canonical": 223, "duplicate": 213,
                   "same_article_texts": [r["text"] for r in acts[223].values()] == [r["text"] for r in acts[213].values()]},
               "pdf_scope_reviewed": {"546": "9 articles: additions14/15, insertion20bis, changes185/187; transcription pending",
                                      "1570": "3 PDF articles, HTML incomplete: replacement208; transcription pending"},
               "applied": args.write, "records": records}
    if args.write:
        for leg in legs:
            if leg["maqam_id"] == 33:
                leg["content_issue"] = "Source review applied; amendments and inserted provisions still require consolidation. See penal_code/source-comparison.json"
            leg["requires_review"] = True
        for name, data in [("units", updated), ("legislation", legs)]:
            path = folder / f"{name}.jsonl"
            backup = folder / f"{name}.before-source-verification.jsonl"
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8")
    output = ROOT / "data/verification/penal_code/source-comparison.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
