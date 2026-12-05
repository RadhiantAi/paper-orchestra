"""Synthetic regressions for post-unblinding review, figures and large recovery."""

import io
import json
import pytest
from PIL import Image
from docx import Document
import pymupdf as fitz

from utils.project_store import (
    create_project,
    load_project,
    update_project,
    file_receipt,
)
from utils.trial_evaluation import freeze_candidate, unblind
from utils.trial_reconciliation import (
    start_reconciliation,
    save_reconciliation,
    reconciliation_rows,
)
from utils.figure_review import record_pdf_review, save_crosswalk, crosswalk_rows
from utils.figure_presence import check_placements
from utils.manuscript_consistency import markers, markers_compatible
from utils.project_recovery import backup_project, restore_project
from utils.recovery_crypto import (
    encrypt_archive,
    encrypt_stream,
    decrypt_stream,
    STREAM_MAGIC,
)
from utils.run_control import digest
from tests.test_trial_evaluation import packed

PASSWORD = "Synthetic regression passphrase 2026"


def reconciled(tmp_path, monkeypatch):
    w, _, ref, pack = packed(tmp_path, monkeypatch)
    update_project(
        w,
        lambda d: d["queries"].append(
            {
                "id": "q1",
                "owner": "Author",
                "question": "Confirm value",
                "target": "manuscript",
                "quote": "12.4 mm",
                "conditions": [],
                "evidence": [],
            }
        ),
    )
    from utils.project_pack import record_visual_review, prepare_pack

    spec = json.loads((pack / "pack_spec.json").read_text())
    pack = w / "pack-with-query"
    prepare_pack(w, spec, pack)
    record_visual_review(w, pack, "Fixture", "Reviewed synthetic query anchor")
    freeze_candidate(w, pack, "Fixture", "Synthetic seal")
    with pytest.raises(ValueError, match="unblind"):
        start_reconciliation(w, tmp_path / "early", "Fixture", "Too early")
    unblind(w, [digest(ref)], "Fixture", "Reveal after seal")
    before = (w / "project.json").read_bytes()
    dest = tmp_path / "revision"
    start_reconciliation(w, dest, "Fixture", "Separate evidence review")
    assert (w / "project.json").read_bytes() == before
    assert (
        digest(dest / "revision-draft.docx")
        == load_project(w)["trial_freeze"]["manuscript"]["sha256"]
    )
    return w, dest, ref


def test_reconciliation_never_closes_query_or_changes_seal(tmp_path, monkeypatch):
    w, dest, ref = reconciled(tmp_path, monkeypatch)
    source = next(
        s for s in load_project(dest)["sources"] if s["sha256"] == digest(ref)
    )
    row = {
        "category": "query",
        "query_id": "q1",
        "finding": "Published value differs",
        "remaining_check": "Author must confirm current value",
        "reviewer": "Fixture",
        "reason": "Exact reference",
        "evidence": [
            {
                "source_id": source["id"],
                "source_sha256": source["sha256"],
                "locator": source["blocks"][0]["locator"],
                "quote": "12.5 mm",
            }
        ],
    }
    with pytest.raises(ValueError, match="exact"):
        save_reconciliation(
            dest, {**row, "evidence": [{**row["evidence"][0], "quote": "Invented"}]}
        )
    with pytest.raises(ValueError, match="citation fields"):
        save_reconciliation(
            dest,
            {
                **row,
                "evidence": [{**row["evidence"][0], "path": "unexpected private path"}],
            },
        )
    save_reconciliation(dest, row)
    status = reconciliation_rows(load_project(dest))[0]
    assert status["evidence_status"] == "historical_statement"
    assert status["current_author_decision"] == "open"
    with pytest.raises(ValueError, match="new"):
        start_reconciliation(w, dest, "Fixture", "Do not overwrite")
    ref.write_text("Changed historical reference")
    assert reconciliation_rows(load_project(dest))[0]["evidence_status"] == "stale"


def figure_fixture(tmp_path):
    w = tmp_path / "project"
    create_project(w)
    image = tmp_path / "source.png"
    Image.new("RGB", (40, 30), "red").save(image)
    doc = Document()
    doc.add_picture(str(image))
    doc.save(tmp_path / "Manuscript.docx")
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_image(fitz.Rect(10, 10, 50, 40), filename=str(image))
    pdf.save(tmp_path / "Manuscript.pdf")
    pdf.close()
    f = {
        "id": "F1",
        "caption": "Red dashed arrows",
        "panels": [
            {
                "label": "a",
                "display": file_receipt(image),
                "original": file_receipt(image),
                "source_label": "Arrows",
                "source_id": "s",
                "source_locator": "p1",
            }
        ],
    }
    update_project(w, lambda d: d.update(figures=[f]))
    mapping = [
        {
            "figure_id": "F1",
            "panel": "a",
            "document": "Manuscript.docx",
            "location": "body:paragraph:1",
        }
    ]
    return w, f, mapping


def test_manual_pdf_review_is_separate_and_reopens_on_changes(tmp_path):
    w, f, mappings = figure_fixture(tmp_path)
    assert check_placements(tmp_path, [f], mappings)["pending"]
    with pytest.raises(ValueError, match="containing"):
        record_pdf_review(
            w, tmp_path, "F1", "a", "Manuscript.pdf", "page:99", "Fixture", "Check"
        )
    record_pdf_review(
        w,
        tmp_path,
        "F1",
        "a",
        "Manuscript.pdf",
        "page:1",
        "Fixture",
        "Compared all three views",
    )
    reviews = load_project(w)["pdf_figure_reviews"]
    report = check_placements(tmp_path, [f], mappings, reviews)
    assert not report["pending"] and not report["problems"]
    assert not report["manually_reviewed"][0]["exact_identity"]
    assert not reviews[0]["clinical_approval"]
    (tmp_path / "Manuscript.pdf").write_bytes(b"changed render")
    assert check_placements(tmp_path, [f], mappings, reviews)["pending"]


