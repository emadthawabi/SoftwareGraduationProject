"""Source eligibility shared by loading and corpus chunk previews."""

from datetime import date, datetime
from zoneinfo import ZoneInfo


def legal_today():
    return datetime.now(ZoneInfo("Asia/Hebron")).date()


def within_validity(unit, as_of=None):
    today = as_of or legal_today()
    start, end = unit.get("valid_from"), unit.get("valid_until")
    start = date.fromisoformat(start) if isinstance(start, str) else start
    end = date.fromisoformat(end) if isinstance(end, str) else end
    return (start is None or start <= today) and (end is None or today < end)


def current_text_allowed(unit, as_of=None):
    status = unit.get("article_status")
    flags = {f if isinstance(f, str) else f.get("flag", "") for f in unit.get("flags", [])}
    return (within_validity(unit, as_of) and bool(unit.get("text", "").strip())
            and status not in {"repealed", "amendment_pending", "historical", "superseded"}
            and not flags.intersection({"repealed", "amendment_pending", "current_law_review",
                                        "amendment_act_only", "staging_only",
                                        "exclude_from_current_law"}))
