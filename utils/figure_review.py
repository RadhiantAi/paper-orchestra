"""Human figure correspondence and rendered PDF review, bound to exact files."""

from pathlib import Path
from copy import deepcopy
from utils.project_store import update_project, require_text, file_receipt, current_file
from utils.project_figures import figure_identity
from utils.literature_sources import utc_now

RELATIONS = (
    "same_panels",
    "renumbered",
    "rearranged",
    "reduced",
    "expanded",
    "alternative",
)


def inventory(data):
    return data.get("figures") or data.get("trial_figure_inventory", [])


def save_crosswalk(
    workspace,
    figure_id,
    source_id,
    locator,
    reference_label,
    panel_mapping,
    relation,
    reviewer,
    reason,
):
    require_text(
        locals(),
        "figure_id",
        "source_id",
        "locator",
        "reference_label",
        "panel_mapping",
        "reviewer",
        "reason",
    )
    if relation not in RELATIONS:
        raise ValueError("Choose a documented figure relation.")

    def apply(data):
        fig = next(f for f in inventory(data) if f["id"] == figure_id)
        source = next(s for s in data["sources"] if s["id"] == source_id)
        if not current_file(source) or not any(
            im["locator"] == locator for im in source.get("images", [])
        ):
            raise ValueError("Select a current indexed reference image location.")
        if any(not current_file(p["display"]) for p in fig["panels"]):
            raise ValueError("Candidate figure changed.")
        data.setdefault("figure_crosswalks", []).append(
            {
                "figure_id": figure_id,
                "figure_identity": figure_identity(fig),
                "reference": file_receipt(source["path"]),
                "locator": locator,
                "reference_label": reference_label,
                "panel_mapping": panel_mapping,
                "relation": relation,
                "reviewer": reviewer,
                "reason": reason,
                "at": utc_now(),
                "clinical_approval": False,
            }
        )

    return update_project(workspace, apply)


def crosswalk_rows(data):
    figures = {f["id"]: f for f in inventory(data)}
    rows = []
    for row in data.get("figure_crosswalks", []):
        f = figures.get(row["figure_id"])
        valid = (
            f
            and figure_identity(f) == row["figure_identity"]
            and current_file(row["reference"])
            and all(current_file(p["display"]) for p in f["panels"])
        )
        rows.append({**row, "status": "human_correspondence" if valid else "stale"})
    return rows


def record_pdf_review(
    workspace, directory, figure_id, panel, document, location, reviewer, reason
):
    from utils.figure_presence import image_occurrences

    require_text(
        locals(), "figure_id", "panel", "document", "location", "reviewer", "reason"
    )
    directory = Path(directory).resolve()
    pdf = (directory / document).resolve()
    if (
        Path(document).is_absolute()
        or not pdf.is_relative_to(directory)
        or pdf.suffix.lower() != ".pdf"
    ):
        raise ValueError("Choose a PDF inside the pack folder.")
    word = pdf.with_suffix(".docx")
    if not word.is_file() or not pdf.is_file():
        raise ValueError("Both Word and rendered PDF files are required.")
    from utils.strict_trial import admit_file

    # Enforce the same pre-read gate as the pack builder in a blinded project.
    admit_file(workspace, word)
    admit_file(workspace, pdf)
    receipts = {"pdf": file_receipt(pdf), "word": file_receipt(word)}
    if location not in {loc for _, loc in image_occurrences(pdf)}:
        raise ValueError("Choose a rendered page containing an image.")

    def apply(data):
        fig = next(f for f in inventory(data) if f["id"] == figure_id)
        p = next(p for p in fig["panels"] if p["label"] == panel)
        if not all(current_file(r) for r in [*receipts.values(), p["display"]]):
            raise ValueError("Review files changed.")
        data.setdefault("pdf_figure_reviews", []).append(
            {
                "figure_id": figure_id,
                "panel": panel,
                "figure_identity": figure_identity(fig),
                "display": deepcopy(p["display"]),
                "document": document.replace("\\", "/"),
                "location": location,
                **receipts,
                "reviewer": reviewer,
                "reason": reason,
                "at": utc_now(),
                "method": "manual_visual",
                "exact_identity": False,
                "clinical_approval": False,
            }
        )

    return update_project(workspace, apply)


def valid_pdf_review(row, figure, panel, pdf):
    return (
        row.get("method") == "manual_visual"
        and row.get("reviewer")
        and row.get("reason")
        and row.get("figure_id") == figure["id"]
        and row.get("panel") == panel["label"]
        and row.get("figure_identity") == figure_identity(figure)
        and row.get("pdf", {}).get("sha256") == file_receipt(pdf)["sha256"]
        and row.get("word", {}).get("sha256")
        == file_receipt(Path(pdf).with_suffix(".docx"))["sha256"]
        and all(
            current_file(r)
            for r in (row["pdf"], row["word"], row.get("display", {}), panel["display"])
        )
    )
