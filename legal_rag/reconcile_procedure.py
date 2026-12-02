"""Reconcile the reviewed 2024 amendment into a versioned procedural corpus."""

import argparse
import copy
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import (
    check_article_counts,
    check_refs_in,
    is_searchable,
    legislation_row,
    link_rows,
    read_jsonl,
    unit_row,
)
from legal_rag.paragraphs import extract
from legal_rag.procedure_2024_text import (
    BODIES,
    INSERTIONS,
    PAGES,
    PARTIAL,
    REPEALS,
    REPLACEMENTS,
    act_text,
)

DOMAIN = "civil_and_commercial_procedure"
PDF = "data/raw/maqam/legislation/1812/2026-12-02/amendment.pdf"
PDF_URL = "https://maqam.najah.edu/media/uploads/2025/01/legislations/تعديل_قانون_الاصول.pdf"
VERSION = "procedure-consolidation-2024-v1"


def html_records(root, number):
    path = root / f"data/raw/maqam/legislation/{number}/2026-12-02/verification-page.html"
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    records = {}
    for dt in soup.select("dt"):
        a = dt.find("a", href=re.compile(rf"^/legislation/{number}/item/\d+/?$"))
        if not a:
            continue
        nums = re.findall(r"\d+", a.get_text())
        if len(nums) != 1:
            continue
        dd = dt.find_next_sibling("dd")
        text = "\n".join(p.get_text("\n", strip=True) for p in dd.find_all("p", recursive=False))
        records[int(nums[0])] = {"text": text, "url": "https://maqam.najah.edu" + a["href"],
                                "notes": [d.get_text(" ", strip=True) for d in dd.select(".alert")]}
    return records


def replace_from(text, paragraph, replacement):
    match = re.search(rf"(?m)^{paragraph}\s*[.\-]\s*", text)
    if not match:
        raise ValueError(f"Cannot locate retained paragraph boundary {paragraph}")
    return text[:match.start()] + replacement


def provenance(number, digest):
    return {"maqam_id": 1812, "article_no": number, "source_url": PDF_URL,
            "raw_snapshot": PDF, "pdf_pages": PAGES[number], "pdf_sha256": digest,
            "method": "visual_pdf_transcription_and_explicit_operation", "version": VERSION}


