"""Local source completeness, cohort flow and quantitative claim review forms."""

import streamlit as st
from utils.evidence_readiness import (
    CATEGORIES,
    STATES,
    audit_readiness,
    save_readiness,
    admitted_evidence,
)
from utils.cohort_flow import audit_flows, save_flow


def parse_agreement_definitions(unit_lines, pair_lines):
    units = [line.split(",") for line in unit_lines.splitlines() if line.strip()]
    pairs = [line.split(",") for line in pair_lines.splitlines() if line.strip()]
    if (
        any(len(p) != 2 for p in units)
        or len({p[0].strip() for p in units}) != len(units)
        or any(len(p) != 4 for p in pairs)
    ):
        raise ValueError(
            "Use unique column,unit lines and id,label,reference,comparison pair lines."
        )
    return {
        "units": {k.strip(): v.strip() for k, v in units},
        "pairs": [
            dict(
                zip(["id", "label", "reference", "comparison"], [x.strip() for x in p])
            )
            for p in pairs
        ],
    }


def evidence_picker(data, key):
    from frontend.project_review import source_label

    eligible = []
    for source in data["sources"]:
        for block in source.get("blocks", []):
            row = {
                "source_id": source["id"],
                "source_sha256": source["sha256"],
                "locator": block["locator"],
                "quote": block["text"],
            }
            if admitted_evidence(data, [row]):
                eligible.append((source_label(source) + ": " + block["locator"], row))
    if not eligible:
        st.caption("Index an admitted source with readable passages first.")
        return []
    choice = st.selectbox(
        "Supporting source passage",
        range(len(eligible)),
        format_func=lambda i: eligible[i][0],
        key=key + "_source",
    )
    label, row = eligible[choice]
    quote = st.text_area(
        "Exact supporting text",
        row["quote"],
        key=key + "_quote_" + row["source_id"] + row["locator"],
    )
    return [{**row, "quote": quote}]


def readiness_controls(workspace, data):
    from frontend.project_review import action

    with st.expander("Check source completeness before freezing"):
        report = audit_readiness(data)
        st.write("Source readiness: " + report["status"])
        st.dataframe(
            [
                {
                    "Category": label,
                    "Status": next(
                        (r["status"] for r in report["items"] if r["id"] == cid),
                        "unassessed",
                    ),
                }
                for cid, label in CATEGORIES.items()
            ],
            hide_index=True,
        )
        if report["gaps"]:
            st.write(report["gaps"])
        if data.get("trial_protocol"):
            st.caption(
                "The source decisions are frozen. Revisions require a new project."
            )
            return
        category = st.selectbox(
            "Source category", list(CATEGORIES), format_func=CATEGORIES.get
        )
        current = next((r for r in report["items"] if r["id"] == category), {})
        status = st.selectbox(
            "Source availability",
            STATES,
            index=STATES.index(current.get("status", "missing")),
            key="readiness_status_" + category,
        )
        evidence = (
            evidence_picker(data, "readiness_" + category)
            if status == "available"
            else []
        )
        reason = st.text_area(
            "Why this source is sufficient, missing, withheld or inapplicable",
            current.get("reason", ""),
            key="readiness_reason_" + category,
        )
        reviewer = st.text_input(
            "Source completeness reviewer", key="readiness_reviewer"
        )
        if st.button("Save source completeness decision"):
            action(
                lambda: save_readiness(
                    workspace,
                    {
                        "id": category,
                        "status": status,
                        "reason": reason,
                        "reviewer": reviewer,
                        "evidence": evidence,
                    },
                )
            )


