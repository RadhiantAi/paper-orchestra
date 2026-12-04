from copy import deepcopy
import json
import zipfile
import pytest
from utils.project_store import (
    create_project,
    load_project,
    update_project,
    file_receipt,
)
from utils.project_sources import index_sources
from utils.evidence_readiness import CATEGORIES, save_readiness, audit_readiness
from utils.cohort_flow import save_flow, audit_flows
from utils.strict_trial import enable_strict_trial
from utils.source_structure import allocate_source
from utils.trial_evaluation import freeze_protocol, validate_protocol
from utils.project_recovery import backup_project, restore_project


def primary(tmp_path, strict=False):
    w = tmp_path / "project"
    create_project(w)
    if strict:
        enable_strict_trial(w, "Fixture", "Synthetic blinded trial")
    source = tmp_path / "primary.txt"
    source.write_text(
        "Synthetic protocol: 12 models produced, one failed print excluded, 11 models analysed. Measurements in mm. No participant identifiers."
    )
    if strict:
        allocate_source(w, source, "trial_input", "Fixture", "Primary source")
    index_sources(w, [source])
    s = load_project(w)["sources"][0]
    evidence = [
        {
            "source_id": s["id"],
            "source_sha256": s["sha256"],
            "locator": s["blocks"][0]["locator"],
            "quote": s["blocks"][0]["text"],
        }
    ]
    return w, source, evidence


def checklist(w, evidence):
    for cid in CATEGORIES:
        save_readiness(
            w,
            {
                "id": cid,
                "status": "available"
                if cid in {"methods", "units", "cohort"}
                else "not_applicable",
                "reason": "Synthetic fixture assessment",
                "reviewer": "Fixture",
                "evidence": evidence if cid in {"methods", "units", "cohort"} else [],
            },
        )


def protocol():
    return {
        "question": "Synthetic",
        "analysis_plan": "Describe",
        "success_criteria": "Exact counts",
        "exposure_statement": "Primary fixture only",
        "recipes": [],
    }


def flow(evidence):
    return {
        "id": "models",
        "unit": "models",
        "definition": "Printed objects, not participants or pairs",
        "reviewer": "Fixture",
        "reason": "Source mapped",
        "stages": [
            {"id": "produced", "label": "Produced", "count": 12, "evidence": evidence},
            {
                "id": "analysed",
                "label": "Analysed",
                "count": 11,
                "evidence": evidence,
                "exclusions": [
                    {"count": 1, "reason": "Failed print", "evidence": evidence}
                ],
            },
        ],
    }


def test_readiness_is_mandatory_and_declared_gaps_never_become_complete(tmp_path):
    w, source, evidence = primary(tmp_path, strict=True)
    reference = tmp_path / "withheld.txt"
    reference.write_text("SECRET_REFERENCE_SENTINEL")
    allocate_source(w, reference, "withheld_reference", "Fixture", "Holdout")
    assert audit_readiness(load_project(w))["status"] == "blocked"
    with pytest.raises(ValueError, match="every source category"):
        freeze_protocol(
            w, protocol(), "Fixture", "Missing assessment", allow_incomplete=True
        )
    checklist(w, evidence)
    assert audit_readiness(load_project(w))["status"] == "complete"
    save_readiness(
        w,
        {
            "id": "figures",
            "status": "withheld",
            "reason": "Only in the held-out comparator",
            "reviewer": "Fixture",
        },
    )
    with pytest.raises(ValueError, match="incomplete"):
        freeze_protocol(w, protocol(), "Fixture", "No consent to gaps")
    freeze_protocol(
        w, protocol(), "Fixture", "Limited reconstruction", allow_incomplete=True
    )
    data = load_project(w)
    assert data["trial_protocol"]["evidence_readiness"]["status"] == "incomplete"
    assert not data["trial_protocol"]["evidence_readiness"]["author_approval"]
    with pytest.raises(ValueError, match="frozen"):
        checklist(w, evidence)
    archive = tmp_path / "backup.zip"
    backup_project(w, archive)
    with zipfile.ZipFile(archive) as z:
        assert b"SECRET_REFERENCE_SENTINEL" not in b"".join(
            z.read(n) for n in z.namelist()
        )
    restored = tmp_path / "restored"
    restore_project(archive, restored)
    validate_protocol(load_project(restored))
    assert audit_readiness(load_project(restored))["status"] == "incomplete"
    changed = deepcopy(data)
    changed["evidence_readiness"][0]["reason"] = "Changed assessment"
    with pytest.raises(ValueError, match="completeness decisions changed"):
        validate_protocol(changed)


