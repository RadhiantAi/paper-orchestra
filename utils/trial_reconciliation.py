"""Separate post-unblinding evidence review; never edits the sealed trial."""

from copy import deepcopy
import shutil

from utils.project_store import (
    create_project,
    load_project,
    update_project,
    private_path,
    file_receipt,
    current_file,
    require_text,
    identity,
)
from utils.project_review import evidence_valid, query_status
from utils.trial_evaluation import validate_freeze
from utils.literature_sources import utc_now
from utils.research_quality import fingerprint

CATEGORIES = ("query", "abstract", "methods", "declarations", "references", "other")


def start_reconciliation(trial, destination, reviewer, reason):
    require_text({"reviewer": reviewer, "reason": reason}, "reviewer", "reason")
    trial, destination = private_path(trial), private_path(destination)
    data = load_project(trial)
    seal = validate_freeze(data)
    reveal = data.get("trial_unblinding", {})
    if reveal.get("freeze_identity") != seal["identity"]:
        raise ValueError("Explicitly unblind the sealed trial first.")
    if destination.exists() or destination.is_relative_to(trial):
        raise ValueError("Use a new reconciliation folder outside the sealed trial.")
    references = [
        deepcopy(a["source"])
        for a in data["source_allocations"]
        if a["role"] == "withheld_reference"
        and a["source"]["sha256"] in reveal["reference_hashes"]
    ]
    if not references or any(not current_file(r) for r in references):
        raise ValueError("Unblinded reference files changed or are unavailable.")
    create_project(destination)
    # A working copy is deliberately separate from the preserved source candidate.
    draft = destination / "revision-draft.docx"
    shutil.copyfile(seal["manuscript"]["path"], draft)
    if file_receipt(draft)["sha256"] != seal["manuscript"]["sha256"]:
        raise ValueError("Candidate changed while copying the revision draft.")
    from utils.project_sources import index_sources

    index_sources(destination, [r["path"] for r in references])
    if any(not current_file(r) for r in references):
        raise ValueError(
            "Reference changed while starting reconciliation; preserve this failed attempt."
        )
    validate_freeze(load_project(trial))

    def apply(new):
        new["reconciliation_origin"] = {
            "freeze_identity": seal["identity"],
            "sealed_zip": seal["zip"],
            "sealed_manuscript": seal["manuscript"],
            "references": references,
            "reviewer": reviewer,
            "reason": reason,
            "at": utc_now(),
            "scope": "Post-unblinding revision. No longer a blinded trial.",
        }
        # Preserve admitted evidence so original query conditions can still be
        # checked. References are new evidence; no old decision is promoted.
        new["sources"] = deepcopy(data["sources"]) + new["sources"]
        new["revision_draft"] = file_receipt(draft)
        new["queries"] = deepcopy(data["queries"])
        for q in new["queries"]:
            q.pop("decisions", None)
            q["evidence"] = []
        new["reconciliation"] = []
        new["trial_figure_inventory"] = deepcopy(data["figures"])

    update_project(destination, apply)
    return {
        "workspace": str(destination),
        "draft": str(draft),
        "queries": len(data["queries"]),
        "author_approval": False,
    }


def save_reconciliation(workspace, row):
    row = deepcopy(row)
    fields = {
        "category",
        "query_id",
        "finding",
        "remaining_check",
        "evidence",
        "reviewer",
        "reason",
    }
    if set(row) != fields or row["category"] not in CATEGORIES:
        raise ValueError("Use the documented reconciliation fields and category.")
    require_text(row, "finding", "remaining_check", "reviewer", "reason")
    if not isinstance(row["evidence"], list) or any(
        not isinstance(e, dict)
        or set(e) != {"source_id", "source_sha256", "locator", "quote"}
        for e in row["evidence"]
    ):
        raise ValueError("Evidence must contain only exact source citation fields.")

    def apply(data):
        if not data.get("reconciliation_origin"):
            raise ValueError("Open a separate post-unblinding workspace first.")
        refs = {r["sha256"] for r in data["reconciliation_origin"]["references"]}
        if not evidence_valid(row["evidence"], data["sources"]) or any(
            e["source_sha256"] not in refs for e in row["evidence"]
        ):
            raise ValueError(
                "Cite exact current text from an explicitly unblinded reference."
            )
        query = next((q for q in data["queries"] if q["id"] == row["query_id"]), None)
        if row["category"] == "query" and query is None:
            raise ValueError("Select an existing author query.")
        if row["category"] != "query" and row["query_id"]:
            raise ValueError("Only query findings have a query ID.")
        row["query_identity"] = identity(query) if query else None
        row["at"] = utc_now()
        row["id"] = fingerprint(row)
        data.setdefault("reconciliation", []).append(row)

    return update_project(workspace, apply)


def reconciliation_rows(data):
    queries = {q["id"]: q for q in data["queries"]}
    rows = []
    for row in data.get("reconciliation", []):
        q = queries.get(row["query_id"])
        valid = evidence_valid(row["evidence"], data["sources"]) and (
            row["category"] != "query" or (q and row["query_identity"] == identity(q))
        )
        rows.append(
            {
                **row,
                "evidence_status": "historical_statement" if valid else "stale",
                "current_author_decision": query_status(q, data["sources"])
                if q
                else "not_recorded",
            }
        )
    return rows
