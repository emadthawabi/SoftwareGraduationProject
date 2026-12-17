"""Prepare execution-law versions through the supplied reviewed2024 amendment.

Preview by default; --write saves corpus/transcription/audit files with backups.
Does not load PostgreSQL, duplicate shared1373, or call a model API.
"""

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from legal_rag.execution_amendment_text import EFFECTIVE, HASHES, PAGES, TEXTS, operative
from legal_rag.load import check_article_counts, is_searchable, read_jsonl
from legal_rag.paragraphs import extract
from legal_rag.reconcile_evidence import append_paragraph, replace_state_terms
from legal_rag.verify_execution import compare, snapshot, source_articles

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-17"
DOMAIN = "execution_law"
REPLACE = {1: 3, 3: 5, 4: 6, 5: 7, 7: 8, 8: 9, 15: 12, 16: 13,
           32: 17, 159: 24, 163: 25}
REPEAL = {28: 14, 31: 16, 33: 18}
PARTIAL = {9: 10, 10: 11, 30: 15, 34: 19, 85: 20, 155: 22, 156: 23}
APPEND = {2: (4, 5, False), 125: (21, 4, False), 165: (27, 2, True)}
# Operative clauses of the amendment itself: retain as independently retrievable
# sources, rather than hiding deadline transitions among archival replacements.
OPERATIVE_ACT = {29: "effective_transitional_provision", 30: "effective_enabling_provision",
                 32: "effective_commencement_provision"}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def paragraph_bounds(text, number):
    matches = list(re.finditer(rf"(?m)^[ \t]*{number}\s*[.-][ \t]*", text))
    if len(matches) != 1:
        raise ValueError(f"Missing or ambiguous paragraph{number}")
    match = matches[0]
    next_parent = re.search(r"(?m)^[ \t]*\d+\s*[.-][ \t]*", text[match.end():])
    end = match.end() + next_parent.start() if next_parent else len(text)
    return match.start(), end


def replace_paragraph(text, number, replacement):
    start, end = paragraph_bounds(text, number)
    separator = "\n" if text[end:] and replacement.strip() else ""
    return text[:start] + replacement.rstrip() + separator + text[end:]