def test_readiness_rejects_stale_and_withheld_evidence(tmp_path):
    w, source, evidence = primary(tmp_path, strict=True)
    checklist(w, evidence)
    changed = deepcopy(evidence)
    changed[0]["source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="current admitted"):
        save_readiness(
            w,
            {
                "id": "methods",
                "status": "available",
                "reviewer": "Fixture",
                "reason": "Wrong bytes",
                "evidence": changed,
            },
        )
    with pytest.raises(ValueError, match="withheld evidence"):
        save_readiness(
            w,
            {
                "id": "methods",
                "status": "withheld",
                "reviewer": "Fixture",
                "reason": "Leak",
                "evidence": evidence,
            },
        )
    data = load_project(w)
    data["source_allocations"][0]["role"] = "withheld_reference"
    assert audit_readiness(data)["status"] == "blocked"
    source.write_text("Changed bytes")
    assert audit_readiness(load_project(w))["status"] == "blocked"


def test_source_citation_cannot_smuggle_a_withheld_file_into_recovery(tmp_path):
    w, _, evidence = primary(tmp_path, strict=True)
    withheld = tmp_path / "holdout.txt"
    withheld.write_text("WITHHELD_RECOVERY_SENTINEL")
    allocate_source(w, withheld, "withheld_reference", "Fixture", "Holdout")
    bad = deepcopy(evidence)
    bad[0].update(file_receipt(withheld))
    with pytest.raises(ValueError, match="current admitted"):
        save_readiness(
            w,
            {
                "id": "methods",
                "status": "available",
                "reviewer": "Fixture",
                "reason": "Attempt",
                "evidence": bad,
            },
        )
    with pytest.raises(ValueError, match="current admitted"):
        save_flow(w, flow(bad))
    from utils.manuscript_consistency import save_claim

    with pytest.raises(ValueError, match="citation fields"):
        save_claim(
            w,
            {
                "id": "hidden",
                "kind": "outcome",
                "quote": "Measured",
                "classification": "measured",
                "evidence": bad,
            },
        )
    with pytest.raises(ValueError, match="file receipts"):
        save_claim(
            w,
            {
                "id": "hidden",
                "kind": "universal_direction",
                "quote": "All values were larger.",
                "calculation_id": "unknown",
                "pair_id": "unknown",
                "direction": "larger",
                "extra": file_receipt(withheld),
            },
        )
    archive = tmp_path / "no-leak.zip"
    backup_project(w, archive)
    with zipfile.ZipFile(archive) as z:
        assert b"WITHHELD_RECOVERY_SENTINEL" not in b"".join(
            z.read(n) for n in z.namelist()
        )


def test_cohort_exclusions_reconcile_and_missing_reason_is_rejected(tmp_path):
    w, source, evidence = primary(tmp_path)
    row = flow(evidence)
    save_flow(w, row)
    assert audit_flows(load_project(w))["status"] == "checked"
    bad = deepcopy(row)
    bad["stages"][1]["exclusions"] = []
    save_flow(w, bad)
    assert audit_flows(load_project(w))["findings"][0]["kind"] == "flow_count_mismatch"
    bad = deepcopy(row)
    bad["stages"][1]["exclusions"][0]["reason"] = ""
    with pytest.raises(ValueError):
        save_flow(w, bad)
    save_flow(w, row)
    source.write_text("Changed evidence")
    assert audit_flows(load_project(w))["status"] == "failed"


def test_readiness_cli_returns_failure_without_printing_source_text(tmp_path, capsys):
    from research_project_cli import main

    w, _, _ = primary(tmp_path)
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "--workspace",
                str(w),
                "readiness-check",
                "--output",
                str(tmp_path / "check.json"),
            ]
        )
    assert exc.value.code == 1
    assert "models produced" not in capsys.readouterr().out


def test_invalid_flow_blocks_pack(tmp_path, monkeypatch):
    from tests.test_project_workflow import pack_fixture
    from utils.project_pack import prepare_pack

    w, _, evidence = primary(tmp_path)
    spec = pack_fixture(w, tmp_path, monkeypatch)
    row = flow(evidence)
    row["stages"][1]["count"] = 12
    save_flow(w, row)
    report = prepare_pack(w, spec, tmp_path / "pack")
    assert any(r["kind"] == "flow_count_mismatch" for r in report["problems"])
