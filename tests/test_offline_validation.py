import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import offline_validation as runner
from tools import validation_entrypoint as entrypoint


def make_checkout(root):
    for name in {*runner.RECIPE, "tools/offline_validation.py", "tests/conftest.py"}:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("synthetic content\n")
    return sorted(
        p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
    )


def mock_index(monkeypatch, names, mode="100644", stage="0"):
    listing = b"".join(
        f"{mode} {'0' * 40} {stage}\t{name}\0".encode() for name in names
    )
    monkeypatch.setattr(
        runner.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=listing)
    )


def test_snapshot_excludes_untracked_secrets_and_preserves_working_edits(
    tmp_path, monkeypatch
):
    root, output = tmp_path / "repo", tmp_path / "snapshot"
    names = make_checkout(root)
    (root / ".env").write_text("SYNTHETIC_SECRET=not-for-container")
    (root / "private").mkdir()
    (root / "private" / "withheld.txt").write_text("SYNTHETIC WITHHELD")
    (root / "tests/conftest.py").write_text("edited current working bytes")
    mock_index(monkeypatch, names)
    runner.snapshot(root, output)
    assert not (output / ".env").exists()
    assert not (output / "private").exists()
    assert (output / "tests/conftest.py").read_text() == "edited current working bytes"


@pytest.mark.parametrize(
    "name,mode,stage",
    [
        (".env", "100644", "0"),
        (".env.production", "100644", "0"),
        (".ENV.production", "100644", "0"),
        ("Private/withheld.txt", "100644", "0"),
        ("private/withheld.txt", "100644", "0"),
        ("../outside.txt", "100644", "0"),
        ("alias", "120000", "0"),
        ("submodule", "160000", "0"),
        ("conflict", "100644", "2"),
    ],
)
def test_unsafe_index_is_rejected(tmp_path, monkeypatch, name, mode, stage):
    mock_index(monkeypatch, [name], mode, stage)
    with pytest.raises(ValueError):
        runner.snapshot(tmp_path, tmp_path / "snapshot")


def test_missing_staged_runner_is_rejected(tmp_path, monkeypatch):
    mock_index(monkeypatch, [])
    with pytest.raises(ValueError, match="Stage"):
        runner.snapshot(tmp_path, tmp_path / "snapshot")


def test_recipe_context_contains_only_dependencies_and_changes_identity(tmp_path):
    root = tmp_path / "repo"
    make_checkout(root)
    (root / ".env").write_text("SYNTHETIC_SECRET")
    output = tmp_path / "build"
    output.mkdir()
    initial = runner.prepare_recipe(root, output)
    assert {p.name for p in output.iterdir()} == set(runner.RECIPE.values())
    (root / "requirements-lock.txt").write_text("example==2\n")
    assert runner.prepare_recipe(root, output) != initial


@pytest.mark.parametrize(
    "label,os_name,arch",
    [
        ("stale", "linux", "amd64"),
        ("expected", "windows", "amd64"),
        ("expected", "linux", "arm64"),
    ],
)
def test_stale_or_wrong_platform_image_is_rejected(monkeypatch, label, os_name, arch):
    info = {
        "Config": {"Labels": {runner.LABEL: label}},
        "Os": os_name,
        "Architecture": arch,
        "Id": "sha256:fixture",
    }
    monkeypatch.setattr(
        runner.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(stdout=json.dumps([info])),
    )
    with pytest.raises(ValueError):
        runner.image_id("docker", "tag", "expected")


def test_run_uses_immutable_image_and_isolation(tmp_path):
    command = runner.run_command("docker", "sha256:fixture", tmp_path)
    for flag in [
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pull=never",
    ]:
        assert flag in command
    assert command[-1] == "sha256:fixture"
    assert command.count("--mount") == 1
    assert "target=/workspace,readonly" in command[command.index("--mount") + 1]
    assert not any("docker.sock" in item or item == "--env-file" for item in command)


def test_entrypoint_stops_and_propagates_failed_check(monkeypatch):
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=7)

    monkeypatch.setattr(entrypoint.subprocess, "run", run)
    assert entrypoint.main() == 7
    assert len(commands) == 1


def test_entrypoint_runs_full_suite_after_prechecks(monkeypatch):
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(entrypoint.subprocess, "run", run)
    assert entrypoint.main() == 0
    assert "--no-cache" in next(command for command in commands if "ruff" in command)
    assert commands[-1][1:] == ["-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider"]


def test_no_build_never_downloads_and_propagates_container_failure(
    tmp_path, monkeypatch
):
    root = tmp_path / "repo"
    names = make_checkout(root)
    context = tmp_path / "context"
    context.mkdir()
    recipe_hash = runner.prepare_recipe(root, context)
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        if command[0] == "git":
            return SimpleNamespace(
                stdout=b"".join(
                    f"100644 {'0' * 40} 0\t{name}\0".encode() for name in names
                )
            )
        if command[1:3] == ["image", "inspect"]:
            return SimpleNamespace(
                stdout=json.dumps(
                    [
                        {
                            "Config": {"Labels": {runner.LABEL: recipe_hash}},
                            "Os": "linux",
                            "Architecture": "amd64",
                            "Id": "sha256:fixture",
                        }
                    ]
                )
            )
        assert command[1] == "run", "No build, pull or other fallback is allowed"
        return SimpleNamespace(returncode=13)

    monkeypatch.setattr(runner, "__file__", str(root / "tools/offline_validation.py"))
    monkeypatch.setattr(runner.shutil, "which", lambda name: name)
    monkeypatch.setattr(runner.subprocess, "run", run)
    assert runner.main(["--no-build"]) == 13
    assert commands[-1][-1] == "sha256:fixture"


def test_recipe_change_during_snapshot_stops_before_docker(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    make_checkout(root)

    def changed_snapshot(root, destination):
        for name in make_checkout(destination):
            if name == "requirements-lock.txt":
                (destination / name).write_text("changed dependency")
        return set(runner.RECIPE)

    monkeypatch.setattr(runner, "__file__", str(root / "tools/offline_validation.py"))
    monkeypatch.setattr(runner.shutil, "which", lambda name: name)
    monkeypatch.setattr(runner, "snapshot", changed_snapshot)
    monkeypatch.setattr(
        runner.subprocess, "run", lambda *a, **k: pytest.fail("Docker must not run")
    )
    assert runner.main([]) == 1


@pytest.mark.skipif(os.name == "nt", reason="POSIX mode bits are tested in Linux CI")
def test_restrictive_umask_still_produces_readable_snapshot(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    names = make_checkout(root)
    mock_index(monkeypatch, names, mode="100755")
    previous = os.umask(0o077)
    try:
        destination = tmp_path / "snapshot"
        runner.snapshot(root, destination)
    finally:
        os.umask(previous)
    for path in [destination, *destination.rglob("*")]:
        assert path.stat().st_mode & 0o777 == 0o755
