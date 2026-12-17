"""Release version: read from the changelog and checked to increase on every release."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# packaging/ is a folder of build scripts, not a package: load the script by path
_spec = importlib.util.spec_from_file_location("version", ROOT / "packaging" / "version.py")
assert _spec and _spec.loader
version = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(version)

PYPROJECT = (ROOT / "pyproject.toml").read_text()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project folder with the real pyproject.toml and an empty changelog."""
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n")
    return tmp_path


def test_project_version_skips_unreleased(project: Path) -> None:
    (project / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [0.10.0] - 2026-12-17\n\n## [0.9.0] - 2026-12-12\n"
    )

    assert version.project_version(project) == "0.10.0"


def test_project_version_without_release_fails(project: Path) -> None:
    with pytest.raises(SystemExit, match="no released version"):
        version.project_version(project)


@pytest.mark.parametrize(
    ("new", "previous"),
    [
        ("0.9.1", "0.9.0"),
        ("0.10.0", "0.9.0"),
        ("1.0.0", "0.10.3"),
        ("0.10.0", "0.10.0rc2"),
        ("0.10.0rc2", "0.10.0rc1"),
        ("0.10.0rc1", "0.9.0"),
    ],
)
def test_check_newer_accepts_higher_version(new: str, previous: str) -> None:
    version.check_newer(new, previous)


@pytest.mark.parametrize(
    ("new", "previous"),
    [
        ("0.9.0", "0.9.0"),
        ("0.9.0", "0.10.0"),
        ("0.10.0rc1", "0.10.0"),
        ("0.10.0rc1", "0.10.0rc1"),
    ],
)
def test_check_newer_rejects_same_or_lower_version(new: str, previous: str) -> None:
    with pytest.raises(SystemExit, match="must be higher"):
        version.check_newer(new, previous)


@pytest.mark.parametrize("bad", ["0.10", "v0.10.0", "0.10.0-beta"])
def test_version_key_rejects_unknown_format(bad: str) -> None:
    with pytest.raises(SystemExit, match="is not X.Y.Z"):
        version.version_key(bad)
