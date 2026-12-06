"""What a review counts: the violations it shows in the code, not its own verdict."""


SHOWN = ("where", "wrong", "required", "consequence")  # the parts of a violation a review shows


def shown(issue) -> bool:
    """Whether a review issue shows a violation: the code lines, what they make, what is required instead and what
    comes out different."""
    return isinstance(issue, dict) and all(str(issue.get(part) or "").strip() for part in SHOWN)


def shown_issues(answer: dict) -> dict:
    """A review answer whose verdict follows from the violations it shows: issues without all their parts become notes
    (``unshown_issues``), and the review approves exactly when none is left. A reviewer's own verdict does not decide:
    an unshown concern never rejects, and a shown violation always does."""
    issues = answer.get("issues") if isinstance(answer.get("issues"), list) else []
    kept = [issue for issue in issues if shown(issue)]
    unshown = [issue for issue in issues if not shown(issue)]
    return {**answer, "issues": kept, "approved": not kept, **({"unshown_issues": unshown} if unshown else {})}
