"""The commit-msg hook: a commit keeps the tests HEAD had unless its message names the exceptions."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "src" / "lean_harness" / "pre-commit"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
BASE = """import pytest


def test_a():
    assert 1


def test_b():
    assert 2


class TestC:
    def test_c(self):
        assert 3
"""


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_x.py").write_text(BASE)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run([*GIT, "add", "."], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "base"], cwd=repo, check=True)
    hook = repo / ".git" / "hooks" / "commit-msg"
    hook.write_text(HOOK.read_text())
    hook.chmod(0o755)
    return repo


def _commit(repo: Path, files: dict[str, str | None], message: str = "change") -> tuple[int, str]:
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            subprocess.run([*GIT, "rm", "-q", rel], cwd=repo, check=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        subprocess.run([*GIT, "add", rel], cwd=repo, check=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    p = subprocess.run(
        [*GIT, "commit", "-q", "-m", message],
        check=False,
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )
    return p.returncode, p.stderr


def test_removed_test_blocks(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    rc, err = _commit(repo, {"tests/test_x.py": BASE.replace("def test_b():\n    assert 2\n", "")})
    assert rc == 1
    assert "tests/test_x.py::test_b (removed)" in err


def test_skip_marker_blocks(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    text = BASE.replace("def test_a", "@pytest.mark.skip(reason='flaky')\ndef test_a")
    rc, err = _commit(repo, {"tests/test_x.py": text})
    assert rc == 1
    assert "test_x.py::test_a (now skipped" in err


def test_xfail_on_class_and_skip_call_block(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    text = BASE.replace("class TestC", "@pytest.mark.xfail\nclass TestC").replace(
        "assert 2", "pytest.skip('later')"
    )
    rc, err = _commit(repo, {"tests/test_x.py": text})
    assert rc == 1
    assert "TestC::test_c (now skipped" in err
    assert "test_b (now skipped" in err


def test_module_pytestmark_blocks(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    text = BASE.replace("import pytest\n", "import pytest\n\npytestmark = pytest.mark.skip\n")
    rc, err = _commit(repo, {"tests/test_x.py": text})
    assert rc == 1
    assert err.count("now skipped") == 3


def test_deleted_file_blocks(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    rc, err = _commit(repo, {"tests/test_x.py": None})
    assert rc == 1
    assert err.count("(removed)") == 3


def test_removes_test_line_allows(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    text = BASE.replace("def test_b():\n    assert 2\n", "")
    rc, _ = _commit(
        repo, {"tests/test_x.py": text}, "drop b\n\nRemoves-test: tests/test_x.py::test_b"
    )
    assert rc == 0


def test_edited_and_moved_tests_pass(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    moved = "def test_b():\n    assert 2 == 2\n"
    rc, err = _commit(
        repo,
        {
            "tests/test_x.py": BASE.replace("def test_b():\n    assert 2\n", "").replace(
                "assert 1", "assert 1 == 1"
            ),
            "tests/test_y.py": moved,
        },
    )
    assert rc == 0, err


def test_already_skipped_test_may_go(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    skipped = BASE.replace("def test_a", "@pytest.mark.skip\ndef test_a")
    assert _commit(repo, {"tests/test_x.py": skipped}, "skip\n\nRemoves-test: test_a")[0] == 0
    rc, err = _commit(repo, {"tests/test_x.py": BASE.replace("def test_a():\n    assert 1\n", "")})
    assert rc == 0, err


def test_unparsable_file_is_left_to_other_checks(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    rc, err = _commit(repo, {"tests/test_x.py": "def test_a(:\n"})
    assert rc == 0, err


def test_merge_is_not_checked_again(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    subprocess.run(["git", "checkout", "-q", "-b", "work"], cwd=repo, check=True)
    text = BASE.replace("def test_b():\n    assert 2\n", "")
    assert _commit(repo, {"tests/test_x.py": text}, "x\n\nRemoves-test: test_b")[0] == 0
    subprocess.run(["git", "checkout", "-q", "-"], cwd=repo, check=True)
    _commit(repo, {"other.txt": "x\n"})
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    p = subprocess.run(
        [*GIT, "merge", "-q", "--no-ff", "--no-edit", "work"],
        check=False,
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )
    assert p.returncode == 0, p.stderr


def test_a_test_in_a_file_with_a_non_ascii_name_is_kept(tmp_path: Path) -> None:
    """git quotes such a path unless asked not to, and the quoted path matched no test file."""
    repo = _repo(tmp_path)
    name = "tests/test_요금.py"
    assert _commit(repo, {name: "def test_fee():\n    assert 1\n"})[0] == 0
    rc, err = _commit(repo, {name: None})
    assert rc == 1 and f"{name}::test_fee (removed)" in err


def test_a_renamed_file_keeps_its_tests(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    subprocess.run(["git", "mv", "tests/test_x.py", "tests/test_요금.py"], cwd=repo, check=True)
    rc, err = _commit(repo, {"tests/test_요금.py": BASE.replace("def test_b", "def helper")})
    assert rc == 1 and "test_b (removed)" in err and "test_a" not in err
