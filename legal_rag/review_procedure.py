"""Review procedural corpus against saved HTML without approving unresolved amendments."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

from legal_rag.load import read_jsonl

DOMAIN = "civil_and_commercial_procedure"


def normalize(text):
    return re.sub(r"\s+", " ", text or "").strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    folder = root / "data/corpus" / DOMAIN
    units = read_jsonl(folder / "units.jsonl")
    pages = {}
    for number in [4, 5, 6, 117, 1812]:
        path = root / f"data/raw/maqam/legislation/{number}/2026-12-02/verification-page.html"
        soup = BeautifulSoup(path.read_bytes(), "html.parser")
        articles = {}
        for dt in soup.select("dt"):
            a = dt.find("a", href=re.compile(rf"^/legislation/{number}/item/\d+/?$"))
            if not a:
                continue
            nums = re.findall(r"\d+", a.get_text())
            if len(nums) != 1:
                continue
            dd = dt.find_next_sibling("dd")
            paragraphs = dd.find_all("p", recursive=False) if dd else []
            articles[int(nums[0])] = "\n".join(p.get_text("\n", strip=True) for p in paragraphs)
        pages[number] = articles
    report = []
    for unit in units:
        number = unit["legislation"]["maqam_id"]
        source = pages[number].get(unit["article_no"])
        combined = "\n".join(s for s in [unit.get("article_title"), unit["text"]] if s)
        match = source is not None and normalize(combined) == normalize(source)
        reasons = []
        if not match:
            reasons.append("source_text_or_title_differs")
        if unit.get("amended_by") or unit.get("amendment_notes"):
            reasons.append("amendment_reconciliation_required")
        if unit.get("article_status") in {"repealed", "amendment_pending"}:
            reasons.append(unit["article_status"])
        if number == 4 and "محكمة النقض" in unit["text"]:
            reasons.append("2024_global_terminology_amendment")
        # Text fidelity alone does not establish the current consolidated rule.
        if args.write:
            unit["raw_snapshot"] = f"data/raw/maqam/legislation/{number}/2026-12-02/verification-page.html"
            unit["verification"] = "unverified"
            unit["needs_review"] = True
            unit["flags"] = list(dict.fromkeys([*unit.get("flags", []), "current_law_review"]))
            unit["verification_evidence"] = {"method": "procedure-source-audit-v1", "html_match": match,
                                              "issues": reasons, "approved_for_current_retrieval": False}
        report.append({"unit_id": unit["unit_id"], "html_match": match, "issues": reasons,
                       "source_text": source if not match else None})
    output = root / "data/verification" / DOMAIN
    output.mkdir(parents=True, exist_ok=True)
    summary = {"total": len(units), "html_matches": sum(r["html_match"] for r in report),
               "issues": dict(Counter(s for r in report for s in r["issues"])),
               "current_law_approved": 0, "records": report}
    (output / "source-audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.write:
        path = folder / "units.jsonl"
        backup = folder / "units.before-source-audit.jsonl"
        if not backup.exists():
            backup.write_bytes(path.read_bytes())
        assert [u["text"] for u in units] == [u["text"] for u in read_jsonl(path)]
        path.write_text("".join(json.dumps(u, ensure_ascii=False) + "\n" for u in units), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, indent=2))


if __name__ == "__main__":
    main()
