"""Aggregate cohort flows with explicit units and source-backed exclusions."""

from copy import deepcopy
import json
from pathlib import Path
from utils.project_store import update_project, require_text, upsert, unique
from utils.evidence_readiness import admitted_evidence


def validate_flow(row):
    require_text(row, "id", "unit", "definition", "reviewer", "reason")
    if set(row) - {
        "id",
        "unit",
        "definition",
        "reviewer",
        "reason",
        "stages",
        "analysis_link",
    }:
        raise ValueError("Unknown flow fields.")
    stages = row.get("stages")
    if not isinstance(stages, list) or not 2 <= len(stages) <= 20:
        raise ValueError("A flow needs two to twenty stages of the same unit.")
    unique(stages)
    for i, stage in enumerate(stages):
        require_text(stage, "id", "label")
        if set(stage) - {"id", "label", "count", "evidence", "exclusions"}:
            raise ValueError("Unknown stage fields; use a separate flow for each unit.")
        if type(stage.get("count")) is not int or not 0 <= stage["count"] <= 10**8:
            raise ValueError("Stage counts must be non-negative integers.")
        if not isinstance(stage.get("evidence"), list) or not stage["evidence"]:
            raise ValueError("Each stage needs source evidence.")
        exclusions = stage.get("exclusions", [])
        if not isinstance(exclusions, list) or (i == 0 and exclusions):
            raise ValueError("Record exclusions on the stage they lead into.")
        for ex in exclusions:
            require_text(ex, "reason")
            if (
                set(ex) != {"count", "reason", "evidence"}
                or type(ex["count"]) is not int
                or ex["count"] <= 0
                or not isinstance(ex["evidence"], list)
                or not ex["evidence"]
            ):
                raise ValueError(
                    "Each exclusion needs a positive count, reason and source evidence."
                )
    link = row.get("analysis_link")
    if link is not None:
        require_text(link, "calculation_id", "pair_id", "field")
        if set(link) != {"calculation_id", "pair_id", "field"} or link["field"] not in {
            "total",
            "complete_pairs",
        }:
            raise ValueError(
                "Link the final flow count to total or complete_pairs in a paired agreement calculation."
            )


def save_flow(workspace, row):
    row = deepcopy(row)
    validate_flow(row)

    def apply(data):
        for stage in row["stages"]:
            if not admitted_evidence(data, stage["evidence"]) or any(
                not admitted_evidence(data, ex["evidence"])
                for ex in stage.get("exclusions", [])
            ):
                raise ValueError(
                    "Flow counts and exclusions need current admitted source evidence."
                )
        upsert(data.setdefault("cohort_flows", []), row)

    return update_project(workspace, apply)


def audit_flows(data):
    findings = []
    rows = data.get("cohort_flows", [])
    unique(rows)
    for row in rows:
        validate_flow(row)
        previous = None
        for stage in row["stages"]:
            if not admitted_evidence(data, stage["evidence"]) or any(
                not admitted_evidence(data, ex["evidence"])
                for ex in stage.get("exclusions", [])
            ):
                findings.append(
                    {
                        "kind": "flow_evidence_stale",
                        "id": row["id"],
                        "stage": stage["id"],
                    }
                )
            if previous is not None and previous != stage["count"] + sum(
                ex["count"] for ex in stage.get("exclusions", [])
            ):
                findings.append(
                    {
                        "kind": "flow_count_mismatch",
                        "id": row["id"],
                        "stage": stage["id"],
                        "unit": row["unit"],
                    }
                )
            previous = stage["count"]
        link = row.get("analysis_link")
        if link:
            from utils.analysis_recipes import verify_calculation

            calc = next(
                (c for c in data["calculations"] if c["id"] == link["calculation_id"]),
                None,
            )
            try:
                if (
                    not calc
                    or calc.get("method") != "paired_continuous_agreement"
                    or not verify_calculation(calc)
                ):
                    raise ValueError("Stale calculation")
                output = json.loads(
                    Path(calc["output"]["path"]).read_text(encoding="utf-8")
                )
                result = next(
                    r for r in output["results"] if r["id"] == link["pair_id"]
                )
                if (
                    result[link["field"]] != previous
                    or calc["recipe"]["sampling_unit"] != row["unit"]
                ):
                    raise ValueError("Counts or units differ")
            except (ValueError, KeyError, StopIteration, OSError):
                findings.append({"kind": "flow_analysis_mismatch", "id": row["id"]})
    return {
        "status": "failed" if findings else "checked" if rows else "not_checked",
        "findings": findings,
        "scope": "Explicit aggregate flows only. Source interpretation and distinct-participant identity require human review.",
    }
