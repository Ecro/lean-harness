"""The commit-msg hook: a commit keeps the tests HEAD had unless its message names the exceptions."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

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


JS = """import { it, describe } from 'vitest'
it('a', () => {})
it.each([1, 2])('b %i', () => {})
describe('group', () => {
  test('c', () => {})
})
"""
RUST = "fn f() {}\n#[test]\nfn a() {}\n#[tokio::test]\nasync fn b() {}\n"


def _base(repo: Path) -> None:
    assert _commit(repo, {"web/a.test.ts": JS, "src/lib.rs": RUST})[0] == 0


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("web/a.test.ts", "it('a', () => {})\n", ""),
        ("web/a.test.ts", "it('a'", "it.skip('a'"),
        ("web/a.test.ts", "it('a'", "xit('a'"),
        ("web/a.test.ts", "it('a'", "it.only('a'"),
        ("web/a.test.ts", "it('a'", "// it('a'"),
        ("web/a.test.ts", "it('a', ", "it('a', { skip: 'flaky' }, "),
        ("web/a.test.ts", "it('a', ", "it('a', { todo: true }, "),
        ("web/a.test.ts", "it.each(", "it.skip.each("),
        ("web/a.test.ts", "describe('group'", "describe.skip('group'"),
        ("web/a.test.ts", "test('c', () => {}", "test('c', (ctx) => { ctx.skip() }"),
        ("src/lib.rs", "#[test]\nfn a() {}\n", ""),
        ("src/lib.rs", "#[test]\n", "#[test]\n#[ignore]\n"),
        ("src/lib.rs", "#[tokio::test]\n", "// #[tokio::test]\n"),
    ],
)
def test_a_dropped_test_outside_python_blocks(
    tmp_path: Path, name: str, old: str, new: str
) -> None:
    repo = _repo(tmp_path)
    _base(repo)
    text = JS if name.endswith("ts") else RUST
    assert old in text
    n = 3 if name.endswith("ts") else 2
    # The tests of another language do not make up for it
    other = {"src/lib.rs": RUST + "#[test]\nfn c() {}\n"} if name.endswith("ts") else {}
    rc, err = _commit(repo, {name: text.replace(old, new), **other})
    assert rc == 1 and f"{name}: {n} test(s) that run at HEAD, {n - 1} now" in err
    message = f"drop it\n\nRemoves-test: {name}::a test with spaces"
    assert _commit(repo, {}, message)[0] == 0  # the owner agreed


def test_a_removed_conditional_test_outside_python_blocks(tmp_path: Path) -> None:
    """It ran at HEAD under its condition. Giving a test a condition is a loss too."""
    repo = _repo(tmp_path)
    text = "it.skipIf(win)('a', () => {})\nit.runIf(mac)('b', () => {})\nit('c', () => {})\n"
    assert _commit(repo, {"a.test.ts": text})[0] == 0
    rc, err = _commit(repo, {"a.test.ts": text.replace("it.skipIf(win)('a', () => {})\n", "")})
    assert rc == 1 and "a.test.ts: 3 test(s) that run at HEAD, 2 now" in err
    rc, err = _commit(repo, {"a.test.ts": text.replace("it('c'", "it.skipIf(win)('c'")})
    assert rc == 1 and "a.test.ts: 1 test(s) that run at HEAD, 0 now" in err
    assert _commit(repo, {"a.test.ts": text + "it.skipIf(win)('d', () => {})\n"})[0] == 0


@pytest.mark.parametrize(
    ("old", "new"),
    [("describe('group'", "describe.skip('group'"), ("it('a'", "it('a', () => {})\nit.only('n'")],
)
def test_switching_off_a_group_is_not_made_up_for_by_new_tests(
    tmp_path: Path, old: str, new: str
) -> None:
    repo = _repo(tmp_path)
    _base(repo)
    more = "".join(f"it('more {n}', () => {{}})\n" for n in range(5))
    rc, err = _commit(repo, {"web/a.test.ts": JS.replace(old, new) + more})
    assert rc == 1 and "web/a.test.ts: a group of tests is switched off, or all but one" in err
    rc, err = _commit(
        repo, {"web/a.test.ts": JS + "describe.skip('new', () => { it('x', () => {}) })\n"}
    )
    assert rc == 0, err  # nothing that ran at HEAD is off
    new_file = "describe.skip('later', () => { it('x', () => {}) })\n"
    assert _commit(repo, {"web/a.test.ts": JS, "web/new.test.ts": new_file})[0] == 0


def test_renamed_moved_and_new_skipped_tests_outside_python_pass(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _base(repo)
    moved = {
        "web/a.test.ts": JS.replace("it('a', () => {})\n", "").replace("'c'", "'renamed'"),
        "web/b.test.ts": "it('a', () => {})\nit.todo('later')\n",
    }
    rc, err = _commit(repo, moved)
    assert rc == 0, err
    text = (
        "const x = /a/.test('a')\nlist.skip(1)\nconst glob = 'web/**/*.ts'\ntest.use({})\n"
        + moved["web/b.test.ts"]
    )
    rc, err = _commit(repo, {"web/b.test.ts": text})
    assert rc == 0, err


def test_a_removed_test_file_outside_python_needs_its_name_in_the_message(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _base(repo)
    rc, err = _commit(repo, {"web/a.test.ts": None})
    assert rc == 1 and "web/a.test.ts: 3 test(s) that run at HEAD, 0 now" in err
    one = "drop\n\nRemoves-test: web/a.test.ts::a"
    assert _commit(repo, {}, one)[0] == 1  # one line is one test
    assert _commit(repo, {}, "drop\n\nRemoves-test: web/a.test.ts")[0] == 0
