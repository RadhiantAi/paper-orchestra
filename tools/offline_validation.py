"""Build and run the pinned Linux validation image using only Python's stdlib."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile


RECIPE = {
    "docker/offline-validation.Dockerfile": "Dockerfile",
    "requirements-lock.txt": "requirements-lock.txt",
    "tools/validation_entrypoint.py": "validation_entrypoint.py",
}
LABEL = "org.paper-orchestra.validation-recipe"
BLOCKED = {".git", ".venv", "private", ".env", "model-policy.json", "connectors.json"}


def checked_file(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or "\\" in name:
        raise ValueError("Unsafe tracked path")
    path = root.joinpath(*relative.parts)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Tracked path leaves the checkout")
    if any(parent.is_symlink() for parent in [path, *path.parents] if parent != root):
        raise ValueError("Symlinks are not allowed in the validation snapshot")
    if not path.is_file():
        raise ValueError("Tracked file is missing: " + name)
    return path


def prepare_recipe(root, destination):
    digest = hashlib.sha256()
    for source, target in RECIPE.items():
        data = checked_file(root, source).read_bytes()
        digest.update(source.encode() + b"\0" + data + b"\0")
        (destination / target).write_bytes(data)
    return digest.hexdigest()


def snapshot(root, destination):
    listing = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--stage", "-z"],
        check=True,
        capture_output=True,
    ).stdout
    names = set()
    for record in listing.split(b"\0"):
        if not record:
            continue
        metadata, raw_name = record.split(b"\t", 1)
        mode, _, stage = metadata.split()
        name = raw_name.decode("utf-8")
        if mode not in {b"100644", b"100755"} or stage != b"0":
            raise ValueError(
                "Resolve submodules, symlinks or conflicts before validation"
            )
        parts = tuple(part.casefold() for part in PurePosixPath(name).parts)
        if BLOCKED.intersection(parts) or any(
            part.startswith(".env.") and part != ".env.example" for part in parts
        ):
            raise ValueError(
                "Private or configuration material is tracked; remove it from the test source set"
            )
        source = checked_file(root, name)
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        # Linux containers must be able to read snapshots made under restrictive umasks.
        target.chmod(0o755 if mode == b"100755" else 0o644)
        for folder in [target.parent, *target.parent.parents]:
            if not folder.is_relative_to(destination):
                break
            folder.chmod(0o755)
        names.add(name)
    required = {*RECIPE, "tools/offline_validation.py", "tests/conftest.py"}
    if not required.issubset(names):
        raise ValueError("Stage the validation files with git add before running")
    return names


def image_id(docker, tag, recipe_hash):
    result = subprocess.run(
        [docker, "image", "inspect", tag], check=True, capture_output=True, text=True
    )
    info = json.loads(result.stdout)[0]
    if (info.get("Config", {}).get("Labels") or {}).get(LABEL) != recipe_hash:
        raise ValueError("Validation image does not match this recipe; rebuild it")
    if info.get("Os") != "linux" or info.get("Architecture") != "amd64":
        raise ValueError("Validation requires the pinned Linux amd64 image")
    return info["Id"]


def run_command(docker, image, source):
    if "," in str(source):
        raise ValueError(
            "Temporary path contains a comma unsupported by Docker --mount"
        )
    return [
        docker,
        "run",
        "--rm",
        "--pull=never",
        "--platform=linux/amd64",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=512",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=1073741824,mode=1777",
        "--mount",
        f"type=bind,source={source},target=/workspace,readonly",
        image,
    ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-build",
        action="store_true",
        help="Use a matching local image; no image/package downloads",
    )
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    docker = shutil.which("docker")
    if not docker or not shutil.which("git"):
        parser.error("Install Git and Docker with a running Linux container engine")
    try:
        with tempfile.TemporaryDirectory(prefix="paper-validation-") as temporary:
            temp = Path(temporary)
            context, source = temp / "build", temp / "source"
            context.mkdir()
            source.mkdir()
            recipe_hash = prepare_recipe(root, context)
            names = snapshot(root, source)
            if any(
                (source / original).read_bytes() != (context / copied).read_bytes()
                for original, copied in RECIPE.items()
            ):
                raise ValueError(
                    "Build recipe changed during snapshot; run validation again"
                )
            tag = "paper-orchestra-offline:" + recipe_hash[:24]
            print(
                f"Recipe: {recipe_hash}; tracked source files: {len(names)}", flush=True
            )
            if not args.no_build:
                print(
                    "Building dependencies (network allowed). Test execution is offline.",
                    flush=True,
                )
                subprocess.run(
                    [
                        docker,
                        "build",
                        "--platform=linux/amd64",
                        "--label",
                        f"{LABEL}={recipe_hash}",
                        "-t",
                        tag,
                        str(context),
                    ],
                    check=True,
                )
            image = image_id(docker, tag, recipe_hash)
            print("Testing with image " + image, flush=True)
            return subprocess.run(
                run_command(docker, image, source), check=False
            ).returncode
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print("Offline validation failed: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
