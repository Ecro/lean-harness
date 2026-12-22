"""The gate with the real pytest: test names it must read, and tests HEAD does not have."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from lean_harness import cli

HOOK = Path(__file__).resolve().parents[1] / "src" / "lean_harness" / "pre-commit"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTEST_"))}
OLD_FAILURE = "def test_old():\n    assert 0\n"


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*GIT, *args], cwd=repo, env=ENV, capture_output=True, text=True, check=check
    )


def make(tmp_path: Path, files: dict[str, str], branch: str = "main") -> Path:
    repo = tmp_path / "repo"
    git(tmp_path, "init", "-q", "-b", "main", str(repo))
    write(repo, {".gitignore": "__pycache__\n", **files})
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "config", "lean-harness.check", f"{sys.executable} -m pytest")
    for name in cli.HOOKS:
        hook = repo / ".git" / "hooks" / name
        hook.write_text(HOOK.read_text())
        hook.chmod(0o755)
    if branch != "main":
        git(repo, "checkout", "-q", "-b", branch)
    return repo


def write(repo: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "add", ".")


def commit(repo: Path, files: dict[str, str]) -> subprocess.CompletedProcess[str]:
    write(repo, files)
    return git(repo, "commit", "-q", "-m", "change", check=False)


PARAMS = """import pytest
from pathlib import Path

LIMIT = int(Path("limit").read_text())


@pytest.mark.parametrize("name", ["a b", "a - b", "c", "x[0] y"])
def test_x(name):
    print("ERROR reading the config")
    assert LIMIT == 1, "limit - [changed]"
"""


@pytest.mark.parametrize("old", [OLD_FAILURE, ""])
def test_a_regression_in_a_test_with_a_space_in_its_name_blocks(tmp_path: Path, old: str) -> None:
    """With a test that already failed at HEAD beside it, only that one was read, and the
    regression reached main."""
    repo = make(tmp_path, {"limit": "1", "test_p.py": PARAMS, "test_old.py": old})
    p = commit(repo, {"limit": "2"})
    assert p.returncode != 0
    assert "4 test(s) fail in this commit but not at HEAD" in p.stderr
    for name in ("a b", "a - b", "c", "x[0] y"):
        assert f"  test_p.py::test_x[{name}]\n" in p.stderr
    assert "test_old.py" not in p.stderr


def test_a_test_with_a_space_in_its_name_that_failed_before_does_not_block(tmp_path: Path) -> None:
    repo = make(tmp_path, {"limit": "2", "test_p.py": PARAMS})
    p = commit(repo, {"b.txt": "x"})
    assert p.returncode == 0, p.stderr
    assert "4 test(s) also fail at HEAD" in p.stderr


def test_a_new_failing_test_in_an_old_file_is_named(tmp_path: Path) -> None:
    """pytest stops with exit 4 when HEAD lacks a test it is told to run; the block then said that
    HEAD's run did not finish instead of naming the new test."""
    repo = make(tmp_path, {"test_a.py": OLD_FAILURE}, branch="work")
    p = commit(repo, {"test_a.py": OLD_FAILURE + "\n\ndef test_new():\n    assert 0\n"})
    assert p.returncode != 0
    assert "1 test(s) fail in this commit but not at HEAD" in p.stderr
    assert "test_a.py::test_new" in p.stderr and "test_a.py::test_old" not in p.stderr


def test_a_new_failing_test_in_a_file_that_had_none_is_named(tmp_path: Path) -> None:
    repo = make(tmp_path, {"test_a.py": "X = 1\n"}, branch="work")
    p = commit(repo, {"test_a.py": "def test_new():\n    assert 0\n"})
    assert p.returncode != 0
    assert "1 test(s) fail in this commit but not at HEAD" in p.stderr, p.stderr


NAMES = [
    ("FAILED t.py::test_x - assert [1] == [2]", "t.py::test_x"),
    ("FAILED t.py::T::test_x[a - b] - assert x[0] - y", "t.py::T::test_x[a - b]"),
    ("FAILED d[1]/my tests/t.py::test_x - assert a[0]", "d[1]/my tests/t.py::test_x"),
    ("FAILED d[1]/t.py::test_x[] - m", "d[1]/t.py::test_x[]"),
    ("ERROR t.py - ImportError: x[1]", "t.py"),
    ("ERROR t.py", "t.py"),
]


@pytest.mark.parametrize(("line", "name"), NAMES)
def test_the_name_in_a_summary_line(line: str, name: str) -> None:
    source = next(x for x in HOOK.read_text().splitlines() if x.startswith("FAILING = "))
    pattern = re.compile(source.split('r"', 1)[1].rsplit('"', 1)[0], re.MULTILINE)
    assert pattern.findall(f"ERROR in the log\n{line}\n")[-1:] == [name]


FIVE = "".join(f"def test_{i}():\n    assert {i} == {i}\n\n\n" for i in range(5))


@pytest.mark.parametrize("new_name", ["test_b.py", "test_요금.py"])
def test_a_renamed_and_edited_test_file_runs_on_a_work_branch(
    tmp_path: Path, new_name: str
) -> None:
    repo = make(tmp_path, {"test_a.py": FIVE}, branch="work")
    git(repo, "mv", "test_a.py", new_name)
    p = commit(repo, {new_name: FIVE.replace("4 == 4", "4 == 5")})
    assert p.returncode != 0 and f"{new_name}::test_4" in p.stderr


def test_a_test_file_with_a_non_ascii_name_runs_on_a_work_branch(tmp_path: Path) -> None:
    repo = make(tmp_path, {"b.txt": "x"}, branch="work")
    p = commit(repo, {"tests/test_요금.py": "def test_x():\n    assert 0\n"})
    assert p.returncode != 0 and "tests/test_요금.py::test_x" in p.stderr
