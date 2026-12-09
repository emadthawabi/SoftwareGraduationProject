"""Prepare dated criminal-procedure versions from the reviewed source baseline.

Preview by default. --write updates corpus/evidence files, never the database.
"""

import argparse
import copy
import hashlib
import json
import re
from datetime import date
from pathlib import Path

from legal_rag.criminal_2026_text import EFFECTIVE, PAGES, PDF, PDF_SHA256, PDF_URL, TEXT, operative
from legal_rag.load import check_article_counts, read_jsonl
from legal_rag.paragraphs import extract
from legal_rag.source_policy import legal_today
from legal_rag.verify_criminal import FUTURE_TARGETS, audit, replace_paragraph

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "criminal_procedure"
REPLACE = {186: 3, 231: 5, 244: 6, 302: 9, 304: 10, 324: 14, 329: 15}
REPEAL = {245: 7, 247: 8, 306: 11}
OPERATIONS = {72: 2, 229: 4, 319: 13, 333: 16, 372: 17, **REPLACE, **REPEAL}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def provenance(article, pdf_hash):
    return {"maqam_id": 2165, "article_no": article, "effective_from": EFFECTIVE,
            "pdf_pages": PAGES[article], "pdf_sha256": pdf_hash,
            "raw_snapshot": PDF, "source_url": PDF_URL + f"#page={PAGES[article][0]}",
            "method": "reviewed_pdf_transcription_explicit_operation_v1"}


