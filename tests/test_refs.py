"""The reference-transaction hook: the protected branch only moves to a tree the gate tested."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "src" / "lean_harness" / "pre-commit"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*GIT, *args], cwd=repo, env=ENV, capture_output=True, text=True, check=check
    )


def commit(repo: Path, name: str) -> subprocess.CompletedProcess[str]:
    (repo / name).write_text(name)
    git(repo, "add", name)
    return git(repo, "commit", "-q", "-m", name, check=False)


def record(repo: Path) -> None:
    """What the pre-commit gate does on allow: the index tree is marked tested."""
    tree = git(repo, "write-tree").stdout.strip()
    with (repo / ".git" / "lean-harness-tested").open("a") as f:
        f.write(tree + "\n")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path, "base")  # the first commit of a branch is not checked
    hook = tmp_path / ".git" / "hooks" / "reference-transaction"
    hook.write_text(HOOK.read_text())
    hook.chmod(0o755)
    return tmp_path


def test_untested_commit_on_main_is_refused(repo: Path) -> None:
    p = commit(repo, "a")
    assert p.returncode != 0 and "BLOCKED" in p.stderr
    assert git(repo, "log", "--format=%s").stdout.split() == ["base"]


def test_tested_commit_lands(repo: Path) -> None:
    (repo / "a").write_text("a")
    git(repo, "add", "a")
    record(repo)
    assert git(repo, "commit", "-q", "-m", "a", check=False).returncode == 0


def test_other_branches_are_free_and_a_tested_fast_forward_lands(repo: Path) -> None:
    git(repo, "checkout", "-q", "-b", "work")
    assert commit(repo, "w").returncode == 0  # not protected
    git(repo, "checkout", "-q", "main")
    assert git(repo, "merge", "-q", "--ff-only", "work", check=False).returncode != 0
    assert git(repo, "diff", "--cached", "--name-only").stdout.split() == ["w"]  # left staged
    record(repo)  # what `git commit` through the gate would do
    assert git(repo, "commit", "-q", "-m", "w", check=False).returncode == 0


def test_moving_back_and_remote_commits_are_allowed(repo: Path) -> None:
    (repo / "a").write_text("a")
    git(repo, "add", "a")
    record(repo)
    git(repo, "commit", "-q", "-m", "a")
    assert git(repo, "reset", "-q", "--hard", "HEAD~1", check=False).returncode == 0
    git(repo, "checkout", "-q", "-b", "upstream")
    commit(repo, "u")
    git(repo, "update-ref", "refs/remotes/origin/main", "upstream")
    git(repo, "checkout", "-q", "main")
    assert git(repo, "merge", "-q", "--ff-only", "upstream", check=False).returncode == 0


def test_configured_branch_replaces_the_defaults(repo: Path) -> None:
    git(repo, "config", "lean-harness.branch", "trunk")
    assert commit(repo, "a").returncode == 0
    git(repo, "checkout", "-q", "-b", "trunk")
    assert commit(repo, "t").returncode != 0


@pytest.mark.parametrize(
    "move",
    [
        ["branch", "-f", "main", "work"],
        ["update-ref", "refs/heads/main", "work"],
        ["checkout", "-q", "-B", "main", "work"],
    ],
)
def test_a_forced_move_to_an_untested_tip_is_refused(repo: Path, move: list[str]) -> None:
    """git reports these moves without the old value, which was read as "a new branch"."""
    git(repo, "checkout", "-q", "-b", "work")
    assert commit(repo, "w").returncode == 0
    p = git(repo, *move, check=False)
    assert p.returncode != 0 and "BLOCKED" in p.stderr
    assert git(repo, "log", "--format=%s", "main").stdout.split() == ["base"]


def test_a_forced_move_back_and_a_new_protected_branch_are_allowed(repo: Path) -> None:
    (repo / "a").write_text("a")
    git(repo, "add", "a")
    record(repo)
    git(repo, "commit", "-q", "-m", "a")
    git(repo, "checkout", "-q", "-b", "work")
    assert git(repo, "branch", "-f", "main", "main~1", check=False).returncode == 0
    git(repo, "config", "lean-harness.branch", "trunk")
    commit(repo, "w")
    assert git(repo, "branch", "trunk", check=False).returncode == 0
