"""Source eligibility shared by loading and corpus chunk previews."""


def current_text_allowed(unit):
    status = unit.get("article_status")
    flags = {f if isinstance(f, str) else f.get("flag", "") for f in unit.get("flags", [])}
    return (bool(unit.get("text", "").strip())
            and status not in {"repealed", "amendment_pending", "historical", "superseded"}
            and not flags.intersection({"repealed", "amendment_pending", "current_law_review",
                                        "amendment_act_only"}))
