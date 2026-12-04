from copy import deepcopy
import csv
import json
import math
import pytest
from utils.analysis_recipes import calculate, run_recipe, verify_calculation
from utils.project_store import create_project, load_project
from utils.continuous_results import (
    register_continuous,
    review_continuous,
    resolve_continuous,
)
from utils.continuous_figures import (
    export_continuous_figure,
    figure_values,
    figure_current,
)
from utils.manuscript_consistency import save_claim, audit_consistency, review_finding
from utils.cohort_flow import save_flow, audit_flows
from tests.test_evidence_readiness import primary, flow


def recipe():
    return {
        "name": "paired_continuous_agreement",
        "sampling_unit": "models",
        "independent_units_confirmed": True,
        "units": {"reference": "mm", "comparison": "mm"},
        "pairs": [
            {
                "id": "dimension",
                "label": "Dimension",
                "reference": "reference",
                "comparison": "comparison",
            }
        ],
        "missingness_reason": "Synthetic complete data",
        "icc_model": "two_way_mixed",
        "icc_measurement": "single",
        "normal_difference_assumption_confirmed": True,
        "constant_bias_assumption_confirmed": True,
        "seed": 1729,
        "bootstrap_iterations": 100,
        "confidence": 0.95,
    }


def records(offset=2):
    return [
        {"unit_id": str(i), "reference": str(i), "comparison": str(i + offset)}
        for i in range(1, 12)
    ]


def calculation(tmp_path, rows=None, workspace=None):
    w = workspace or tmp_path / "project"
    if workspace is None:
        create_project(w)
    source = tmp_path / "pairs.csv"
    with source.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["unit_id", "reference", "comparison"])
        writer.writeheader()
        writer.writerows(rows or records())
    calc = run_recipe(
        w,
        recipe(),
        source,
        tmp_path / "analysis",
        "Fixture",
        "Synthetic independent measurements",
    )
    return w, source, calc


def register(w, calc, fields):
    for field in fields:
        register_continuous(
            w,
            field,
            calc["id"],
            {"kind": "agreement", "pair_id": "dimension", "field": field},
            field,
            "Synthetic method definition",
            3,
        )
    review_continuous(w, fields, "Fixture", "Compared values to calculation")


def test_agreement_known_offset_and_exact_anova_values():
    rows = [
        {"unit_id": str(i), "reference": str(i), "comparison": str(i + 2)}
        for i in range(5)
    ]
    result = calculate(recipe(), rows)["results"][0]
    # Exact balanced ANOVA: MS(subject)=5, MS(method)=10, MS(error)=0.
    assert result["icc_agreement"] == pytest.approx(5 / 9)
    assert result["icc_consistency"] == pytest.approx(1)
    assert result["sem_residual"] == 0
    assert result["bias"] == 2
    assert result["limits_of_agreement"] == [2, 2]
    assert result["larger"] == 5
    assert calculate(recipe(), list(reversed(rows))) == calculate(recipe(), rows)
    rows = [
        {"unit_id": str(i), "reference": x, "comparison": y}
        for i, (x, y) in enumerate([(1, 2), (2, 1), (4, 6), (7, 8)])
    ]
    result = calculate(recipe(), rows)["results"][0]
    # Residual SSE=19/8, df=3, difference variance=19/12.
    assert result["sem_residual"] == pytest.approx(math.sqrt(19 / 24))
    assert result["sd_difference"] == pytest.approx(math.sqrt(19 / 12))
    assert result["bias"] == 0.75
    assert result["smaller"] == 1 and result["larger"] == 3


def test_missingness_constant_data_and_unconfirmed_limits_are_explicit():
    rows = records()
    rows[0]["comparison"] = ""
    spec = recipe()
    spec["normal_difference_assumption_confirmed"] = False
    result = calculate(spec, rows)
    row = result["results"][0]
    assert row["complete_pairs"] == 10 and row["missing_pairs"] == 1
    assert row["limits_of_agreement"] is None and row["loa_lower_ci"] is None
    rows = [{"unit_id": str(i), "reference": "0", "comparison": "0"} for i in range(4)]
    row = calculate(recipe(), rows)["results"][0]
    assert (
        row["equal"] == 4
        and row["icc_agreement"] is None
        and row["icc_agreement_ci"] is None
    )
    assert "unit_id" not in row
    for r in rows[:2]:
        r["comparison"] = ""
    row = calculate(recipe(), rows)["results"][0]
    assert row["bias"] is None and row["complete_pairs"] == 2


def test_consistency_is_invariant_to_large_constant_method_bias():
    row = calculate(recipe(), records(1_000_000_000))["results"][0]
    assert row["icc_consistency"] == pytest.approx(1)
    assert row["icc_agreement"] < 1e-12


@pytest.mark.parametrize(
    "mutate",
    [
        lambda s, r: s.update(independent_units_confirmed=False),
        lambda s, r: s.update(icc_model="one_way"),
        lambda s, r: s.update(icc_measurement="average"),
        lambda s, r: s["units"].update(comparison="cm"),
        lambda s, r: s.update(confidence=float("nan")),
        lambda s, r: r[0].update(comparison="NaN"),
        lambda s, r: r[0].update(comparison=True),
        lambda s, r: r[0].update(unit_id=r[1]["unit_id"]),
        lambda s, r: r[0].update(unexpected="secret"),
        lambda s, r: s.update(normal_difference_assumption_confirmed="yes"),
    ],
)
def test_agreement_rejects_unsafe_design_and_malformed_inputs(mutate):
    spec, rows = recipe(), records()
    mutate(spec, rows)
    with pytest.raises(ValueError):
        calculate(spec, rows)


