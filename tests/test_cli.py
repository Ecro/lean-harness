"""init and remove: idempotent, keep the project's own text, never overwrite someone else's hook."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lean_harness import cli


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "uv.lock").write_text("version = 1\n")
    return tmp_path


def test_init_creates_both_files_and_the_gate(repo: Path) -> None:
    cli.init(repo)
    for name in cli.INSTRUCTION_FILES:
        text = (repo / name).read_text()
        assert text.startswith(cli.BEGIN) and text.rstrip().endswith(cli.END)
    for name in cli.HOOKS:
        hook = repo / ".git" / "hooks" / name
        assert cli.GATE_MARK in hook.read_text() and hook.stat().st_mode & 0o111

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, check=False
        ).stdout.strip()

    assert git("config", "lean-harness.branch") == git("symbolic-ref", "--short", "HEAD") != ""


def test_init_twice_changes_nothing_and_keeps_project_text(repo: Path) -> None:
    (repo / "CLAUDE.md").write_text("# Project\n\nOur rules.\n")
    cli.init(repo)
    first = (repo / "CLAUDE.md").read_text()
    assert first.startswith("# Project\n\nOur rules.\n\n" + cli.BEGIN)
    assert cli.init(repo) == []
    assert (repo / "CLAUDE.md").read_text() == first


def test_init_replaces_an_old_block_in_place(repo: Path) -> None:
    (repo / "CLAUDE.md").write_text(f"top\n\n{cli.BEGIN} old -->\nstale\n{cli.END}\n\nbottom\n")
    cli.init(repo)
    text = (repo / "CLAUDE.md").read_text()
    assert "stale" not in text and text.startswith("top\n\n") and text.endswith("\nbottom\n")
    assert text.count(cli.BEGIN) == 1


def test_remove_restores_the_project(repo: Path) -> None:
    (repo / "CLAUDE.md").write_text("# Project\n")
    cli.init(repo)
    cli.remove(repo)
    assert (repo / "CLAUDE.md").read_text() == "# Project\n"
    assert not (repo / "AGENTS.md").exists()
    assert not any((repo / ".git" / "hooks" / name).exists() for name in cli.HOOKS)
    assert (
        subprocess.run(["git", "config", "lean-harness.branch"], cwd=repo, check=False).returncode
        != 0
    )


def test_a_foreign_hook_is_never_overwritten(repo: Path) -> None:
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nmake lint\n")
    with pytest.raises(SystemExit, match="not ours"):
        cli.init(repo)
    assert hook.read_text() == "#!/bin/sh\nmake lint\n"
    assert not (repo / "CLAUDE.md").exists()
    cli.remove(repo)
    assert hook.exists()


def test_hooks_path_is_honoured(repo: Path) -> None:
    subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=repo, check=True)
    cli.init(repo)
    assert cli.GATE_MARK in (repo / ".githooks" / "pre-commit").read_text()


def test_a_project_with_nothing_to_check_is_refused(repo: Path) -> None:
    (repo / "uv.lock").unlink()
    with pytest.raises(SystemExit, match="lean-harness.check"):
        cli.init(repo)


def test_any_stack_with_a_named_check_is_accepted(repo: Path) -> None:
    (repo / "uv.lock").unlink()
    subprocess.run(["git", "config", "lean-harness.check", "go test ./..."], cwd=repo, check=True)
    cli.init(repo)
    line = cli.describe(repo)[1]
    assert line.split()[:4] == ["test", "go", "test", "./..."] and "lands" in line
    assert (
        "land"
        in subprocess.run(
            ["git", "config", "alias.land"], cwd=repo, capture_output=True, text=True, check=True
        ).stdout
    )
    cli.remove(repo)
    assert subprocess.run(["git", "config", "alias.land"], cwd=repo, check=False).returncode != 0


def test_init_does_not_create_an_instruction_file_git_ignores(repo: Path) -> None:
    # A new ignored file reaches no worktree or clone, yet the project's own tests may read it
    # (harness-maker's readiness check failed on a created AGENTS.md and blocked every commit).
    (repo / ".gitignore").write_text("AGENTS.md\n")
    done = cli.init(repo)
    assert not (repo / "AGENTS.md").exists()
    assert (repo / "CLAUDE.md").read_text().startswith(cli.BEGIN)
    assert any("AGENTS.md" in line and "ignore" in line for line in done)


def test_init_still_updates_an_ignored_instruction_file_that_exists(repo: Path) -> None:
    (repo / ".gitignore").write_text("AGENTS.md\n")
    (repo / "AGENTS.md").write_text("# Local notes\n")
    cli.init(repo)
    assert cli.BEGIN in (repo / "AGENTS.md").read_text()
