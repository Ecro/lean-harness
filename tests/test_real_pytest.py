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


@pytest.mark.parametrize("branch", ["work", "main"])
def test_a_rename_alone_does_not_make_an_old_failure_new(tmp_path: Path, branch: str) -> None:
    repo = make(tmp_path, {"test_a.py": OLD_FAILURE + "\n\n" + FIVE}, branch=branch)
    git(repo, "mv", "test_a.py", "test_b.py")
    p = git(repo, "commit", "-q", "-m", "rename", check=False)
    assert p.returncode == 0, p.stderr
    assert "1 test(s) also fail at HEAD: test_b.py::test_old" in p.stderr


@pytest.fixture(params=["pth", "finder"])
def editable(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """A repository whose environment has it installed in editable mode, as pip does it: a path to
    its `src`, or setuptools' finder that maps the package."""
    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
    site = next(venv.glob("lib/python*/site-packages"))
    src = tmp_path / "repo" / "src"
    ours = [p for p in sys.path if p.endswith("site-packages")]  # for pytest itself
    first = str(src)
    if request.param == "finder":
        first = "import __editable___pk_finder; __editable___pk_finder.install()"
        (site / "__editable___pk_finder.py").write_text(FINDER.format(pk=str(src / "pk")))
    (site / "a.pth").write_text("\n".join([first, *ours]) + "\n")
    script = venv / "bin" / "pytest"
    script.write_text(f"#!{venv}/bin/python\nimport pytest, sys\nsys.exit(pytest.console_main())\n")
    script.chmod(0o755)
    files = {
        "src/pk/__init__.py": "VALUE = 1\n",
        "tests/test_pk.py": "import pk\n\n\ndef test_value():\n    assert pk.VALUE == 1\n",
    }
    repo = make(tmp_path, files)
    git(repo, "config", "lean-harness.check", str(script))
    git(repo, "config", "alias.land", cli.LAND)
    return repo


FINDER = """import importlib.util, sys
MAPPING = {{"pk": "{pk}"}}

class Finder:
    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if name in MAPPING:
            return importlib.util.spec_from_file_location(name, MAPPING[name] + "/__init__.py")

def install():
    sys.meta_path.append(Finder)
"""


def test_land_tests_the_merge_not_the_editable_install_of_main(
    editable: Path, tmp_path: Path
) -> None:
    """The landing checkout has the merge; the environment imports the main checkout, which has
    not. The check read the old code and the regression landed."""
    wt = tmp_path / "wt"
    git(editable, "worktree", "add", "-q", "-b", "work", str(wt))
    (wt / "src" / "pk" / "__init__.py").write_text("VALUE = 2\n")
    git(wt, "commit", "-qam", "break")
    p = git(wt, "land", check=False)
    assert p.returncode != 0 and "tests/test_pk.py::test_value" in p.stderr
    (wt / "tests" / "test_pk.py").write_text(
        (wt / "tests" / "test_pk.py").read_text().replace("== 1", "== 2")
    )
    git(wt, "commit", "-q", "--no-verify", "-am", "the test wants the new value")
    p = git(wt, "land", check=False)
    assert p.returncode == 0, p.stderr


@pytest.mark.parametrize("prefix", ["", "PYTHONPATH=. ", "A='b c' PYTHONPATH='x y' "])
def test_a_staged_checkout_tests_its_own_code_with_an_editable_install(
    editable: Path, prefix: str
) -> None:
    check = git(editable, "config", "lean-harness.check").stdout.strip()
    git(editable, "config", "lean-harness.check", prefix + check)
    (editable / "other.txt").write_text("another session's work\n")  # so a checkout is made
    (editable / "src" / "pk" / "__init__.py").write_text("VALUE = 2\n")
    git(editable, "add", "src")
    (editable / "src" / "pk" / "__init__.py").write_text("VALUE = 1\n")  # not staged
    p = git(editable, "commit", "-q", "-m", "break", check=False)
    assert p.returncode != 0 and "tests/test_pk.py::test_value" in p.stderr


def test_a_clean_worktree_tests_its_own_code_with_an_editable_install(
    editable: Path, tmp_path: Path
) -> None:
    wt = tmp_path / "wt"
    git(editable, "worktree", "add", "-q", "-b", "work", str(wt))
    test = (wt / "tests" / "test_pk.py").read_text() + "\n\ndef test_more():\n    pass\n"
    write(wt, {"src/pk/__init__.py": "VALUE = 2\n", "tests/test_pk.py": test})
    p = git(wt, "commit", "-q", "-m", "break", check=False)
    assert p.returncode != 0 and "tests/test_pk.py::test_value" in p.stderr


def test_a_file_that_was_no_test_file_has_no_old_failures(tmp_path: Path) -> None:
    repo = make(tmp_path, {"wip_parser.py": OLD_FAILURE}, branch="work")
    git(repo, "mv", "wip_parser.py", "test_parser.py")
    p = git(repo, "commit", "-q", "-m", "a test now", check=False)
    assert p.returncode != 0 and "test_parser.py::test_old" in p.stderr


SITES = {
    "a flat layout whose folder names hide standard modules": (
        {"queue.py": "raise ImportError\n", "pk/__init__.py": ""},
        "{main}",
        "import pk, queue; print(pk.__file__, queue.__file__)",
    ),
    "a package whose folder has another name, in setuptools' map": (
        {"lib/__init__.py": ""},
        "import __editable___x; __editable___x.install()",
        "import renamed; print(renamed.__file__)",
    ),
}


@pytest.mark.parametrize("case", SITES)
def test_the_startup_file_moves_an_editable_install(tmp_path: Path, case: str) -> None:
    """The gate's startup file, in an environment that also has one of its own."""
    files, pth, code = SITES[case]
    main, here = tmp_path / "main", tmp_path / "here"
    for root in (main, here):
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
    venv = main / ".venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
    site = next(venv.glob("lib/python*/site-packages"))
    (site / "a.pth").write_text(pth.format(main=main) + "\n")
    (site / "sitecustomize.py").write_text("print('own')\n")
    finder = FINDER.replace('"pk"', '"renamed"').format(pk=main / "lib")
    (site / "__editable___x.py").write_text(finder)
    startup = HOOK.read_text().split("OWN_CODE = '''", 1)[1].split("'''", 1)[0]
    write_to = tmp_path / "startup"
    write_to.mkdir()
    (write_to / "sitecustomize.py").write_text(startup)
    # A Python that has a sitecustomize beside its standard library never reaches this one.
    own = subprocess.run(
        [str(venv / "bin" / "python"), "-c", ""],
        env=ENV,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    p = subprocess.run(
        [str(venv / "bin" / "python"), "-c", code],
        cwd=tmp_path,
        env={
            **ENV,
            "PYTHONPATH": str(write_to),
            "LEAN_HARNESS_CHECKOUTS": os.pathsep.join([str(here), str(main)]),
        },
        capture_output=True,
        text=True,
        check=True,
    )
    assert p.stderr == ""
    assert p.stdout.startswith(own)
    found = p.stdout.removeprefix(own)
    assert str(main) not in found and str(here) in found
    assert f"{here}/queue.py" not in found