def build(originals, legislation, pdf_hash, future=False, source_checks=None):
    units, legs = copy.deepcopy(originals), copy.deepcopy(legislation)
    by_leg = {leg["maqam_id"]: leg for leg in legs}
    source_checks = source_checks or {}
    main = {u["article_no"]: u for u in units if u["legislation"]["maqam_id"] == 20}
    assert len(main) == 486 and set(OPERATIONS) == FUTURE_TARGETS
    for u in units:
        if u["legislation"]["maqam_id"] != 20:
            continue
        n = u["article_no"]
        old_text = u["text"]
        source_check = source_checks.get(u["unit_id"], {})
        if source_check.get("method") == "reviewed-amendment-reconstruction":
            u["original_source_item_url"] = u.get("source_item_url")
            u["source_item_url"] = source_check["evidence_urls"][-1]
            u["source_item_id"] = None
        u["article_suffix"] = ""
        u["article_status"] = "effective_source_checked"
        u["flags"] = [f for f in u.get("flags", [])
                      if f not in {"amendment_pending", "repealed", "current_law_review"}]
        u["needs_review"] = False
        u["valid_from"] = None
        u["valid_until"] = EFFECTIVE if n in OPERATIONS and not future else None
        if n in OPERATIONS:
            evidence = provenance(OPERATIONS[n], pdf_hash)
            u["scheduled_amendment"] = evidence
            if future:
                if n in REPLACE:
                    u["text"] = operative(REPLACE[n])
                elif n in REPEAL:
                    u["text"] = ""
                    u["article_status"] = "repealed"
                    u["flags"].append("repealed")
                elif n == 72:
                    # Replace2 and append3 without touching retained paragraph1.
                    u["text"] = replace_paragraph(old_text, 2, operative(2))
                elif n == 229:
                    if re.search(r"(?m)^\s*[56]\s*[.-]", old_text):
                        raise ValueError("Baseline229 already contains future paragraphs")
                    u["text"] = old_text.rstrip() + "\n" + operative(4)
                elif n == 319:
                    u["text"] = replace_paragraph(old_text, 2, operative(13))
                elif n == 333:
                    if re.match(r"\s*1\s*[.-]", old_text):
                        raise ValueError("Baseline333 already renumbered")
                    u["text"] = "1. " + old_text.strip() + "\n" + operative(16)
                elif n == 372:
                    if old_text.count("بهيئة مغايرة") != 1:
                        raise ValueError("Unexpected372 deletion boundary")
                    u["text"] = old_text.replace("بهيئة مغايرة", "").strip()
                u["historical_text"] = old_text
                u["valid_from"] = EFFECTIVE
                u["amendment_provenance"] = [*u.get("amendment_provenance", []), evidence]
                u["text_source"] = "consolidated_from_pdf"
                u["verification"] = "pdf_transcribed_checked"
                u["pdf_compared"] = True
                u["source_item_url"] = evidence["source_url"]
                u["source_item_id"] = None
                u["raw_snapshot"] = PDF
                u["transcription"] = "data/transcriptions/criminal_2165_reviewed.json"
        u["verification_evidence"] = {**u.get("verification_evidence", {}),
            "temporal_method": "criminal_explicit_operations_v1", "future_version": future,
            "effective_boundary": EFFECTIVE,
            "scope": "Reviewed supplied acts through2165 only; not all-amendments completeness"}
        u["sha256"] = sha(u["text"])
        structured = extract(u)
        u.update(structured)
    # The insertion is a distinct identity, never ordinary313.
    if future:
        u = copy.deepcopy(main[313])
        evidence = provenance(12, pdf_hash)
        u.update(unit_id="maqam:20:art:313:bis", article_no=313, article_suffix="مكرر",
                 article_title="استخدام التقنيات التكنولوجية والاتصالات في الإجراءات الجزائية",
                 title_inferred=True, text=operative(12), historical_text=None,
                 chapter="الفصل الحادي عشر استخدام التقنيات التكنولوجية والاتصالات في الإجراءات الجزائية",
                 order=main[313]["order"], verification="pdf_transcribed_checked", pdf_compared=True,
                 text_source="pdf_transcription", article_status="effective_source_checked",
                 valid_from=EFFECTIVE, valid_until=None, needs_review=False, flags=[],
                 source_item_url=evidence["source_url"], source_item_id=None, raw_snapshot=PDF,
                 source_url=evidence["source_url"], source_page_url=PDF_URL,
                 transcription="data/transcriptions/criminal_2165_reviewed.json",
                 amendment_provenance=[evidence], amendment_notes=[], temporal_review=None,
                 verification_evidence={"method": "visual_pdf_transcription", "pdf_sha256": pdf_hash})
        u["sha256"] = sha(u["text"])
        units.append(extract(u))
    # Keep the full act in the corpus as evidence, excluded from current retrieval.
    template = copy.deepcopy(originals[0])
    for n, text in TEXT.items():
        evidence = provenance(n, pdf_hash)
        u = copy.deepcopy(template)
        u.update(unit_id=f"maqam:2165:art:{n}", legislation=copy.deepcopy(by_leg[2165]),
                 article_no=n, article_suffix="", article_title=None, title_inferred=False,
                 part=None, chapter=None, order=n, text=text, historical_text=None,
                 lead_in=None, paragraphs=[], paragraph_kind=None,
                 verification="pdf_transcribed_checked", pdf_compared=True,
                 article_status="amendment_record", valid_from=EFFECTIVE, valid_until=None,
                 needs_review=False, flags=["amendment_act_only"],
                 refs_out=[], refs_in=[], delegates_to=[], delegated_from=[], judgment_count=0,
                 text_source="pdf_transcription", source_page_url=PDF_URL,
                 source_item_url=evidence["source_url"], source_item_id=None,
                 source_url=evidence["source_url"], raw_snapshot=PDF,
                 transcription="data/transcriptions/criminal_2165_reviewed.json",
                 sha256=sha(text), amendment_notes=[], scheduled_amendment=None, temporal_review=None,
                 amendment_provenance=[evidence],
                 verification_evidence={"method": "visual_pdf_transcription", "pdf_sha256": pdf_hash,
                                        "layout": "line wrapping, list markers and nonsemantic diacritics regularized"})
        units.append(u)
    by_leg[20]["article_count"] = 487 if future else 486
    by_leg[2165]["article_count"] = 19
    for leg in legs:
        leg["content_issue"] = ("Reviewed supplied acts, not assurance of amendment completeness. "
            f"Temporal boundary {EFFECTIVE}; selected {'post' if future else 'pre'}-commencement version.")
    for u in units:
        u["legislation"] = copy.deepcopy(by_leg[u["legislation"]["maqam_id"]])
    check_article_counts(legs, units)
    assert len(units) == len({u["unit_id"] for u in units})
    return units, legs


