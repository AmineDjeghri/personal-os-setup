"""Format explicitly selected paths without interpreting them as shell commands."""

import subprocess
import sys


def main(paths=None):
    """Forward each selected path to Ruff and preserve its exit status."""
    paths = sys.argv[1:] if paths is None else paths
    if not paths:
        raise SystemExit("Select changed paths: just format path/to/file.py")
    return subprocess.run(
        ["uv", "run", "--no-sync", "ruff", "format", "--", *paths], check=False
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