def amendment_paragraphs(text):
    matches = list(re.finditer(r"(?m)^(\d+)\.\s*", text))
    result = {}
    for i, match in enumerate(matches):
        number = int(match[1])
        if number in result:
            raise ValueError("Repeated amendment paragraph")
        result[number] = text[match.start():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
    return result


def repeal_nested_item(text, parent, label):
    start, end = paragraph_bounds(text, parent)
    block = text[start:end]
    pattern = rf"(?ms)^[ \t]*{re.escape(label)}\)[ \t]*.*?(?=^[ \t]*[أبجدهـ]\)|\Z)"
    changed, count = re.subn(pattern, "", block)
    if count != 1:
        raise ValueError("Missing or ambiguous nested repeal boundary")
    return (text[:start] + changed + text[end:]).rstrip()


def build(originals, legislation, pdf_urls):
    units, legs = copy.deepcopy(originals), copy.deepcopy(legislation)
    main = {u["article_no"]: u for u in units if u["legislation"]["maqam_id"] == 3}
    if len(main) != 172 or len(units) != 195:
        raise ValueError("Expected172 main and23 historical baseline records")
    substitutions = []

    def proof(doc, article):
        return {"maqam_id": doc, "article_no": article,
            "source_url": pdf_urls[doc] + f"#page={PAGES[doc][article][0]}",
            "raw_snapshot": snapshot(doc).with_name("source.pdf").relative_to(ROOT).as_posix(),
            "pdf_sha256": HASHES[doc], "pdf_pages": PAGES[doc][article],
            "method": "reviewed_explicit_pdf_operation_v1"}

    for u in units:
        doc, n = u["legislation"]["maqam_id"], u["article_no"]
        if doc != 3:
            u["flags"] = list(dict.fromkeys([*u.get("flags", []), "amendment_act_only", "exclude_from_current_law"]))
            u["needs_review"] = False
            continue
        before, applied = u["text"], []
        u.update(article_suffix="", article_status="effective_source_checked", needs_review=False)
        u["flags"] = [f for f in u.get("flags", []) if f not in {
            "staging_only", "exclude_from_current_law", "amendment_pending", "current_law_review", "repealed"}]
        if n in REPLACE:
            article = REPLACE[n]
            u["text"] = operative(article)
            applied.append(article)
        elif n in REPEAL:
            u["text"] = ""
            u["article_status"] = "repealed"
            u["flags"].append("repealed")
            applied.append(REPEAL[n])
        elif n in APPEND:
            article, number, renumber = APPEND[n]
            u["text"] = append_paragraph(before, operative(article), number, renumber)
            applied.append(article)
        elif n in PARTIAL:
            article = PARTIAL[n]
            if n in {9, 10, 30, 155}:
                for number, replacement in amendment_paragraphs(operative(article)).items():
                    u["text"] = replace_paragraph(u["text"], number, replacement)
            elif n == 34:
                u["text"] = replace_paragraph(before, 1, "").strip()
                u["article_status"] = "partially_repealed"
            elif n == 85:
                additions = amendment_paragraphs(operative(article))
                if set(additions) != {2, 5}:
                    raise ValueError("Unexpected85 amendment boundaries")
                u["text"] = append_paragraph(replace_paragraph(before, 2, additions[2]), additions[5], 5)
            elif n == 156:
                u["text"] = repeal_nested_item(before, 2, "ج")
                u["article_status"] = "partially_repealed"
            applied.append(article)
        u["text"], count = replace_state_terms(u["text"])
        if count:
            applied.append(2)
            substitutions.append({"unit_id": u["unit_id"], "count": count})
        if applied:
            u["historical_text"] = before
            u["amendment_provenance"] = [proof(1813, a) for a in sorted(set(applied))]
            primary = proof(1813, next(a for a in applied if a != 2) if any(a != 2 for a in applied) else 2)
            u["original_source_item_url"] = u.get("source_item_url")
            u.update(text_source="consolidated_from_reviewed_pdf", verification="pdf_transcribed_checked",
                     pdf_compared=True, valid_from=EFFECTIVE, valid_until=None,
                     source_item_url=primary["source_url"], source_url=primary["source_url"],
                     source_item_id=None, raw_snapshot=primary["raw_snapshot"],
                     transcription="data/transcriptions/execution_amendments_reviewed.json")
            u["related_transition_source"] = {"unit_id": "maqam:1813:art:29", **proof(1813, 29)}
        u["sha256"] = digest(u["text"])
        u["verification_evidence"] = {"method": "execution_supplied_consolidation_v1", "review_date": DATE,
            "scope": "Reviewed supplied acts; not exhaustive later-amendment or territorial applicability assurance"}
        u.update(extract(u))
    for n, article in [(164, 26), (165, 28)]:
        u = copy.deepcopy(main[n])
        p = proof(1813, article)
        u.update(unit_id=f"maqam:3:art:{n}:bis", article_no=n, article_suffix="مكرر",
            article_title=f"المادة {n} مكرر", title_inferred=True, text=operative(article),
            historical_text=None, article_status="effective_source_checked", flags=["references_not_extracted"],
            verification="pdf_transcribed_checked", pdf_compared=True, needs_review=False,
            valid_from=EFFECTIVE, valid_until=None, text_source="reviewed_pdf_insertion",
            source_item_url=p["source_url"], source_url=p["source_url"], source_item_id=None,
            raw_snapshot=p["raw_snapshot"], transcription="data/transcriptions/execution_amendments_reviewed.json",
            amendment_provenance=[p], amendment_notes=[], refs_out=[], refs_in=[], delegates_to=[], delegated_from=[], judgment_count=0,
            verification_evidence={"method": "reviewed_pdf_insertion", "review_date": DATE})
        u["sha256"] = digest(u["text"])
        units.append(extract(u))
    template = originals[0]
    for doc, articles in TEXTS.items():
        for n, text in articles.items():
            u = copy.deepcopy(template)
            p = proof(doc, n)
            active = doc == 1813 and n in OPERATIVE_ACT
            u.update(unit_id=f"maqam:{doc}:art:{n}", legislation={"maqam_id": doc}, article_no=n,
                article_suffix="", article_title=None, title_inferred=False, order=n, part=None, chapter=None,
                text=text, historical_text=None, lead_in=None, paragraphs=[], paragraph_kind=None,
                article_status=OPERATIVE_ACT[n] if active else "archival_source_record",
                verification="pdf_transcribed_checked", pdf_compared=True, needs_review=False,
                flags=["references_not_extracted"] if active else ["amendment_act_only"],
                valid_from=EFFECTIVE if doc == 1813 else None, valid_until=None,
                source_item_url=p["source_url"], source_page_url=p["source_url"], source_url=p["source_url"],
                source_item_id=None, raw_snapshot=p["raw_snapshot"], text_source="reviewed_pdf_transcription",
                transcription="data/transcriptions/execution_amendments_reviewed.json", amendment_provenance=[p],
                amendment_notes=[], refs_out=[], refs_in=[], delegates_to=[], delegated_from=[], judgment_count=0,
                sha256=digest(text), verification_evidence={"method": "reviewed_pdf_transcription", "review_date": DATE})
            if doc == 352:
                u["temporal_scope"] = {"condition": "Emergency and return-to-work conditions in act article2",
                    "current_applicability": "not established; archival retrieval exclusion retained"}
            elif doc == 1345:
                u["temporal_scope"] = {"suspension_until_as_written": "2022-07-01",
                    "current_applicability": "Historical dated suspension; not a current general suspension"}
            units.append(extract(u) if active else u)
    legmap = {l["maqam_id"]: l for l in legs}
    legmap[3]["article_count"] = 174
    for doc, articles in TEXTS.items():
        legmap[doc].update(article_count=len(articles), pdf_href=pdf_urls[doc], text_source="reviewed_pdf_transcription")
    for leg in legs:
        leg["content_issue"] = "Reviewed supplied2024 consolidation; temporary/historical sources excluded; reference graph and exhaustive later changes not reviewed."
    for u in units:
        u["legislation"] = copy.deepcopy(legmap[u["legislation"]["maqam_id"]])
    check_article_counts(legs, units)
    if len(units) != len({u["unit_id"] for u in units}):
        raise ValueError("Duplicate IDs after consolidation")
    return units, legs, substitutions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    baseline, legbase = folder / "units.before-reconciliation.jsonl", folder / "legislation.before-reconciliation.jsonl"
    original = read_jsonl(baseline if baseline.exists() else folder / "units.jsonl")
    legs = read_jsonl(legbase if legbase.exists() else folder / "legislation.jsonl")
    pages = {n: source_articles(snapshot(n).read_bytes(), n) for n in [3, 1247]}
    if any(u["verification"] != "verified_html" or compare(u, pages[u["legislation"]["maqam_id"]].get(u.get("source_item_id"))) for u in original):
        raise ValueError("Verified original baseline no longer matches saved source")
    urls = {}
    for doc, expected in HASHES.items():
        if hashlib.sha256(snapshot(doc).with_name("source.pdf").read_bytes()).hexdigest() != expected:
            raise ValueError(f"PDF{doc} differs from reviewed snapshot")
        soup = BeautifulSoup(snapshot(doc).read_bytes(), "html.parser")
        urls[doc] = next(urljoin("https://maqam.najah.edu", a["href"]) for a in soup.select("a[href]") if ".pdf" in a["href"].lower())
    units, legs, substitutions = build(original, legs, urls)
    lm = {l["maqam_id"]: l for l in legs}
    summary = {"review_date": DATE, "applied": args.write, "units": len(units), "main_provisions": 174,
        "eligible": sum(is_searchable(u, lm[u["legislation"]["maqam_id"]]) for u in units),
        "eligible_main": sum(is_searchable(u, lm[3]) for u in units if u["legislation"]["maqam_id"] == 3),
        "operative_act_sources": [f"maqam:1813:art:{n}" for n in OPERATIVE_ACT],
        "repealed_main": [u["unit_id"] for u in units if u["legislation"]["maqam_id"] == 3 and u["article_status"] == "repealed"],
        "partially_repealed": [u["unit_id"] for u in units if u["article_status"] == "partially_repealed"],
        "held_ids": [u["unit_id"] for u in units if u["needs_review"]],
        "inserted": ["maqam:3:art:164:bis", "maqam:3:art:165:bis"],
        "global_substitutions": substitutions, "effective_boundary": EFFECTIVE,
        "scope": "Reviewed supplied acts only; shared1373 not duplicated; historical/conditional records excluded",
        "database_changed": False}
    if args.write:
        if not baseline.exists():
            baseline.write_bytes((folder / "units.jsonl").read_bytes())
            legbase.write_bytes((folder / "legislation.jsonl").read_bytes())
        for name, records in [("units", units), ("legislation", legs)]:
            (folder / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        for path, value in [(ROOT / "data/verification/execution_law/reconciliation.json", summary),
            (ROOT / "data/transcriptions/execution_amendments_reviewed.json", {"pdf_hashes": HASHES, "pdf_pages": PAGES, "texts": TEXTS})]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        readme = folder / "README_FIRST.txt"
        backup = folder / "README_FIRST.before-reconciliation.txt"
        if readme.exists() and not backup.exists():
            backup.write_bytes(readme.read_bytes())
        readme.write_text("PREPARED:235 records,174 searchable (171 main plus3 current amendment clauses). Historical2022 and temporary sources archived. Shared1373 not duplicated. Supplied2024 reconciliation only, not exhaustive later-law assurance. Chunks/token validation/embeddings pending. Keep all baselines. See docs/EXECUTION_VERIFICATION.md.\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