def save(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=legal_today())
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = ROOT / "data/corpus" / DOMAIN
    baseline = folder / "units.before-temporal.jsonl"
    legbase = folder / "legislation.before-temporal.jsonl"
    originals = read_jsonl(baseline if baseline.exists() else folder / "units.jsonl")
    legs = read_jsonl(legbase if legbase.exists() else folder / "legislation.jsonl")
    checks = audit(originals)
    if len(originals) != 569 or not all(r["matched"] for r in checks):
        raise ValueError("Expected the source-verified569-record baseline")
    pdf_hash = hashlib.sha256((ROOT / PDF).read_bytes()).hexdigest()
    if pdf_hash != PDF_SHA256:
        raise ValueError("PDF differs from the reviewed snapshot; review it before approving transcription")
    source_checks = {row["unit_id"]: row for row in checks}
    current, current_legs = build(originals, legs, pdf_hash, source_checks=source_checks)
    future, future_legs = build(originals, legs, pdf_hash, future=True, source_checks=source_checks)
    is_future = args.as_of >= date.fromisoformat(EFFECTIVE)
    selected, selected_legs = (future, future_legs) if is_future else (current, current_legs)
    if args.write:
        if args.as_of != legal_today():
            raise ValueError("--write requires today's Hebron date; other dates are preview-only")
        if not baseline.exists():
            baseline.write_bytes((folder / "units.jsonl").read_bytes())
            legbase.write_bytes((folder / "legislation.jsonl").read_bytes())
        save(folder / "units.jsonl", selected)
        save(folder / "legislation.jsonl", selected_legs)
        for label, records in [("pre-commencement", current), ("post-commencement", future)]:
            save(ROOT / f"data/derived/{DOMAIN}/{label}.jsonl", records)
        path = ROOT / "data/transcriptions/criminal_2165_reviewed.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"pdf": PDF, "pdf_sha256": pdf_hash,
            "effective_from": EFFECTIVE, "articles": [
                {"article_no": n, "text": t, "pdf_pages": PAGES[n]} for n, t in TEXT.items()]},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        from legal_rag.load import is_searchable

        legmap = {leg["maqam_id"]: leg for leg in selected_legs}
        report = ROOT / "data/verification/criminal_procedure/temporal-reconciliation.json"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(json.dumps({"as_of": args.as_of.isoformat(),
            "selected_version": "post-commencement" if is_future else "pre-commencement",
            "effective_boundary": EFFECTIVE, "total_units": len(selected),
            "eligible": sum(is_searchable(u, legmap[u["legislation"]["maqam_id"]]) for u in selected),
            "pdf_sha256": pdf_hash, "amendment_articles": len(TEXT),
            "baseline": baseline.relative_to(ROOT).as_posix(),
            "source_scope": "Supplied acts only, not assurance of all amendments or territorial applicability",
            "version_activation": "Explicit reconcile, reload and chunk regeneration required; expired versions are filtered automatically",
            "transcription_sha256": sha(json.dumps(TEXT, ensure_ascii=False, sort_keys=True))},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"as_of": args.as_of.isoformat(), "applied": args.write,
        "selected_version": "post-commencement" if is_future else "pre-commencement",
        "units": len(selected), "main_articles": next(l["article_count"] for l in selected_legs if l["maqam_id"] == 20),
        "amendment_articles_transcribed": len(TEXT), "effective_boundary": EFFECTIVE,
        "database_changed": False}, indent=2))


if __name__ == "__main__":
    main()
