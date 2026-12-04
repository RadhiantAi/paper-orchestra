from streamlit.testing.v1 import AppTest
from utils.project_store import load_project
from tests.test_evidence_readiness import primary
from tests.test_agreement_workflow import calculation


def panel(w):
    return AppTest.from_string(
        "from frontend.project_review import render_project\nrender_project("
        + repr(str(w))
        + ")"
    ).run(timeout=30)


def test_checklist_interface_saves_source_bound_decision(tmp_path):
    w, _, _ = primary(tmp_path)
    app = panel(w)
    assert not app.exception
    next(x for x in app.selectbox if x.label == "Source availability").select(
        "available"
    ).run(timeout=30)
    next(
        x for x in app.text_input if x.label == "Source completeness reviewer"
    ).set_value("Fixture")
    next(x for x in app.text_area if x.label.startswith("Why this source")).set_value(
        "Synthetic methods passage checked"
    )
    next(
        x for x in app.button if x.label == "Save source completeness decision"
    ).click().run(timeout=30)
    assert not app.exception and not app.error
    row = load_project(w)["evidence_readiness"][0]
    assert row["id"] == "methods" and row["status"] == "available" and row["evidence"]


def test_agreement_interface_requires_assumptions_and_links_results(tmp_path):
    w, _, calc = calculation(tmp_path)
    app = panel(w)
    assert not app.exception
    next(x for x in app.selectbox if x.label == "Calculated field").select("bias").run(
        timeout=30
    )
    for label, value in [
        ("Continuous result ID", "bias"),
        ("Continuous result label", "Signed bias"),
        ("Continuous result scientific definition", "Comparison minus reference"),
    ]:
        next(x for x in app.text_input if x.label == label).set_value(value)
    next(
        x for x in app.button if x.label == "Register selected calculation value"
    ).click().run(timeout=30)
    assert not app.exception and not app.error
    row = load_project(w)["continuous_results"][0]
    assert row["value"] == 2 and row["selector"]["kind"] == "agreement"
    next(x for x in app.selectbox if x.label == "Analysis recipe").select(
        "paired_continuous_agreement"
    ).run(timeout=30)
    assert not app.exception
    assert (
        next(x for x in app.selectbox if x.label == "ICC model").value == "unconfirmed"
    )
    assert not next(
        x
        for x in app.checkbox
        if x.label.startswith("I have checked approximate normality")
    ).value
