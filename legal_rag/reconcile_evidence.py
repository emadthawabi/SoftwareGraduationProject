"""Reconcile supplied evidence-law amendments from reviewed PDF transcriptions.

Preview by default. --write updates corpus/evidence files with immutable backups;
it does not load PostgreSQL or call a model API.
"""

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from legal_rag.evidence_amendment_text import EFFECTIVE, HASHES, PAGES, TEXTS, operative
from legal_rag.load import check_article_counts, is_searchable, read_jsonl
from legal_rag.paragraphs import extract
from legal_rag.verify_evidence import DATE, compare, snapshot, source_articles

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "evidence_law"
REPLACE = {4: (1244, 3), 87: (1244, 8), 88: (1244, 9),
           140: (1244, 15), 130: (1551, 2)}
APPEND = {19: (4, 3, False), 73: (6, 2, True), 83: (7, 3, False),
          95: (10, 4, False), 131: (11, 2, True),
          132: (13, 4, False), 133: (14, 2, True)}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def replace_state_terms(text):
    result, president = re.subn("رئيس السلطة الوطنية الفلسطينية", "رئيس دولة فلسطين", text)
    result, state = re.subn("السلطة الوطنية الفلسطينية", "دولة فلسطين", result)
    return result, president + state


def append_paragraph(text, addition, number, renumber=False):
    if re.search(rf"(?m)^\s*{number}\s*[.-]", text):
        raise ValueError(f"Paragraph{number} already present in baseline")
    if not re.match(rf"\s*{number}\s*[.-]", addition):
        raise ValueError("Unexpected addition paragraph number")
    if renumber:
        if re.match(r"\s*1\s*[.-]", text):
            raise ValueError("Expected an unnumbered baseline provision")
        text = "1. " + text
    return text.rstrip() + "\n" + addition