def reconcile(root, originals, legislation):
    units, legislation = copy.deepcopy(originals), copy.deepcopy(legislation)
    by_leg = {l["maqam_id"]: l for l in legislation}
    sources = {n: html_records(root, n) for n in [4, 5, 6, 117]}
    digest = hashlib.sha256((root / PDF).read_bytes()).hexdigest()
    amendments = {n: a for a, n in REPLACEMENTS.items()}
    base = {u["article_no"]: u for u in units if u["legislation"]["maqam_id"] == 4 and not u.get("article_suffix")}
    # Always rebuild from the initial source state, not a previously consolidated run.
    for u in units:
        number = u["legislation"]["maqam_id"]
        u["article_suffix"] = ""
        source = sources.get(number, {}).get(u["article_no"])
        if source:
            first, separator, body = source["text"].partition("\n")
            if separator and (first == u.get("article_title") or number != 4):
                # For amendment acts restore their wrappers instead of extracting only replacement wording.
                u["article_title"], u["text"] = first, body
        if number != 4:
            u["flags"] = ["amendment_act_only", "references_not_extracted"]
            u["article_status"] = "amendment_record"
            u["verification"] = "verified_html" if source else "unverified"
            u["needs_review"] = not bool(source)
            continue
        before = u["text"]
        applied = []
        n = u["article_no"]
        earlier_provenance = None
        if n in {38, 84, 88, 220}:
            old_a = {38: 2, 84: 3, 88: 4, 220: 5}[n]
            old_source = sources[6][old_a]
            operative = old_source["text"].split("\n", 2)[2]
            u["text"] = before + "\n" + operative if n == 84 else operative
            earlier_provenance = {"maqam_id": 6, "article_no": old_a,
                "source_url": old_source["url"], "method": "explicit_2014_operation_from_html"}
            if n == 84 and re.search(r"(?m)^3[.\-]", before):
                raise ValueError("Unexpected pre-existing paragraph 3 in baseline article 84")
        if n in amendments:
            a = amendments[n]
            u["text"] = BODIES[a]
            applied.append(a)
        for a, (target, paragraph) in PARTIAL.items():
            if target == n:
                u["text"] = ("1. " + before + "\n" + BODIES[a] if paragraph is None
                             else replace_from(before, paragraph, BODIES[a]))
                applied.append(a)
        if n in REPEALS.values():
            a = next(a for a, target in REPEALS.items() if target == n)
            u["historical_text"] = u.get("historical_text") or before
            u["text"] = ""
            applied.append(a)
            status = "repealed"
        elif u.get("part", "") and "الرابع عشر" in u["part"]:
            # Administrative Courts Act 41/2020 art.60 repeals the whole Part XIV.
            u["historical_text"] = u.get("historical_text") or before
            u["text"] = ""
            status = "repealed"
            u["amendment_provenance"] = [{"maqam_id": 692, "article_no": 60,
                "source_url": "https://maqam.najah.edu/legislation/692/", "operation": "repeal_part_XIV"}]
        else:
            status = "effective"
        # Article 2 is a global substitution, with negative lookbehind for idempotence.
        changed, count = re.subn(r"(?<!المحكمة العليا/ )محكمة النقض", "المحكمة العليا/ محكمة النقض", u["text"])
        if count:
            u["text"] = changed
            applied.append(2)
        if applied:
            u["text_source"] = "consolidated_from_pdf"
            u["amendment_provenance"] = [provenance(a, digest) for a in sorted(set(applied))]
        if before != u["text"]:
            u["historical_text"] = u.get("historical_text") or before
        # Non-2024 amendments already supplied must match their actual amendment source.
        approved = bool(source)
        if earlier_provenance:
            u["amendment_provenance"] = [earlier_provenance]
            u["text_source"] = "consolidated_from_html"
            u["source_item_url"] = earlier_provenance["source_url"]
            u["source_item_id"] = int(earlier_provenance["source_url"].rstrip("/").split("/")[-1])
        if n == 125:
            # 125 bis was inserted; 125 itself was not replaced.
            status = "effective"
        if n == 293:
            # 2024 arts.38/40 are separate enabling/commencement provisions, not replacement art.293.
            status = "effective"
        u["article_status"] = status
        u["flags"] = ["references_not_extracted"] + (["repealed"] if status == "repealed" else [])
        u["verification"] = ("pdf_transcribed_checked" if applied else "verified_html") if approved else "unverified"
        u["pdf_compared"] = bool(applied)
        u["needs_review"] = not approved
        if not approved:
            u["flags"].append("current_law_review")
        u["transcription"] = "data/transcriptions/procedure_1812_reviewed.json" if applied else None
        if applied:
            u["original_source_item_url"] = u.get("source_item_url")
            u["source_item_url"] = PDF_URL + f"#page={PAGES[applied[0]][0]}"
            u["source_item_id"] = None
        u["verification_evidence"] = {"method": VERSION, "scope": "supplied corpus reconciled through reviewed 2024 act; not a complete search for later amendments"}
    template = copy.deepcopy(base[16])
    for a, n in INSERTIONS.items():
        u = copy.deepcopy(template)
        u.update(unit_id=f"maqam:4:art:{n}:bis", article_no=n, article_suffix="مكرر",
                 article_title=f"المادة {n} مكرر", title_inferred=True, text=BODIES[a],
                 historical_text=None, article_status="effective", verification="pdf_transcribed_checked",
                 needs_review=False, pdf_compared=True, flags=["references_not_extracted"],
                 source_item_url=None, source_item_id=None, source_url=PDF_URL, source_page_url=PDF_URL,
                 raw_snapshot=PDF, transcription="data/transcriptions/procedure_1812_reviewed.json",
                 amendment_notes=[], amended_by=[{"maqam_id": 1812, "article_no": a}],
                 amendment_provenance=[provenance(a, digest)], order=n,
                 part=base[n]["part"], chapter=base[n].get("chapter"))
        units.append(u)
    by_leg[4]["article_count"] = 295
    by_leg[1812]["article_count"] = 40
    template = copy.deepcopy(template)
    for a in range(1, 41):
        u = copy.deepcopy(template)
        u.update(unit_id=f"maqam:1812:art:{a}", legislation=copy.deepcopy(by_leg[1812]),
                 article_no=a, article_suffix="", article_title=None, title_inferred=False,
                 text=act_text(a), historical_text=None, part=None, chapter=None, order=a,
                 article_status="amendment_record", verification="pdf_transcribed_checked",
                 pdf_compared=True, needs_review=False, flags=["amendment_act_only", "references_not_extracted"],
                 source_item_url=None, source_item_id=None, source_url=PDF_URL, source_page_url=PDF_URL,
                 raw_snapshot=PDF, transcription="data/transcriptions/procedure_1812_reviewed.json",
                 amendment_notes=[], amended_by=[], amendment_provenance=[provenance(a, digest)])
        units.append(u)
    for leg in legislation:
        leg["requires_review"] = any(u["needs_review"] for u in units if u["legislation"]["maqam_id"] == leg["maqam_id"])
        leg["content_issue"] = "Reconciled through 2024 act; later amendment completeness not established; references not extracted"
        if leg["maqam_id"] == 1812:
            leg["sha256"] = digest
            leg["text_source"] = "pdf_transcription"
    for u in units:
        u["legislation"] = copy.deepcopy(by_leg[u["legislation"]["maqam_id"]])
        u["sha256"] = hashlib.sha256(u["text"].encode("utf-8")).hexdigest()
        if u.get("amendment_provenance"):
            u["amended_by"] = [{"maqam_id": p["maqam_id"], "article_no": p["article_no"]}
                               for p in u["amendment_provenance"]]
        u["refs_out"], u["refs_in"], u["delegates_to"], u["delegated_from"] = [], [], [], []
        if u["text"]:
            structure = extract(u)
            for key in ["paragraphs", "paragraph_kind", "lead_in"]:
                u[key] = structure[key]
            if structure["paragraph_extraction"]["review_reason"]:
                u["flags"].append("paragraph_structure_review")
        else:
            u.update(paragraphs=[], paragraph_kind=None, lead_in=None)
    return legislation, units


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    corpus = root / "data/corpus" / DOMAIN
    # Immutable input ensures repeatable consolidation and preserved history.
    baseline = corpus / "units.before-source-audit.jsonl"
    legs = read_jsonl(corpus / "legislation.jsonl")
    legislation, units = reconcile(root, read_jsonl(baseline), legs)
    lookup = {l["maqam_id"]: l for l in legislation}
    for leg in legislation:
        legislation_row(leg, DOMAIN)
    for u in units:
        unit_row(u, is_searchable(u, lookup[u["legislation"]["maqam_id"]]))
    check_article_counts(legislation, units)
    ids = {u["unit_id"] for u in units}
    assert len(ids) == len(units)
    check_refs_in(units, [r for u in units for r in link_rows(u, ids)])
    report = {"version": VERSION, "total": len(units),
              "searchable": sum(is_searchable(u, lookup[u["legislation"]["maqam_id"]]) for u in units),
              "statuses": dict(Counter(u["article_status"] for u in units)),
              "held": [u["unit_id"] for u in units if u["needs_review"]],
              "note": "Amendment acts retained for provenance but not general current-law retrieval."}
    if args.write:
        for name, records in [("units.jsonl", units), ("legislation.jsonl", legislation)]:
            path = corpus / name
            backup = path.with_suffix(".before-consolidation.jsonl")
            if not backup.exists():
                backup.write_bytes(path.read_bytes())
            staging = path.with_suffix(".consolidation-tmp")
            staging.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
            staging.replace(path)
        output = root / "data/verification" / DOMAIN
        (output / "consolidation-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        transcript = root / "data/transcriptions/procedure_1812_reviewed.json"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.write_text(json.dumps({"version": VERSION, "source_pdf": PDF,
            "review": "all 14 pages visually reviewed; line wrapping and list markers regularized",
            "articles": [{"article_no": a, "pdf_pages": PAGES[a], "text": act_text(a)} for a in range(1, 41)]},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
