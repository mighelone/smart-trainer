"""Print the project version, read from CHANGELOG.md like the package build does.

Uses the same `path` and `pattern` as `[tool.hatch.version]` in pyproject.toml, so the
.app, the DMG name and the release tag can't drift from the package version.

    python packaging/version.py                      # -> 0.1.0
    python packaging/version.py --newer-than 0.0.9   # exit 1 unless 0.1.0 > 0.0.9
"""

from __future__ import annotations

import argparse
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# X.Y.Z with an optional pre-release suffix rcN, as used in the release tags
VERSION_PATTERN = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:rc(\d+))?")

# Sorts a final release after all of its release candidates: 0.1.0rc2 < 0.1.0
FINAL_RELEASE = float("inf")


def project_version(root: Path = ROOT) -> str:
    """Return the first released version heading in the changelog.

    Args:
        root (Path): Project root containing pyproject.toml.

    Returns:
        str: The version, e.g. ``"0.1.0"``.
    """
    config = tomllib.loads((root / "pyproject.toml").read_text())["tool"]["hatch"]["version"]
    text = (root / config["path"]).read_text()
    match = re.search(config["pattern"], text, re.MULTILINE)
    if not match:
        raise SystemExit(f"no released version heading found in {config['path']}")
    return match.group("version")


def version_key(version: str) -> tuple[int, int, int, float]:
    """Return a key that orders versions by release, release candidates first.

    Args:
        version (str): A version like ``"0.1.0"`` or ``"0.1.0rc1"``.

    Returns:
        tuple[int, int, int, float]: Major, minor, patch and the rc number
        (``FINAL_RELEASE`` for a final release).
    """
    match = VERSION_PATTERN.fullmatch(version)
    if not match:
        raise SystemExit(f"version {version!r} is not X.Y.Z or X.Y.ZrcN")
    major, minor, patch, candidate = match.groups()
    return int(major), int(minor), int(patch), (int(candidate) if candidate else FINAL_RELEASE)


def check_newer(version: str, previous: str) -> None:
    """Exit with an error unless ``version`` is higher than ``previous``.

    Args:
        version (str): The version being merged.
        previous (str): The version it replaces.
    """
    if version_key(version) <= version_key(previous):
        raise SystemExit(
            f"CHANGELOG.md version {version} must be higher than {previous}: "
            f"add a new '## [X.Y.Z] - date' heading"
        )


def main() -> None:
    """Print the version, after checking it against ``--newer-than`` if given."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--newer-than", metavar="VERSION", help="fail unless higher than this")
    args = parser.parse_args()
    version = project_version()
    if args.newer_than:
        check_newer(version, args.newer_than)
    print(version)


if __name__ == "__main__":
    main()
