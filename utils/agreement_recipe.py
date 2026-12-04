"""Paired continuous agreement: fixed methods, independent units, no approval.

ICC(A,1) and ICC(C,1): two-way ANOVA single-measurement estimators.
SEM here means sqrt(residual mean square), not a bound on systematic error.
Intervals use a deterministic paired-row percentile bootstrap, not F intervals.
See docs/evidence-readiness.md for formulas, sources and scope.
"""

import math
import re
from statistics import NormalDist
import numpy as np
from utils.project_store import require_text

METRICS = (
    "bias",
    "sd_difference",
    "sem_residual",
    "icc_agreement",
    "icc_consistency",
    "loa_lower",
    "loa_upper",
)
COUNTS = {"total", "complete_pairs", "missing_pairs", "larger", "smaller", "equal"}
FIELDS = set(METRICS) | {m + "_ci" for m in METRICS} | COUNTS | {"limits_of_agreement"}


def estimates(values, loa):
    n = len(values)
    differences = values[:, 1] - values[:, 0]
    bias = float(differences.mean())
    sd = float(differences.std(ddof=1))
    grand = values.mean()
    subject = values.mean(axis=1)
    method = values.mean(axis=0)
    ms_subject = float(2 * np.sum((subject - grand) ** 2) / (n - 1))
    ms_method = float(n * np.sum((method - grand) ** 2))
    residual = values - subject[:, None] - method[None, :] + grand
    ms_error = float(np.sum(residual**2) / (n - 1))
    numerator = ms_subject - ms_error
    denominator = ms_subject + ms_error
    absolute_denominator = denominator + 2 * (ms_method - ms_error) / n

    def ratio(d, scale):
        return (
            numerator / d
            if d > np.finfo(float).eps * max(scale, np.finfo(float).tiny)
            else None
        )

    z = NormalDist().inv_cdf(0.975)
    return {
        "bias": bias,
        "sd_difference": sd,
        "sem_residual": math.sqrt(ms_error),
        "icc_agreement": ratio(
            absolute_denominator, max(ms_subject, ms_method, ms_error)
        ),
        "icc_consistency": ratio(denominator, max(ms_subject, ms_error)),
        "loa_lower": bias - z * sd if loa else None,
        "loa_upper": bias + z * sd if loa else None,
    }


