"""Reconcile reviewed supplied penal amendments; preview before --write.

Current-law scope is West Bank. No database or embedding writes. Article94 stays
held pending integration of the later juvenile legislation; old wording is not
presented as the current criminal-responsibility age.
"""

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from legal_rag.load import check_article_counts, is_searchable, read_jsonl
from legal_rag.paragraphs import extract
from legal_rag.penal_amendment_text import HASHES, PAGES, TEXTS, operative
from legal_rag.verify_penal import DATE, audit, snapshot, sources

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "penal_code"
APPLIED = {14: [(546, 2)], 15: [(546, 3)], 24: [(219, 2)],
           26: [(220, 2)], 27: [(214, 2), (215, 2), (221, 1)],
           98: [(37, 1)], 99: [(214, 3), (215, 3), (38, 2)],
           114: [(36, 1)], 120: [(217, 2)], 124: [(217, 2)],
           125: [(217, 2)], 126: [(217, 2)], 185: [(546, 5)],
           187: [(546, 6)], 208: [(1570, 1)],
           308: [(38, 3)], 340: [(35, 1)], 421: [(218, 2), (34, 1)]}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pdf_path(doc):
    return snapshot(doc).with_name("amendment.pdf")


def pdf_url(doc):
    soup = BeautifulSoup(snapshot(doc).read_bytes(), "html.parser")
    return next(urljoin("https://maqam.najah.edu", a["href"])
                for a in soup.select("a[href]") if ".pdf" in a["href"].lower())


def replace_paragraph(text, number, replacement):
    pattern = rf"(?ms)^\s*{number}\s*[.-]\s*.*?(?=^\s*\d+\s*[.-]\s*|\Z)"
    changed, count = re.subn(pattern, lambda _: replacement.rstrip() + "\n", text)
    if count != 1:
        raise ValueError(f"Ambiguous paragraph{number}")
    return changed.rstrip()