def flow_controls(workspace, data):
    from frontend.project_review import action

    with st.expander("Reconcile participants, models and measurements"):
        st.caption(
            "Create a separate flow for each unit. Each stage equals the previous count minus its recorded exclusions. Do not combine participants and measurement pairs."
        )
        st.write(audit_flows(data))
        if data.get("trial_freeze"):
            return
        fid = st.text_input("Cohort flow ID", "model-flow")
        old = next((r for r in data.get("cohort_flows", []) if r["id"] == fid), {})
        unit = st.text_input(
            "Flow counting unit", old.get("unit", "models"), key="flow_unit_" + fid
        )
        definition = st.text_input(
            "What this flow counts",
            old.get("definition", ""),
            key="flow_definition_" + fid,
        )
        n = st.number_input(
            "Number of flow stages",
            2,
            20,
            len(old.get("stages", [])) or 3,
            key="flow_n_" + fid,
        )
        stages = []
        for i in range(n):
            prior = old.get("stages", [])[i] if i < len(old.get("stages", [])) else {}
            key = f"flow_{fid}_{i}"
            label = st.text_input(
                f"Stage {i + 1} name",
                prior.get(
                    "label", ["Selected", "Produced", "Analysed"][i] if i < 3 else ""
                ),
                key=key + "_label",
            )
            count = st.number_input(
                f"Stage {i + 1} count",
                0,
                10**8,
                prior.get("count", 0),
                key=key + "_count",
            )
            with st.expander(f"Evidence and exclusions for stage {i + 1}"):
                evidence = evidence_picker(data, key)
                exclusions = []
                if i:
                    ne = st.number_input(
                        "Number of exclusion reasons",
                        0,
                        20,
                        len(prior.get("exclusions", [])),
                        key=key + "_ex_n",
                    )
                    for j in range(ne):
                        ex = (
                            prior.get("exclusions", [])[j]
                            if j < len(prior.get("exclusions", []))
                            else {}
                        )
                        count_ex = st.number_input(
                            "Excluded count",
                            1,
                            10**8,
                            ex.get("count", 1),
                            key=key + f"_ex_{j}_count",
                        )
                        reason_ex = st.text_input(
                            "Exclusion reason",
                            ex.get("reason", ""),
                            key=key + f"_ex_{j}_reason",
                        )
                        proof = evidence_picker(data, key + f"_ex_{j}")
                        exclusions.append(
                            {"count": count_ex, "reason": reason_ex, "evidence": proof}
                        )
            stages.append(
                {
                    "id": prior.get("id", f"stage-{i + 1}"),
                    "label": label,
                    "count": count,
                    "evidence": evidence,
                    "exclusions": exclusions,
                }
            )
        record = {"id": fid, "unit": unit, "definition": definition, "stages": stages}
        calculations = [
            c
            for c in data["calculations"]
            if c.get("method") == "paired_continuous_agreement"
        ]
        if calculations and st.checkbox(
            "Link the final count to an agreement analysis", key="flow_link_" + fid
        ):
            cid = st.selectbox("Flow calculation", [c["id"] for c in calculations])
            calc = next(c for c in calculations if c["id"] == cid)
            pair = st.selectbox(
                "Flow measurement pair", [p["id"] for p in calc["recipe"]["pairs"]]
            )
            field = st.selectbox("Count to reconcile", ["total", "complete_pairs"])
            record["analysis_link"] = {
                "calculation_id": cid,
                "pair_id": pair,
                "field": field,
            }
        record["reviewer"] = st.text_input("Cohort flow reviewer")
        record["reason"] = st.text_area(
            "Cohort flow checks and remaining uncertainties"
        )
        if st.button("Save cohort flow"):
            action(lambda: save_flow(workspace, record))


def quantitative_controls(workspace, data):
    from frontend.project_review import action
    from utils.manuscript_consistency import save_claim

    with st.expander("Link quantitative statements to their evidence"):
        st.caption(
            "Quote one exact sentence or table cell. These mappings also check figure legends in the manuscript. Mapping the intended population and meaning remains your responsibility."
        )
        kind = st.selectbox(
            "Quantitative statement type",
            ["universal_direction", "metric_label", "cohort_count"],
        )
        row = {
            "id": st.text_input("Quantitative statement ID"),
            "kind": kind,
            "quote": st.text_area("Exact quantitative statement"),
        }
        if kind == "universal_direction":
            calculations = [
                c
                for c in data["calculations"]
                if c.get("method") == "paired_continuous_agreement"
            ]
            if not calculations:
                st.caption("Run a paired agreement analysis first.")
                return
            row["calculation_id"] = st.selectbox(
                "Statement calculation", [c["id"] for c in calculations]
            )
            calc = next(c for c in calculations if c["id"] == row["calculation_id"])
            row["pair_id"] = st.selectbox(
                "Statement measurement pair", [p["id"] for p in calc["recipe"]["pairs"]]
            )
            row["direction"] = st.selectbox(
                "Claimed direction (comparison relative to reference)",
                ["larger", "smaller", "equal"],
            )
        elif kind == "metric_label":
            from utils.quantitative_claims import METRIC_WORDS

            ids = [
                r["id"]
                for r in data.get("continuous_results", [])
                if r["selector"].get("kind") == "agreement"
            ]
            if not ids:
                st.caption("Register agreement results first.")
                return
            row["result_id"] = st.selectbox("Statement result", ids)
            row["metric"] = st.selectbox(
                "Metric named in the statement", list(METRIC_WORDS)
            )
        else:
            flows = data.get("cohort_flows", [])
            if not flows:
                st.caption("Record a cohort flow first.")
                return
            row["flow_id"] = st.selectbox("Statement flow", [r["id"] for r in flows])
            flow = next(r for r in flows if r["id"] == row["flow_id"])
            row["stage_id"] = st.selectbox(
                "Statement stage", [s["id"] for s in flow["stages"]]
            )
            row["count"] = st.number_input("Count in the statement", 0, 10**8, 0)
            row["unit"] = st.text_input("Counting unit in the statement", flow["unit"])
        if st.button("Save quantitative statement mapping"):
            action(lambda: save_claim(workspace, row))
