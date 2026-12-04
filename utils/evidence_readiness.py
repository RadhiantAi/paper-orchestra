"""Source-bound readiness decisions, without opening withheld references."""

from copy import deepcopy
from utils.project_store import update_project, require_text, upsert
from utils.project_review import evidence_valid
from utils.research_quality import fingerprint

CATEGORIES = {
    "methods": "Study and measurement methods",
    "cohort": "Cohort, selection and exclusions",
    "units": "Measurement units and landmark definitions",
    "production": "Acquisition or production settings",
    "figures": "Original figures and full legends",
    "ethics": "Ethics and consent records",
    "references": "References and supporting literature",
}
STATES = ("available", "missing", "withheld", "not_applicable")


def admitted_evidence(data, evidence):
    if (
        not isinstance(evidence, list)
        or not evidence
        or any(not isinstance(e, dict) for e in evidence)
    ):
        return False
    # Evidence is a text citation, never an additional file receipt. Recovery
    # follows receipts recursively, so reject hidden paths before saving them.
    fields = {"source_id", "source_sha256", "locator", "quote"}
    if any(
        set(e) != fields
        or any(not isinstance(e[k], str) or not e[k].strip() for k in fields)
        for e in evidence
    ):
        return False
    if not evidence_valid(evidence, data["sources"]):
        return False
    sources = {s["id"]: s for s in data["sources"]}
    from utils.strict_trial import admit

    try:
        for e in evidence:
            s = sources[e["source_id"]]
            if s.get("status") in {"unreadable", "excluded"}:
                return False
            admit(data, s["sha256"], path=s.get("path"), origin=s.get("origin"))
    except ValueError:
        return False
    return True


def validate_item(row):
    require_text(row, "id", "status", "reason", "reviewer")
    if row["id"] not in CATEGORIES or row["status"] not in STATES:
        raise ValueError("Choose a known source category and readiness status.")
    evidence = row.get("evidence", [])
    if not isinstance(evidence, list):
        raise ValueError("Evidence must be a list of exact source passages.")
    if row["status"] == "available" and not evidence:
        raise ValueError("Available evidence requires a current source passage.")
    if row["status"] != "available" and evidence:
        raise ValueError(
            "Gap declarations contain reasons only; do not copy withheld evidence."
        )


def save_readiness(workspace, row):
    row = deepcopy(row)
    if set(row) - {"id", "status", "reason", "reviewer", "evidence"}:
        raise ValueError("Unknown readiness fields.")
    validate_item(row)

    def apply(data):
        if data.get("trial_protocol"):
            raise ValueError(
                "Readiness is frozen with the protocol; start a new project for amendments."
            )
        if row["status"] == "available" and not admitted_evidence(
            data, row["evidence"]
        ):
            raise ValueError("Readiness needs current admitted source evidence.")
        upsert(data.setdefault("evidence_readiness", []), row)

    return update_project(workspace, apply)


def audit_readiness(data):
    items = data.get("evidence_readiness", [])
    rows = {r["id"]: r for r in items}
    problems, gaps = [], []
    if len(rows) != len(items) or set(rows) - set(CATEGORIES):
        problems.append({"kind": "invalid_readiness_categories"})
    for category in CATEGORIES:
        row = rows.get(category)
        if row is None:
            problems.append(
                {"kind": "source_category_unassessed", "category": category}
            )
            continue
        try:
            validate_item(row)
        except (ValueError, TypeError):
            problems.append(
                {"kind": "invalid_readiness_decision", "category": category}
            )
            continue
        if row["status"] == "available" and not admitted_evidence(
            data, row["evidence"]
        ):
            problems.append({"kind": "readiness_evidence_stale", "category": category})
        elif row["status"] in {"missing", "withheld"}:
            gaps.append(
                {"category": category, "status": row["status"], "reason": row["reason"]}
            )
    return {
        "status": "blocked" if problems else "incomplete" if gaps else "complete",
        "problems": problems,
        "gaps": gaps,
        "items": deepcopy(items),
        "identity": fingerprint(items),
        "author_approval": False,
        "scope": "Operator assessment of admitted sources. Availability does not establish methodological adequacy or author approval.",
    }
