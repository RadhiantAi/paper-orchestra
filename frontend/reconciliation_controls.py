"""Evidence beside author questions, with explicit historical/current separation."""

import streamlit as st
from utils.trial_reconciliation import (
    CATEGORIES,
    reconciliation_rows,
    save_reconciliation,
)


def reconciliation_controls(workspace, data):
    if not data.get("reconciliation_origin"):
        return
    from frontend.project_review import action

    st.subheader("Post-unblinding reconciliation")
    st.caption(
        "Historical statements do not confirm current declarations. Record current author decisions in Author questions. The sealed trial remains unchanged."
    )
    st.write("Separate revision draft: " + data["revision_draft"]["path"])
    for row in reconciliation_rows(data):
        with st.expander(row["category"] + ": " + row["finding"]):
            st.write("Evidence: " + row["evidence_status"])
            st.write("Current author decision: " + row["current_author_decision"])
            st.write("Still needs checking: " + row["remaining_check"])
            st.write(row["evidence"])
    category = st.selectbox("Reconciliation category", CATEGORIES)
    queries = {q["id"]: q for q in data["queries"]}
    if category == "query" and not queries:
        st.info("No author queries. Select a source completeness category.")
        return
    qid = (
        st.selectbox("Question answered historically", list(queries))
        if category == "query"
        else ""
    )
    if qid:
        st.write(queries[qid]["question"])
        st.caption("Candidate passage")
        st.text(queries[qid]["quote"])
    refs = {r["sha256"] for r in data["reconciliation_origin"]["references"]}
    sources = {
        s["id"]: s for s in data["sources"] if s.get("blocks") and s["sha256"] in refs
    }
    if not sources:
        st.info("No readable reference passages available.")
        return
    sid = st.selectbox(
        "Recovered reference",
        list(sources),
        format_func=lambda k: sources[k].get("display_name", k),
    )
    source = sources[sid]
    n = st.selectbox(
        "Recovered passage location",
        range(len(source["blocks"])),
        format_func=lambda n: source["blocks"][n]["locator"],
    )
    block = source["blocks"][n]
    st.text(block["text"])
    quote = st.text_area("Exact recovered evidence quotation")
    finding = st.text_area("Historical answer or source completeness difference")
    remaining = st.text_area("What still needs current confirmation")
    who = st.text_input("Reconciliation reviewer")
    why = st.text_input("Reconciliation reason")
    if st.button("Record historical evidence without closing the question"):
        action(
            lambda: save_reconciliation(
                workspace,
                {
                    "category": category,
                    "query_id": qid,
                    "finding": finding,
                    "remaining_check": remaining,
                    "reviewer": who,
                    "reason": why,
                    "evidence": [
                        {
                            "source_id": sid,
                            "source_sha256": source["sha256"],
                            "locator": block["locator"],
                            "quote": quote,
                        }
                    ],
                },
            )
        )