def test_pdf_review_checks_strict_admission_before_reading(tmp_path, monkeypatch):
    from utils.strict_trial import enable_strict_trial

    w, _, _ = figure_fixture(tmp_path)
    update_project(w, lambda d: d.update(figures=[]))
    enable_strict_trial(w, "Fixture", "Synthetic strict admission test")

    def forbidden_read(path):
        raise AssertionError("Unallocated document must not be opened")

    monkeypatch.setattr("utils.figure_presence.image_occurrences", forbidden_read)
    with pytest.raises(ValueError, match="allocation"):
        record_pdf_review(
            w,
            tmp_path,
            "F1",
            "a",
            "Manuscript.pdf",
            "page:1",
            "Fixture",
            "Cannot bypass admission",
        )


def test_failed_backup_publish_preserves_existing_destination(tmp_path, monkeypatch):
    import utils.project_recovery as recovery

    w = tmp_path / "project"
    create_project(w)
    destination = tmp_path / "archive.porx"

    def competing_link(source, target):
        target.write_bytes(b"Competing original")
        raise FileExistsError("Destination appeared during export")

    monkeypatch.setattr(recovery.os, "link", competing_link)
    with pytest.raises(FileExistsError):
        backup_project(w, destination, password=PASSWORD)
    assert destination.read_bytes() == b"Competing original"
    assert not list(tmp_path.glob(".backup-*"))


def test_figure_crosswalk_preserves_panel_change_and_detects_staleness(tmp_path):
    from utils.project_sources import index_sources

    w, _, _ = figure_fixture(tmp_path)
    index_sources(w, [tmp_path / "Manuscript.docx"])
    s = load_project(w)["sources"][0]
    save_crosswalk(
        w,
        "F1",
        s["id"],
        s["images"][0]["locator"],
        "Figure 8",
        "Old a -> new b; new a added",
        "expanded",
        "Fixture",
        "Visual comparison",
    )
    assert crosswalk_rows(load_project(w))[0]["status"] == "human_correspondence"
    assert not crosswalk_rows(load_project(w))[0]["clinical_approval"]
    update_project(w, lambda d: d["figures"][0].update(caption="Changed legend"))
    assert crosswalk_rows(load_project(w))[0]["status"] == "stale"


def test_marker_modifiers_generic_labels_and_real_conflicts():
    assert markers("Lettered panels without directional arrows") == []
    assert markers("No red arrows; blue arrows are present") == ["blue arrow"]
    assert markers("Red arrows are absent") == []
    assert markers("No changes to the red arrows") == ["red arrow"]
    assert markers("Red dashed arrows and BLUE dotted arrows") == [
        "blue dotted arrow",
        "red dashed arrow",
    ]
    assert markers_compatible(markers("red dashed arrows"), markers("arrows"))
    assert markers_compatible(markers("red dashed arrows"), markers("red arrows"))
    assert not markers_compatible(
        markers("red dashed arrows"), markers("red dotted arrows")
    )
    assert not markers_compatible(markers("red arrows"), markers("blue arrows"))
    assert not markers_compatible(markers("arrows"), markers("circles"))


def test_legacy_and_stream_crypto_and_tamper(tmp_path):
    payload = b"synthetic recovery" * 10000
    output = io.BytesIO()
    decrypt_stream(io.BytesIO(encrypt_archive(payload, PASSWORD)), output, PASSWORD)
    assert output.getvalue() == payload
    encoded = io.BytesIO()
    encrypt_stream(io.BytesIO(payload), encoded, PASSWORD)
    blob = encoded.getvalue()
    assert blob.startswith(STREAM_MAGIC)
    for bad in [
        blob[:-1],
        blob + b"extra",
        blob[:30] + bytes([blob[30] ^ 1]) + blob[31:],
        blob[:-30] + bytes([blob[-30] ^ 1]) + blob[-29:],
    ]:
        output = io.BytesIO()
        with pytest.raises(ValueError):
            decrypt_stream(io.BytesIO(bad), output, PASSWORD)
        assert output.getvalue() == b""


def test_large_encrypted_recovery_and_legacy_archive(tmp_path):
    w = tmp_path / "large"
    create_project(w)
    large = w / "large-synthetic.bin"
    with large.open("wb") as stream:
        for _ in range(130):
            stream.write(b"synthetic only\0" * 75000)
    archive = tmp_path / "large.porx"
    backup_project(w, archive, password=PASSWORD)
    restored = tmp_path / "restored"
    restore_project(archive, restored, PASSWORD)
    assert digest(large) == digest(restored / large.name)
    # A real v1 recovery ZIP remains restorable, not only its crypto primitive.
    small = tmp_path / "small"
    create_project(small)
    oldzip = tmp_path / "old.zip"
    backup_project(small, oldzip)
    old = tmp_path / "old.porx"
    old.write_bytes(encrypt_archive(oldzip.read_bytes(), PASSWORD))
    restore_project(old, tmp_path / "legacy-restored", PASSWORD)
    assert load_project(tmp_path / "legacy-restored")["schema"] == 1
