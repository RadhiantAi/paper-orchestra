"""Fixed offline checks for the validation image. No caller-supplied commands."""

import subprocess
import sys


def main():
    checks = [
        [sys.executable, "-m", "pip", "check"],
        [sys.executable, "tools/check_build_pins.py"],
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "--select",
            "F821,F822,F823,E9",
            ".",
        ],
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider"],
    ]
    for command in checks:
        print("Running:", " ".join(command), flush=True)
        result = subprocess.run(command, check=False)
        if result.returncode:
            return result.returncode
    print(
        "Linux offline validation passed. Native Excel and isolated Docker/TeX "
        "are separate checks; their skips are not passes."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
