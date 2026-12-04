"""Explicit quantitative claim checks plus conservative text review candidates."""

import re
from utils.project_store import require_text

KINDS = {"universal_direction", "metric_label", "cohort_count"}
METRIC_WORDS = {
    "icc_agreement": r"\b(?:absolute\s+)?agreement\b",
    "icc_consistency": r"\bconsistency\b",
    "sem_residual": r"\bSEM\b|\bresidual\s+(?:scatter|error)\b",
    "bias": r"\bbias\b|\bmean\s+difference\b",
}


def validate_quantitative(row):
    kind = row["kind"]
    if kind == "universal_direction":
        require_text(row, "calculation_id", "pair_id", "direction")
        direction_words = {
            "larger": r"\b(larger|greater|higher|exceed\w*)\b",
            "smaller": r"\b(smaller|lower|less)\b",
            "equal": r"\b(equal|identical)\b",
        }
        if (
            row["direction"] not in direction_words
            or not re.search(r"\b(all|every|each)\b", row["quote"], re.I)
            or not re.search(direction_words[row["direction"]], row["quote"], re.I)
        ):
            raise ValueError(
                "Map a quoted universal claim with an explicit comparison direction."
            )
    elif kind == "metric_label":
        require_text(row, "result_id", "metric")
        if row["metric"] not in METRIC_WORDS or not re.search(
            METRIC_WORDS[row["metric"]], row["quote"], re.I
        ):
            raise ValueError(
                "The declared metric label must appear in the quoted claim."
            )
    else:
        require_text(row, "flow_id", "stage_id", "unit")
        if (
            type(row.get("count")) is not int
            or row["count"] < 0
            or not re.search(
                r"(?<![\d.])" + str(row["count"]) + r"(?![\d.])", row["quote"]
            )
            or row["unit"] not in row["quote"]
        ):
            raise ValueError(
                "The mapped count and literal unit must appear in the quoted claim."
            )


def audit_quantitative(data, claim, add, cache):
    import json
    from pathlib import Path
    from utils.analysis_recipes import verify_calculation

    quote, cid, kind = claim["quote"], claim["id"], claim["kind"]
    if kind == "cohort_count":
        from utils.cohort_flow import audit_flows

        if "flow_report" not in cache:
            cache["flow_report"] = audit_flows(data)
        flow = next(
            (r for r in data.get("cohort_flows", []) if r["id"] == claim["flow_id"]),
            None,
        )
        stage = next(
            (s for s in (flow or {}).get("stages", []) if s["id"] == claim["stage_id"]),
            None,
        )
        stale = any(
            r.get("id") == claim["flow_id"] for r in cache["flow_report"]["findings"]
        )
        if (
            not stage
            or stale
            or flow["unit"] != claim["unit"]
            or stage["count"] != claim["count"]
        ):
            add("cohort_claim_contradicts_flow", quote, cid, "error")
        return
    if kind == "metric_label":
        from utils.continuous_results import resolve_continuous

        try:
            if "continuous_values" not in cache:
                cache["continuous_values"] = resolve_continuous(data)
            result = next(
                r
                for r in data.get("continuous_results", [])
                if r["id"] == claim["result_id"]
            )
            displayed = cache["continuous_values"][result["id"]]
            if (
                result["selector"].get("kind") != "agreement"
                or result["selector"]["field"] != claim["metric"]
            ):
                add("metric_label_contradicts_calculation", quote, cid, "error")
            if not re.search(
                r"(?<![\d.])" + re.escape(displayed) + r"(?![\d.])", quote
            ):
                add("metric_value_missing_or_different", quote, cid, "error")
        except (ValueError, KeyError, OSError, StopIteration):
            add("metric_result_stale_or_unreviewed", quote, cid, "error")
        return
    key = "calculation:" + claim["calculation_id"]
    if key not in cache:
        calc = next(
            (c for c in data["calculations"] if c["id"] == claim["calculation_id"]),
            None,
        )
        cache[key] = (
            json.loads(Path(calc["output"]["path"]).read_text(encoding="utf-8"))
            if calc
            and calc.get("method") == "paired_continuous_agreement"
            and verify_calculation(calc)
            else None
        )
    output = cache[key]
    row = next(
        (r for r in (output or {}).get("results", []) if r["id"] == claim["pair_id"]),
        None,
    )
    if row is None:
        add("direction_calculation_stale_or_missing", quote, cid, "error")
    elif row["complete_pairs"] == 0 or row[claim["direction"]] != row["complete_pairs"]:
        add(
            "universal_claim_contradicts_pairs",
            quote,
            cid,
            "error",
            complete_pairs=row["complete_pairs"],
            matching_pairs=row[claim["direction"]],
        )
    elif row["missing_pairs"]:
        add("universal_claim_missing_pairs", quote, cid)


def text_candidates(manuscript, claims, add):
    for paragraph in manuscript.splitlines():
        text = paragraph.strip()
        if re.search(r"\bp\s*=\s*0(?:[.,]0+)?(?![\deE]|[.,]\d)", text, re.I):
            add("zero_p_value_display", text)
        if re.search(r"\binterclass\s+correlation\b", text, re.I):
            add("icc_terminology_needs_review", text)
        if (
            re.search(r"\bICC\b|\bintraclass\s+correlation\b", text, re.I)
            and re.search(r"\b(agreement|consistency)\b", text, re.I)
            and re.search(r"\d", text)
        ):
            if not any(
                c["kind"] == "metric_label" and c["quote"] == text for c in claims
            ):
                add("unmapped_icc_metric_statement", text)
        if re.search(r"\b(all|every|each)\b", text, re.I) and re.search(
            r"\b(larger|smaller|greater|higher|lower|equal|exceed\w*)\b", text, re.I
        ):
            if not any(
                c["kind"] == "universal_direction" and c["quote"] == text
                for c in claims
            ):
                add("unmapped_universal_comparison", text)
        if re.search(r"\bSEM\b", text, re.I) and re.search(
            r"\b(accuracy|bound|maximum|within|acceptable)\b", text, re.I
        ):
            add("sem_accuracy_interpretation", text)
        if re.search(
            r"\b(clinically\s+(?:accurate|acceptable)|acceptable\s+(?:accuracy|fidelity)|sufficient\s+(?:accuracy|fidelity))\b",
            text,
            re.I,
        ):
            add("clinical_threshold_needs_evidence", text)
