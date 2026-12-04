# Reproducible offline validation

Public. From the repository root, with Python 3.10 or newer, Git and a running
Docker Linux container engine:

```text
python tools/offline_validation.py
```

The host needs only Python's standard library. The command builds the validation
image, checks dependency consistency and build pins, runs the critical Python
lint checks, then runs the full test suite with real Tesseract OCR and LibreOffice
rendering enabled. Any failed stage returns a non-zero exit status.

The first build downloads public packages and the base image. **Test execution
has networking disabled.** No live model testing is enabled. To reuse the matching
image without package or image downloads:

```text
python tools/offline_validation.py --no-build
```

A missing or stale image fails this command. Rebuild after a recipe or dependency
change. The runner prints the recipe hash and immutable image ID used for testing.

## What is fixed

- Linux amd64 Python base image pinned to a SHA-256 digest.
- Debian and Debian security repositories fixed to 4 December 2026 snapshots.
- Python versions fixed by `requirements-lock.txt`, installed as wheels without
  automatic dependency resolution, followed by `pip check`.
- Tesseract, LibreOffice Writer and Math, DejaVu fonts and OpenCV's `libGL` system
  dependency included explicitly.

The dated archives retain signature verification. Their expiration check is
disabled only for those historical snapshot URLs. Newer base images or package
sets require an intentional recipe change and another validation run. The recipe
provides a repeatable dependency environment, not a promise of byte-identical
Docker image layers or cross-platform document pagination. Python wheels are
version-pinned; this is not a hash-locked software supply-chain attestation.

## Source and isolation boundaries

The build context contains only the Dockerfile, dependency lock and test
entrypoint. Source files and credentials are not baked into the image.

The runner copies current working bytes for Git-tracked files into a temporary
snapshot. It does not use the last commit's bytes and does not include untracked
files. Stage new code and tests with `git add` before using the runner. Ignored
private files stay out; accidentally tracked known private configuration paths,
symlinks, submodules, missing tracked files and unresolved conflicts cause a
failure. This is not a general secret scanner: review anything committed to Git.

Only that source snapshot is mounted, read-only. The container runs as an
unprivileged user, with a read-only root, no network, no added capabilities, no
Docker socket, no host environment file, and a writable temporary filesystem.
No private manuscript workspace is mounted. The temporary snapshot is removed
when the runner exits normally. The reusable image remains in local Docker.

## Coverage limits

The Linux suite reports two deliberate integration skips:

- Native Microsoft Excel automation needs installed Windows Excel. Keep its
  explicit local integration check when changes affect workbook conversion.
- The production LaTeX compiler uses an isolated sibling Docker container. The
  validation container deliberately has no Docker socket. The existing `tex`
  CI job exercises that path separately; installing a LaTeX binary inside this
  image would not test the same isolation boundary.

Microsoft Word-specific rendering is also checked separately on Windows when
needed. LibreOffice rendering, including equations, footnotes, images, page
breaks and suppressed internal comments, is exercised here. Skips remain visible
and are never counted as passes. This environment does not validate live model
quality, retrieval services or scientific conclusions.

The existing Windows/Linux, OCR, Office and TeX jobs remain. The `offline-image`
CI job runs the same command on a fresh Linux runner so a local cache cannot hide
missing packages. Branch protection is unchanged.

For missing GitHub runs, use the [CI recovery guide](ci-recovery.md).

## Dependency references

Accessed 4 December 2026: [Docker digest pinning](https://docs.docker.com/build/building/best-practices/)
and [Debian package snapshots](https://snapshot.debian.org/).