def calculate_agreement(recipe, rows):
    allowed = {
        "name",
        "sampling_unit",
        "independent_units_confirmed",
        "units",
        "pairs",
        "missingness_reason",
        "icc_model",
        "icc_measurement",
        "normal_difference_assumption_confirmed",
        "constant_bias_assumption_confirmed",
        "confidence",
        "seed",
        "bootstrap_iterations",
    }
    if set(recipe) - allowed:
        raise ValueError("Unknown paired agreement options.")
    require_text(recipe, "sampling_unit", "missingness_reason")
    if recipe.get("independent_units_confirmed") is not True:
        raise ValueError(
            "Confirm independent units; repeated or clustered data require a separate method."
        )
    if (
        recipe.get("icc_model") not in {"two_way_mixed", "two_way_random"}
        or recipe.get("icc_measurement") != "single"
    ):
        raise ValueError(
            "Explicitly select a two-way mixed/random model and single measurement ICC."
        )
    for key in (
        "normal_difference_assumption_confirmed",
        "constant_bias_assumption_confirmed",
    ):
        if type(recipe.get(key)) is not bool:
            raise ValueError("Explicitly record both limits-of-agreement assumptions.")
    loa = (
        recipe["normal_difference_assumption_confirmed"]
        and recipe["constant_bias_assumption_confirmed"]
    )
    units, pairs = recipe.get("units"), recipe.get("pairs")
    if (
        not isinstance(units, dict)
        or not 2 <= len(units) <= 40
        or any(
            not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,49}", k)
            or k == "unit_id"
            or not isinstance(v, str)
            or not v.strip()
            for k, v in units.items()
        )
    ):
        raise ValueError("Declare measurement columns and units.")
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= 20:
        raise ValueError("Declare one to twenty measurement pairs.")
    seen, used = set(), set()
    for pair in pairs:
        require_text(pair, "id", "label", "reference", "comparison")
        if (
            set(pair) != {"id", "label", "reference", "comparison"}
            or pair["id"] in seen
        ):
            raise ValueError("Pair IDs must be unique and fields explicit.")
        a, b = pair["reference"], pair["comparison"]
        if a == b or a not in units or b not in units or units[a] != units[b]:
            raise ValueError(
                "Each pair requires distinct columns with identical units; convert units explicitly first."
            )
        seen.add(pair["id"])
        used.update((a, b))
    if used != set(units):
        raise ValueError("Every measurement column must belong to a declared pair.")
    confidence, iterations, seed = (
        recipe.get("confidence", 0.95),
        recipe.get("bootstrap_iterations", 2000),
        recipe.get("seed", 0),
    )
    if type(confidence) not in {int, float} or not 0.5 < confidence < 1:
        raise ValueError("Confidence must be between 0.5 and 1.")
    if (
        type(seed) is not int
        or not 0 <= seed < 2**32
        or type(iterations) is not int
        or not 100 <= iterations <= 20000
    ):
        raise ValueError("Use an unsigned seed and 100 to 20,000 bootstrap draws.")
    if not 3 <= len(rows) <= 10000 or len(rows) * len(pairs) * iterations > 20_000_000:
        raise ValueError("Use at least three rows within the paired resampling budget.")
    parsed, seen = [], set()
    for row in rows:
        if set(row) != set(units) | {"unit_id"} or any(v is None for v in row.values()):
            raise ValueError(
                "CSV must contain exactly unit_id and the declared measurements."
            )
        uid = str(row["unit_id"]).strip()
        if not uid or uid in seen:
            raise ValueError(
                "Use unique anonymous unit IDs; repeated units are not supported."
            )
        seen.add(uid)
        values = {}
        for key in units:
            v = row[key]
            if isinstance(v, bool):
                raise ValueError("Boolean measurements are invalid.")
            if str(v).strip() == "":
                values[key] = None
                continue
            v = float(v)
            if not math.isfinite(v) or abs(v) > 1e12:
                raise ValueError(
                    "Measurements must be finite; only blanks are missing."
                )
            values[key] = v
        parsed.append((uid, values))
    parsed.sort(key=lambda r: r[0])
    rng = np.random.default_rng(seed)
    results, warnings = (
        [],
        [{"kind": "agreement_assumptions_and_interpretation_require_review"}],
    )
    for pair in pairs:
        a, b = pair["reference"], pair["comparison"]
        values = np.array(
            [[r[a], r[b]] for _, r in parsed if r[a] is not None and r[b] is not None],
            dtype=float,
        )
        n = len(values)
        result = {
            "id": pair["id"],
            "label": pair["label"],
            "unit": units[a],
            "total": len(rows),
            "complete_pairs": n,
            "missing_pairs": len(rows) - n,
            **dict.fromkeys(METRICS),
            **dict.fromkeys(m + "_ci" for m in METRICS),
            "limits_of_agreement": None,
            "larger": 0,
            "smaller": 0,
            "equal": 0,
        }
        if n:
            d = values[:, 1] - values[:, 0]
            result.update(
                larger=int(np.sum(d > 0)),
                smaller=int(np.sum(d < 0)),
                equal=int(np.sum(d == 0)),
            )
        if n >= 3:
            result.update(estimates(values, loa))
            if loa:
                result["limits_of_agreement"] = [
                    result["loa_lower"],
                    result["loa_upper"],
                ]
            draws = {m: [] for m in METRICS}
            for _ in range(iterations):
                estimate = estimates(values[rng.integers(0, n, n)], loa)
                for m, value in estimate.items():
                    if value is not None and math.isfinite(value):
                        draws[m].append(value)
            result["undefined_bootstrap_samples"] = {
                m: iterations - len(v) for m, v in draws.items()
            }
            for m, values_m in draws.items():
                if result[m] is not None and len(values_m) >= 0.95 * iterations:
                    result[m + "_ci"] = np.quantile(
                        values_m, [(1 - confidence) / 2, (1 + confidence) / 2]
                    ).tolist()
                elif result[m] is not None:
                    warnings.append(
                        {
                            "kind": "unstable_bootstrap_interval",
                            "pair_id": pair["id"],
                            "metric": m,
                        }
                    )
        else:
            warnings.append(
                {"kind": "insufficient_complete_pairs", "pair_id": pair["id"]}
            )
        if n < 20:
            warnings.append(
                {"kind": "small_sample_exploratory_intervals", "pair_id": pair["id"]}
            )
        if n != len(rows):
            warnings.append(
                {"kind": "pairwise_missingness_requires_review", "pair_id": pair["id"]}
            )
        if not loa:
            warnings.append(
                {
                    "kind": "limits_of_agreement_assumptions_unconfirmed",
                    "pair_id": pair["id"],
                }
            )
        if result["icc_agreement"] is None or result["icc_consistency"] is None:
            warnings.append({"kind": "icc_not_estimable", "pair_id": pair["id"]})
        results.append(result)
    return {
        "recipe_version": "1",
        "recipe": recipe,
        "numpy_version": np.__version__,
        "results": results,
        "warnings": warnings,
        "difference_direction": "comparison minus reference",
        "limits_coverage": 0.95,
        "icc_definitions": {
            "icc_agreement": "ICC(A,1): absolute agreement",
            "icc_consistency": "ICC(C,1): consistency",
        },
        "interval_method": "Paired-row percentile bootstrap; exploratory; no multiplicity adjustment",
        "scope": "Independent units and two measurements per pair. Single-measurement two-way ICC. SEM is residual scatter, not bias or an accuracy bound. Limits assume normal differences and constant bias/variance. No clinical acceptance threshold or author approval. No measurement rows or unit IDs emitted.",
    }


def agreement_value(calculation, selector):
    import json
    from pathlib import Path

    if (
        set(selector) != {"kind", "pair_id", "field"}
        or selector["kind"] != "agreement"
        or selector["field"] not in FIELDS
    ):
        raise ValueError(
            "Select an agreement pair and a supported scalar or interval field."
        )
    output = json.loads(Path(calculation["output"]["path"]).read_text(encoding="utf-8"))
    rows = [r for r in output["results"] if r["id"] == selector["pair_id"]]
    if len(rows) != 1:
        raise ValueError("Select exactly one agreement pair.")
    row, field = rows[0], selector["field"]
    value = row[field]
    values = value if isinstance(value, list) else [value]
    if (isinstance(value, list) and len(value) != 2) or any(
        type(v) not in {int, float} or not math.isfinite(v) for v in values
    ):
        raise ValueError("Agreement value is not estimable.")
    if isinstance(value, list) and value[0] > value[1]:
        raise ValueError("Interval bounds are reversed.")
    return value, (
        "unitless"
        if field.startswith("icc_")
        else calculation["recipe"]["sampling_unit"]
        if field in COUNTS
        else row["unit"]
    )
