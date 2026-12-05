"""A release is cut from main when the version changes, so the version and its notes must agree first."""

import tomllib
from pathlib import Path

import lean_harness

ROOT = Path(__file__).resolve().parent.parent


def changelog_section(version: str, path: Path = ROOT / "CHANGELOG.md") -> str:
    """The text under `## [version]` in CHANGELOG.md, up to the next version heading."""
    lines = path.read_text().splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("## ["):
            if inside:
                break
            inside = line.startswith(f"## [{version}]")
            continue
        if inside:
            out.append(line)
    return "\n".join(out).strip() + "\n" if any(s.strip() for s in out) else ""


def project_version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def test_package_version_matches_pyproject():
    assert lean_harness.__version__ == project_version()


def test_changelog_has_notes_for_this_version():
    assert changelog_section(project_version()).strip(), (
        "add a CHANGELOG.md section for this version"
    )


def test_changelog_section_stops_at_the_next_version(tmp_path):
    sample = "# Changelog\n\n## [0.2.0] - 2026-01-02\n\n- two\n\n## [0.1.0] - 2026-01-01\n\n- one\n"
    log = tmp_path / "CHANGELOG.md"
    log.write_text(sample)
    assert changelog_section("0.2.0", log) == "- two\n"
    assert changelog_section("0.1.0", log) == "- one\n"
    assert changelog_section("0.3.0", log) == ""
