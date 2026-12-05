"""Explicit figure correspondence and visual PDF review controls."""

import streamlit as st
from utils.figure_review import (
    inventory,
    crosswalk_rows,
    save_crosswalk,
    record_pdf_review,
    RELATIONS,
)


def figure_review_controls(workspace, data):
    from frontend.project_review import action

    figures = {f["id"]: f for f in inventory(data)}
    if not figures:
        return
    with st.expander("Figure versions and panel correspondence"):
        st.caption(
            "Record numbered figures and individual panel changes. Human correspondence does not establish pixel identity or clinical approval."
        )
        st.write(crosswalk_rows(data))
        sources = {s["id"]: s for s in data["sources"] if s.get("images")}
        if sources:
            fid = st.selectbox("Candidate figure to match", list(figures))
            sid = st.selectbox(
                "Reference image source",
                list(sources),
                format_func=lambda k: sources[k].get("display_name", k),
            )
            loc = st.selectbox(
                "Reference image location",
                sorted({im["locator"] for im in sources[sid]["images"]}),
            )
            if st.checkbox("Show candidate and reference images for comparison"):
                from utils.project_store import current_file

                left, right = st.columns(2)
                with left:
                    st.caption("Candidate display images")
                    for panel in figures[fid]["panels"]:
                        if current_file(panel["display"]):
                            st.image(panel["display"]["path"], caption=panel["label"])
                        else:
                            st.error("Candidate display image changed or disappeared.")
                with right:
                    st.caption("Reference images at the selected location")
                    if current_file(sources[sid]):
                        for im in sources[sid]["images"]:
                            if im["locator"] == loc and current_file(im):
                                st.image(im["path"], caption=loc)
                    else:
                        st.error("Reference changed. Reindex before comparison.")
            label = st.text_input("Published or revised figure number")
            mapping = st.text_area("Panel correspondence and omitted or added panels")
            relation = st.selectbox("Figure version relationship", RELATIONS)
            who = st.text_input("Figure correspondence reviewer")
            why = st.text_input("Figure correspondence evidence and limits")
            if st.button("Record figure correspondence"):
                action(
                    lambda: save_crosswalk(
                        workspace, fid, sid, loc, label, mapping, relation, who, why
                    )
                )
    with st.expander("Record visual PDF figure checks"):
        st.caption(
            "Compare the displayed original, Word placement and rendered PDF page. This records a visual check only. Changed files require another review."
        )
        folder = st.text_input("Pack folder for PDF figure review")
        fid = st.selectbox("Visually checked figure", list(figures))
        panel = st.selectbox(
            "Visually checked panel", [p["label"] for p in figures[fid]["panels"]]
        )
        document = st.text_input("Rendered PDF filename", "Manuscript.pdf")
        location = st.text_input("Rendered image page", "page:1")
        who = st.text_input("PDF figure reviewer")
        why = st.text_area("Visual checks performed and recompression differences")
        confirmed = st.checkbox("I compared the original, Word figure and PDF page")
        if st.button("Record file-bound PDF figure review", disabled=not confirmed):
            action(
                lambda: record_pdf_review(
                    workspace, folder, fid, panel, document, location, who, why
                )
            )