def split_insertions(text, number, labels):
    pattern = rf"(?m)^{number}\s*(ي\s*[أبج]|هـ?|[أبجدوزحطي])\s*\.?\s*"
    matches = list(re.finditer(pattern, text))
    actual = [re.sub(r"[\sـ]", "", m[1]) for m in matches]
    if actual != labels:
        raise ValueError(f"Unexpected inserted provision boundaries for{number}: {actual}")
    return [(label, text[m.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip())
            for i, (label, m) in enumerate(zip(actual, matches, strict=True))]


def reconcile(originals, legislation):
    units, legs = copy.deepcopy(originals), copy.deepcopy(legislation)
    # Recheck source content before using a trusted label from disk.
    _, checks, _ = audit(originals, legislation)
    if len(originals) != 476 or not all(r["matched"] for r in checks):
        raise ValueError("Expected476 source-verified main records")
    pages = {leg["maqam_id"]: sources(leg["maqam_id"]) for leg in legs}
    acts = {n: {r["number"]: r for r in page.values()} for n, page in pages.items()}
    for doc, expected in HASHES.items():
        if hashlib.sha256(pdf_path(doc).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Reviewed PDF{doc} changed")
        acts[doc] = {n: {"text": text, "number": n,
            "url": pdf_url(doc) + f"#page={PAGES[doc][n][0]}"} for n, text in TEXTS[doc].items()}

    def evidence(doc, article):
        path = pdf_path(doc) if doc in TEXTS else snapshot(doc)
        result = {"maqam_id": doc, "article_no": article,
            "source_url": acts[doc][article]["url"],
            "raw_snapshot": path.relative_to(ROOT).as_posix(),
            "snapshot_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "method": "reviewed_explicit_operation_v1"}
        if doc in TEXTS:
            result["pdf_pages"] = PAGES[doc][article]
        return result

    main = {u["article_no"]: u for u in units}
    for u in units:
        n = u["article_no"]
        before = u["text"]
        source = pages[33][u["source_item_id"]]
        u["flags"] = ["references_not_extracted"]
        u.update(article_status="effective_source_checked", article_suffix="",
                 needs_review=False, valid_from=None, valid_until=None)
        if n in {14, 15}:
            u["text"] = before.rstrip() + "\n" + operative(546, 2 if n == 14 else 3)
        elif n == 26:
            quoted = re.search(r'"(\(ب\).*?)"', acts[220][2]["text"], re.S)
            if not quoted:
                raise ValueError("Missing26 addition")
            u["text"] = "(أ) " + before + "\n" + quoted[1]
        elif n == 27:
            paragraph = re.search(r"(?m)^2-.*$", acts[215][2]["text"])
            currency = re.findall(r'"([^\"]+)"', acts[221][1]["text"])
            if not paragraph or len(currency) != 2 or currency[0] != "500 فلس":
                raise ValueError("Unexpected27 currency replacement")
            if paragraph[0].count("نصف دينار") != 1:
                raise ValueError("Missing reviewed half-dinar equivalence")
            # Explicit reviewed equivalence:500 fils = half a dinar. Keep the
            # latest1963 paragraph and apply1985's quoted replacement amount.
            u["text"] = "1- " + before + "\n" + paragraph[0].replace("نصف دينار", currency[1].strip())
        elif n == 185:
            u["text"] = replace_paragraph(before, 1, operative(546, 5))
        elif n == 187:
            replacement = operative(546, 6)
            parts = re.split(r"(?m)^2\.\s*", replacement)
            if len(parts) != 2:
                raise ValueError("Missing187 replacement2 boundary")
            u["text"] = replace_paragraph(replace_paragraph(before, 1, parts[0]), 2, "2. " + parts[1])
        elif n == 208:
            u["text"] = operative(1570, 1)
            u["valid_from"] = "2023-10-25"
        elif n in {308, 340}:
            u["historical_text"] = before
            u["text"] = ""
            u["article_status"] = "repealed"
            u["flags"].append("repealed")
        elif n == 421:
            quoted = acts[34][1]["text"].partition(":")[2].strip()
            if not quoted.startswith('"421 (أ)') or not quoted.endswith('".'):
                raise ValueError("Unexpected421 replacement boundary")
            u["text"] = quoted[len('"421 '):-2] + "."
        elif n == 94:
            u["flags"].append("current_law_review")
            u["article_status"] = "amendment_pending"
            u["needs_review"] = True
            juvenile = next(r for r in sources(63).values() if r["number"] == 5)
            u["external_law_review"] = {"maqam_id": 63, "article_no": 5,
                "source_url": juvenile["url"],
                "reason": "Later juvenile law has a different criminal-responsibility age; do not retrieve old9-year wording as current",
                "raw_snapshot": snapshot(63).relative_to(ROOT).as_posix()}
        if n in APPLIED:
            u["amendment_provenance"] = [evidence(doc, article) for doc, article in APPLIED[n]]
            last = u["amendment_provenance"][-1]
            u["original_source_item_url"] = u.get("source_item_url")
            u["source_item_url"], u["source_item_id"] = last["source_url"], None
            u["raw_snapshot"] = last["raw_snapshot"]
            u["text_source"] = "consolidated_from_reviewed_amendments"
            u["pdf_compared"] = any(doc in TEXTS for doc, _ in APPLIED[n])
            u["verification"] = "pdf_transcribed_checked" if u["pdf_compared"] else "verified_html"
            if n not in {308, 340}:
                # Keep the historical source version as evidence, including any
                # source heading; do not mislabel provisional edits as originals.
                u["historical_text"] = source["text"]
            if n == 27:
                u["amendment_provenance"][-1]["currency_equivalence_review"] = "500 fils = half a dinar"
        u["sha256"] = digest(u["text"])
        u.update(extract(u))
        u["verification_evidence"] = {"method": "penal_supplied_consolidation_v1",
            "source_scope": "Reviewed supplied amendments; not assurance of exhaustive later amendments",
            "review_date": DATE, "jurisdiction": "west_bank"}

    def inserted(number, key, suffix, text, doc, article):
        u = copy.deepcopy(main[number])
        proof = evidence(doc, article)
        u.update(unit_id=f"maqam:33:art:{number}:{key}", article_no=number,
            article_suffix=suffix, article_title=f"المادة {number} {suffix}", title_inferred=True,
            text=text, historical_text=None, verification="pdf_transcribed_checked" if doc in TEXTS else "verified_html",
            pdf_compared=doc in TEXTS, article_status="effective_source_checked", flags=["references_not_extracted"],
            needs_review=False, source_page_url=proof["source_url"], source_item_url=proof["source_url"],
            source_url=proof["source_url"], source_item_id=None, raw_snapshot=proof["raw_snapshot"],
            amendment_notes=[], amendment_provenance=[proof], text_source="reviewed_inserted_provision",
            sha256=digest(text), refs_out=[], refs_in=[], delegates_to=[], delegated_from=[], judgment_count=0)
        units.append(extract(u))

    inserted(20, "bis", "مكرر", operative(546, 4), 546, 4)
    for number, doc, labels in [(27, 222, ["أ", "ب", "ج", "د", "ه"]),
                                (407, 223, ["أ", "ب", "ج", "د", "ه", "و", "ز", "ح", "ط", "ي", "يأ", "يب", "يج"])]:
        for i, (label, text) in enumerate(split_insertions(acts[doc][1]["text"], number, labels)):
            inserted(number, f"letter-{i + 1}", "هـ" if label == "ه" else label, text, doc, 1)

    template = copy.deepcopy(originals[0])
    for doc, articles in acts.items():
        if doc == 33:
            continue
        for n, source in articles.items():
            proof = evidence(doc, n)
            u = copy.deepcopy(template)
            u.update(unit_id=f"maqam:{doc}:art:{n}", legislation={"maqam_id": doc}, article_no=n,
                article_suffix="", article_title=None, title_inferred=False, part=None, chapter=None, order=n,
                text=source["text"], lead_in=None, paragraphs=[], paragraph_kind=None, historical_text=None,
                flags=["amendment_act_only"], needs_review=False, verification="pdf_transcribed_checked" if doc in TEXTS else "verified_html",
                pdf_compared=doc in TEXTS, article_status="amendment_record", valid_from=None, valid_until=None,
                source_page_url=proof["source_url"], source_item_url=proof["source_url"], source_url=proof["source_url"],
                source_item_id=None, raw_snapshot=proof["raw_snapshot"], sha256=digest(source["text"]),
                refs_out=[], refs_in=[], delegates_to=[], delegated_from=[], judgment_count=0, amendment_notes=[],
                amendment_provenance=[proof], text_source="reviewed_amendment_source",
                verification_evidence={"method": "saved_structural_html" if doc not in TEXTS else "reviewed_pdf_transcription"})
            units.append(u)
    legmap = {l["maqam_id"]: l for l in legs}
    legmap[33]["article_count"] = 495
    for doc, articles in acts.items():
        if doc != 33:
            legmap[doc]["article_count"] = len(articles)
    legmap[213]["canonical_source_maqam_id"] = 223
    for l in legs:
        l["content_issue"] = "Reviewed supplied-amendment consolidation; article94 held for later juvenile law. Amendment completeness not guaranteed."
    for u in units:
        u["legislation"] = copy.deepcopy(legmap[u["legislation"]["maqam_id"]])
    check_article_counts(legs, units)
    if len(units) != len({u["unit_id"] for u in units}):
        raise ValueError("Duplicate identities after consolidation")
    return units, legs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    baseline = folder / "units.before-reconciliation.jsonl"
    legbase = folder / "legislation.before-reconciliation.jsonl"
    originals = read_jsonl(baseline if baseline.exists() else folder / "units.jsonl")
    legs = read_jsonl(legbase if legbase.exists() else folder / "legislation.jsonl")
    units, legs = reconcile(originals, legs)
    legmap = {l["maqam_id"]: l for l in legs}
    summary = {"review_date": DATE, "applied": args.write, "units": len(units),
        "main_articles": legmap[33]["article_count"],
        "eligible": sum(is_searchable(u, legmap[u["legislation"]["maqam_id"]]) for u in units),
        "held_ids": [u["unit_id"] for u in units if u["needs_review"]],
        "repealed": [u["unit_id"] for u in units if u["article_status"] == "repealed"],
        "inserted": [u["unit_id"] for u in units if u["legislation"]["maqam_id"] == 33 and u["article_suffix"]],
        "source_scope": "Supplied acts only; no exhaustive later-amendment guarantee", "database_changed": False}
    if args.write:
        if not baseline.exists():
            baseline.write_bytes((folder / "units.jsonl").read_bytes())
            legbase.write_bytes((folder / "legislation.jsonl").read_bytes())
        for name, records in [("units", units), ("legislation", legs)]:
            (folder / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        report = ROOT / "data/verification/penal_code/reconciliation.json"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        transcription = ROOT / "data/transcriptions/penal_amendments_reviewed.json"
        transcription.parent.mkdir(parents=True, exist_ok=True)
        transcription.write_text(json.dumps({"pdf_hashes": HASHES, "pdf_pages": PAGES, "texts": TEXTS}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