def build(originals, legislation, pdf_urls):
    units, legs = copy.deepcopy(originals), copy.deepcopy(legislation)
    if len(units) != 194 or {u["article_no"] for u in units} != set(range(1, 195)):
        raise ValueError("Expected original articles1-194")
    legmap = {leg["maqam_id"]: leg for leg in legs}
    main = {u["article_no"]: u for u in units}
    substitutions = []

    def proof(doc, article):
        return {"maqam_id": doc, "article_no": article,
            "effective_from": EFFECTIVE[doc], "pdf_pages": PAGES[doc][article],
            "source_url": pdf_urls[doc] + f"#page={PAGES[doc][article][0]}",
            "raw_snapshot": f"data/raw/maqam/legislation/{doc}/{DATE}/amendment.pdf",
            "pdf_sha256": HASHES[doc], "method": "reviewed_pdf_explicit_operation_v1"}

    for u in units:
        n, before = u["article_no"], u["text"]
        applied = []
        if n in REPLACE:
            doc, article = REPLACE[n]
            u["text"] = operative(doc, article)
            applied.append((doc, article))
        elif n in APPEND:
            article, number, renumber = APPEND[n]
            u["text"] = append_paragraph(before, operative(1244, article), number, renumber)
            applied.append((1244, article))
        u["text"], count = replace_state_terms(u["text"])
        if count:
            substitutions.append({"unit_id": u["unit_id"], "count": count})
            applied.append((1244, 2))
        u.update(article_status="effective_source_checked", article_suffix="", needs_review=False)
        u["flags"] = [f for f in u.get("flags", []) if f not in {"amendment_pending", "current_law_review"}]
        u["verification_evidence"] = {
            "original_source_evidence": u.get("verification_evidence"),
            "method": "evidence_supplied_amendments_v1", "review_date": DATE,
            "scope": "Reviewed2022/2023 supplied acts; not an exhaustive later-amendment or territorial-applicability audit"}
        if applied:
            u["historical_text"] = before
            u["amendment_provenance"] = [proof(doc, article) for doc, article in applied]
            last = u["amendment_provenance"][-1]
            u["valid_from"] = max(EFFECTIVE[doc] for doc, _ in applied)
            u["valid_until"] = None
            u["original_source_item_url"] = u.get("source_item_url")
            u["source_item_url"] = last["source_url"]
            u["source_item_id"] = None
            u["source_url"] = last["source_url"]
            u["raw_snapshot"] = last["raw_snapshot"]
            u["transcription"] = "data/transcriptions/evidence_amendments_reviewed.json"
            u["text_source"] = "consolidated_from_reviewed_pdf"
            u["verification"] = "pdf_transcribed_checked"
            u["pdf_compared"] = True
        u["sha256"] = digest(u["text"])
        u.update(extract(u))
    # Ordinary24/131 are kept; inserted provisions have distinct suffix identities.
    for number, article in [(24, 5), (131, 12)]:
        u = copy.deepcopy(main[number])
        evidence = proof(1244, article)
        u.update(unit_id=f"maqam:8:art:{number}:bis", article_suffix="مكرر",
            article_title=f"المادة {number} مكرر", title_inferred=True,
            text=operative(1244, article), historical_text=None,
            verification="pdf_transcribed_checked", pdf_compared=True,
            text_source="reviewed_pdf_insertion", amendment_notes=[],
            flags=["references_not_extracted"], needs_review=False,
            valid_from=EFFECTIVE[1244], valid_until=None,
            source_item_url=evidence["source_url"], source_url=evidence["source_url"],
            source_item_id=None, raw_snapshot=evidence["raw_snapshot"],
            transcription="data/transcriptions/evidence_amendments_reviewed.json",
            amendment_provenance=[evidence], refs_in=[], refs_out=[],
            delegates_to=[], delegated_from=[], judgment_count=0,
            verification_evidence={"method": "reviewed_pdf_insertion", "review_date": DATE})
        u["sha256"] = digest(u["text"])
        units.append(extract(u))
    template = originals[0]
    for doc, articles in TEXTS.items():
        for n, text in articles.items():
            u = copy.deepcopy(template)
            evidence = proof(doc, n)
            u.update(unit_id=f"maqam:{doc}:art:{n}", legislation={"maqam_id": doc},
                article_no=n, article_suffix="", article_title=None, title_inferred=False,
                part=None, chapter=None, order=n, text=text, historical_text=None,
                lead_in=None, paragraphs=[], paragraph_kind=None,
                article_status="amendment_record", verification="pdf_transcribed_checked",
                pdf_compared=True, flags=["amendment_act_only"], needs_review=False,
                valid_from=EFFECTIVE[doc], valid_until=None,
                source_page_url=evidence["source_url"], source_item_url=evidence["source_url"],
                source_url=evidence["source_url"], source_item_id=None,
                raw_snapshot=evidence["raw_snapshot"], amendment_notes=[],
                transcription="data/transcriptions/evidence_amendments_reviewed.json",
                amendment_provenance=[evidence], text_source="reviewed_pdf_transcription",
                refs_out=[], refs_in=[], delegates_to=[], delegated_from=[], judgment_count=0,
                sha256=digest(text), verification_evidence={"method": "reviewed_pdf_transcription", "review_date": DATE})
            units.append(u)
    legmap[8]["article_count"] = 196
    for doc, text in TEXTS.items():
        legmap[doc].update(article_count=len(text), text_source="reviewed_pdf_transcription", pdf_href=pdf_urls[doc])
    for leg in legs:
        leg["content_issue"] = "Reviewed supplied2022/2023 amendments; references and exhaustive later-amendment coverage not reviewed."
        for relation in leg.get("relations", []):
            if {leg["maqam_id"], relation["to"]} in [{8, 1244}, {8, 1551}]:
                relation["verified"] = True
                relation["derived_from"] = "reviewed_pdf_amendment"
    for u in units:
        u["legislation"] = copy.deepcopy(legmap[u["legislation"]["maqam_id"]])
    check_article_counts(legs, units)
    if len(units) != len({u["unit_id"] for u in units}):
        raise ValueError("Duplicate provision identities")
    return units, legs, substitutions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    baseline = folder / "units.before-reconciliation.jsonl"
    legbase = folder / "legislation.before-reconciliation.jsonl"
    original = read_jsonl(baseline if baseline.exists() else folder / "units.jsonl")
    legs = read_jsonl(legbase if legbase.exists() else folder / "legislation.jsonl")
    source = source_articles(snapshot(8).read_bytes(), 8)
    if any(compare(u, source.get(u.get("source_item_id"))) or u["verification"] != "verified_html" for u in original):
        raise ValueError("Original source verification no longer matches baseline")
    urls = {}
    for doc, expected in HASHES.items():
        pdf = snapshot(doc).with_name("amendment.pdf")
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != expected:
            raise ValueError(f"PDF{doc} differs from reviewed snapshot")
        soup = BeautifulSoup(snapshot(doc).read_bytes(), "html.parser")
        urls[doc] = next(urljoin("https://maqam.najah.edu", a["href"])
                         for a in soup.select("a[href]") if ".pdf" in a["href"].lower())
    units, legs, substitutions = build(original, legs, urls)
    legmap = {l["maqam_id"]: l for l in legs}
    summary = {"review_date": DATE, "applied": args.write, "units": len(units),
        "main_articles": 196, "archival_amendment_articles": 21,
        "eligible": sum(is_searchable(u, legmap[u["legislation"]["maqam_id"]]) for u in units),
        "held_ids": [u["unit_id"] for u in units if u["needs_review"]],
        "inserted": ["maqam:8:art:24:bis", "maqam:8:art:131:bis"],
        "global_terminology_substitutions": substitutions,
        "global_scope": "Main article texts only; original source preamble/signature outside unit collection are not ingested",
        "changes": [{"unit_id": u["unit_id"], "old_sha256": digest(u["historical_text"]),
                     "new_sha256": u["sha256"], "provenance": u["amendment_provenance"]}
                    for u in units if u.get("historical_text")],
        "source_scope": "Supplied2022/2023 amendments, not exhaustive later-amendment assurance",
        "database_changed": False}
    if args.write:
        if not baseline.exists():
            baseline.write_bytes((folder / "units.jsonl").read_bytes())
            legbase.write_bytes((folder / "legislation.jsonl").read_bytes())
        for name, records in [("units", units), ("legislation", legs)]:
            (folder / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        for path, content in [
            (ROOT / "data/verification/evidence_law/reconciliation.json", summary),
            (ROOT / "data/transcriptions/evidence_amendments_reviewed.json",
             {"pdf_hashes": HASHES, "pdf_pages": PAGES, "texts": TEXTS})]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        readme = folder / "README_FIRST.txt"
        backup = folder / "README_FIRST.before-reconciliation.txt"
        if readme.exists() and not backup.exists():
            backup.write_bytes(readme.read_bytes())
        readme.write_text("PREPARED:217 records;196 main provisions,21 archival amendment articles. Reviewed supplied2022/2023 PDFs; later-amendment completeness not guaranteed. Load expected searchable196. Chunks/token validation/embeddings still required. Preserve all original baselines. See docs/EVIDENCE_VERIFICATION.md.\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "changes"}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