def test_linked_bias_intervals_limits_and_staleness(tmp_path):
    w, source, calc = calculation(tmp_path)
    fields = [
        "bias",
        "bias_ci",
        "limits_of_agreement",
        "icc_consistency",
        "icc_consistency_ci",
    ]
    register(w, calc, fields)
    assert resolve_continuous(load_project(w))["bias"] == "2.000"
    spec = {
        "id": "agreement",
        "title": "Synthetic bias",
        "axis_label": "Comparison minus reference",
        "items": [
            {
                "result_id": "bias",
                "interval_id": "bias_ci",
                "limits_id": "limits_of_agreement",
                "label": "Dimension",
            }
        ],
    }
    values = figure_values(load_project(w), spec)
    assert values["values"][0]["limits_of_agreement"] == [2, 2]
    assert values["values"][0]["display_interval"] == "2.000 to 2.000"
    bad = deepcopy(spec)
    bad["items"][0]["interval_id"] = "limits_of_agreement"
    with pytest.raises(ValueError, match="same calculation"):
        figure_values(load_project(w), bad)
    exported = export_continuous_figure(w, spec, tmp_path / "plot")
    assert figure_current(load_project(w), exported)
    source.write_text("Changed original measurements")
    assert not verify_calculation(calc)
    assert not figure_current(load_project(w), exported)


def test_universal_claims_metric_labels_and_cohort_units(tmp_path):
    w, _, evidence = primary(tmp_path)
    rows = records()
    rows[0]["comparison"] = "0"
    _, _, calc = calculation(tmp_path, rows, w)
    register(w, calc, ["icc_consistency"])
    save_flow(
        w,
        {
            **flow(evidence),
            "analysis_link": {
                "calculation_id": calc["id"],
                "pair_id": "dimension",
                "field": "complete_pairs",
            },
        },
    )
    assert audit_flows(load_project(w))["status"] == "checked"
    universal = {
        "id": "all",
        "kind": "universal_direction",
        "quote": "All printed measurements were larger.",
        "calculation_id": calc["id"],
        "pair_id": "dimension",
        "direction": "larger",
    }
    save_claim(w, universal)
    value = resolve_continuous(load_project(w))["icc_consistency"]
    metric = {
        "id": "icc",
        "kind": "metric_label",
        "quote": f"Agreement ICC was {value}.",
        "result_id": "icc_consistency",
        "metric": "icc_agreement",
    }
    save_claim(w, metric)
    cohort = {
        "id": "flow",
        "kind": "cohort_count",
        "quote": "11 participants were analysed.",
        "flow_id": "models",
        "stage_id": "analysed",
        "unit": "participants",
        "count": 11,
    }
    save_claim(w, cohort)
    text = "\n".join([universal["quote"], metric["quote"], cohort["quote"]])
    report = audit_consistency(load_project(w), text)
    kinds = {r["kind"] for r in report["findings"]}
    assert {
        "universal_claim_contradicts_pairs",
        "metric_label_contradicts_calculation",
        "cohort_claim_contradicts_flow",
    } <= kinds
    with pytest.raises(ValueError, match="Correct contradictory"):
        review_finding(
            w, text, report["findings"][0]["id"], "Fixture", "Waiver attempt"
        )
    metric.update(metric="icc_consistency", quote=f"Consistency ICC was {value}.")
    save_claim(w, metric)
    cohort.update(unit="models", quote="11 models were analysed.")
    save_claim(w, cohort)
    text = "\n".join([universal["quote"], metric["quote"], cohort["quote"]])
    kinds = {r["kind"] for r in audit_consistency(load_project(w), text)["findings"]}
    assert (
        "metric_label_contradicts_calculation" not in kinds
        and "cohort_claim_contradicts_flow" not in kinds
    )


def test_review_candidates_do_not_invent_p_values_or_approval(tmp_path):
    w, _, _ = calculation(tmp_path)
    text = "Every dimension was larger.\nInterclass correlation was reported.\np = 0.00.\nThe SEM establishes acceptable accuracy."
    report = audit_consistency(load_project(w), text)
    kinds = {r["kind"] for r in report["findings"]}
    assert {
        "unmapped_universal_comparison",
        "icc_terminology_needs_review",
        "zero_p_value_display",
        "sem_accuracy_interpretation",
    } <= kinds
    row = next(r for r in report["findings"] if r["kind"] == "zero_p_value_display")
    review_finding(
        w,
        text,
        row["id"],
        "Fixture",
        "Display issue acknowledged; recover unrounded p before submission",
    )
    assert any(
        r["kind"] == "zero_p_value_display"
        for r in audit_consistency(load_project(w), text)["reviewed_findings"]
    )
    assert not audit_consistency(load_project(w), text + " revised")[
        "reviewed_findings"
    ]
    assert not any(
        r["kind"] == "zero_p_value_display"
        for r in audit_consistency(load_project(w), "p = 0.001\np = 0.01\np = 0.0e-3")[
            "findings"
        ]
    )
