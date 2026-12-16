"""The pre-commit gate, driven by a fake `uv` that plays back pytest outcomes."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "src" / "lean_harness" / "pre-commit"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
FAKE_UV = """#!{python}
import json, os, sys
plan = json.load(open(os.environ["FAKE_PLAN"]))
n = int(open(os.environ["FAKE_COUNT"]).read() or 0)
open(os.environ["FAKE_COUNT"], "w").write(str(n + 1))
step = plan[n]
open(os.environ["FAKE_ARGS"], "a").write(" ".join(sys.argv[1:]) + "\\n")
open(os.environ["FAKE_ARGS"] + ".cwd", "a").write(os.getcwd() + "\\n")
open(os.environ["FAKE_ARGS"] + ".files", "a").write(json.dumps(sorted(
    os.path.relpath(os.path.join(d, f)) for d, _, fs in os.walk(".") if ".git" not in d
    for f in fs)) + "\\n")
sys.stdout.write(step["out"])
sys.exit(step["rc"])
"""
FAIL = "FAILED tests/test_a.py::test_x - assert 1 == 2\n"


def _commit(
    tmp_path: Path,
    plan: list[dict[str, object]],
    uv_lock: str = "",
    args: str | None = None,
    files: dict[str, str] | None = None,
    untracked: dict[str, str] | None = None,
    check: str | None = None,
    branch: str | None = None,
) -> tuple[int, str, list[dict]]:
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_a.py").write_text("def test_x():\n    pass\n")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run([*GIT, "add", "."], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "base"], cwd=repo, check=True)
    if branch is not None:
        subprocess.run(["git", "checkout", "-q", "-b", branch], cwd=repo, check=True)
    (repo / "uv.lock").write_text(uv_lock)
    if args is not None:
        subprocess.run(["git", "config", "lean-harness.pytest-args", args], cwd=repo, check=True)
    if check is not None:
        subprocess.run(["git", "config", "lean-harness.check", check], cwd=repo, check=True)
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text(HOOK.read_text())
    hook.chmod(0o755)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "uv").write_text(FAKE_UV.format(python=sys.executable))
    (bin_dir / "uv").chmod(0o755)
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    (tmp_path / "count").write_text("0")
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "FAKE_PLAN": str(tmp_path / "plan.json"),
        "FAKE_COUNT": str(tmp_path / "count"),
        "FAKE_ARGS": str(tmp_path / "args"),
    }
    for rel, text in {"b.txt": "change\n", **(files or {})}.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
        subprocess.run([*GIT, "add", rel], cwd=repo, check=True)
    for rel, text in (untracked or {}).items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    p = subprocess.run(
        [*GIT, "commit", "-q", "-m", "change"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    steps = [json.loads(x) for x in (repo / ".git" / "lean-harness.log").read_text().splitlines()]
    assert int((tmp_path / "count").read_text()) == len(plan), "every planned run was used"
    return p.returncode, p.stderr, steps


def step(rc: int, out: str = "") -> dict[str, object]:
    return {"rc": rc, "out": out}


@pytest.mark.parametrize(
    ("plan", "allowed"),
    [
        ([step(0, "....\n")], True),
        # Replay R4 rep 1: the hook allowed a commit that broke 5 tests after 22 s, for a suite
        # that takes ~10 min, so the full run did not finish. The old hook read an interrupted run
        # (exit 2 with ERROR lines) as a list of failures and let a passing re-run of those allow
        # the commit. A run that did not finish must block.
        (
            [step(2, "ERROR tests/test_a.py - ImportError\n"), step(2, "ERROR tests/test_a.py\n")],
            False,
        ),
        ([step(3, "INTERNALERROR\n"), step(0, "....\n")], True),  # one retry, then a full pass
        ([step(1, FAIL), step(4, "ERROR: file or directory not found\n")], False),
        ([step(1, FAIL), step(0, ".\n")], True),  # flaky
        ([step(1, FAIL), step(1, FAIL), step(0, ".\n")], False),  # passes at HEAD: a regression
        ([step(1, FAIL), step(1, FAIL), step(1, FAIL)], True),  # already failing at HEAD
        ([step(1, FAIL), step(1, FAIL), step(2, "ERROR tests/test_a.py\n")], False),
        ([step(1, "1 failed\n")], False),  # failures that cannot be read
    ],
)
def test_gate(tmp_path: Path, plan: list[dict[str, object]], allowed: bool) -> None:
    rc, err, steps = _commit(tmp_path, plan)
    assert (rc == 0) is allowed, err
    assert steps[-1]["decision"] == ("allow" if allowed else "block")


def test_tests_that_also_fail_at_head_are_named(tmp_path: Path) -> None:
    # Saga runs on Opus 5.5: with only a count, agents told the owner which tests "most likely"
    # failed, or ran them again to find out. The note names them.
    rc, err, _ = _commit(tmp_path, [step(1, FAIL), step(1, FAIL), step(1, FAIL)])
    assert rc == 0, err
    assert "1 test(s) also fail at HEAD: tests/test_a.py::test_x" in err


def test_a_long_list_of_tests_failing_at_head_is_cut_at_ten(tmp_path: Path) -> None:
    many = "".join(f"FAILED tests/test_a.py::test_{i:02} - x\n" for i in range(12))
    rc, err, _ = _commit(tmp_path, [step(1, many), step(1, many), step(1, many)])
    assert rc == 0, err
    assert "12 test(s) also fail at HEAD: tests/test_a.py::test_00, " in err
    assert "tests/test_a.py::test_09 and 2 more" in err
    assert "test_10" not in err


@pytest.mark.parametrize(
    ("uv_lock", "config", "expect"),
    [
        ("", None, ""),
        ("", "-m 'not slow'", "-m not slow"),
        ('[[package]]\nname = "pytest-xdist"\n', None, "-n 4"),
        ('[[package]]\nname = "pytest-xdist"\n', "-x -p no:randomly", "-x -p no:randomly"),
    ],
)
def test_pytest_args(tmp_path: Path, uv_lock: str, config: str | None, expect: str) -> None:
    rc, err, _ = _commit(tmp_path, [step(0, ".\n")], uv_lock, config)
    assert rc == 0, err
    full = (tmp_path / "args").read_text().splitlines()[0]
    assert full.endswith("--no-header" + (" " + expect if expect else ""))


def test_an_allowed_commit_records_its_tree(tmp_path: Path) -> None:
    rc, err, _ = _commit(tmp_path, [step(0, ".\n")])
    assert rc == 0, err
    repo = tmp_path / "repo"
    tree = subprocess.run(
        ["git", "rev-parse", "HEAD^{tree}"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()
    lines = (repo / ".git" / "lean-harness-tested").read_text().splitlines()
    assert {"tree": tree, "full": True, "failed": {"uv run --frozen pytest": []}} in [
        json.loads(x) for x in lines
    ]


@pytest.mark.parametrize(
    ("spec", "allowed"),
    [
        ("- capped at 52: `tests/test_a.py::test_x`\n", True),
        ("- param case: tests/test_a.py::test_x[52]\n", True),
        ("- capped at 52: `tests/test_a.py::test_cap`\n", False),
        ("- moved: `tests/test_gone.py::test_x`\n", False),
    ],
)
def test_specs_must_name_real_tests(tmp_path: Path, spec: str, allowed: bool) -> None:
    """A spec line this commit adds must name a real test."""
    plan = [step(0, ".\n")] if allowed else []  # a missing test blocks before the suite runs
    rc, err, steps = _commit(tmp_path, plan, files={"specs/remind.md": spec})
    assert (rc == 0) is allowed, err
    if not allowed:
        assert "do not exist" in err and steps[-1]["decision"] == "block"


@pytest.mark.parametrize(
    ("path", "body", "name", "allowed"),
    [
        ("crates/core/tests/seed.rs", "#[test]\nfn same_seed() {}\n", "same_seed", True),
        ("crates/core/src/rules.rs", "mod tests {\n    fn hit () {}\n}\n", "tests::hit", True),
        ("pkg/cap_test.go", "func TestCap(t *testing.T) {}\n", "TestCap", True),
        ("crates/core/tests/seed.rs", "#[test]\nfn same_seed() {}\n", "other_seed", False),
        ("crates/core/tests/seed.rs", "// same_seed is gone\n", "same_seed", False),
        ("crates/core/tests/seed.rs", "", "same_seed", False),
    ],
)
def test_specs_name_tests_in_any_language(
    tmp_path: Path, path: str, body: str, name: str, allowed: bool
) -> None:
    """Outside Python the name followed by `(` in the named file counts as the test."""
    files = {"specs/engine.md": f"- seeded: `{path}::{name}`\n"}
    if body:
        files[path] = body
    rc, err, steps = _commit(tmp_path, [step(0, ".\n")] if allowed else [], files=files)
    assert (rc == 0) is allowed, err
    if not allowed:
        assert f"{path}::{name}" in err and steps[-1]["decision"] == "block"


def test_a_reference_that_was_already_stale_does_not_block(tmp_path: Path) -> None:
    """An existing project's old specs may name tests that are long gone: not this commit's doing."""
    repo = tmp_path / "repo"
    (repo / "specs").mkdir(parents=True)
    (repo / "specs" / "old.md").write_text("- `tests/test_gone.py::test_x`\n")
    rc, err, _ = _commit(tmp_path, [step(0, ".\n")])
    assert rc == 0, err


def test_removing_a_test_the_spec_names_blocks(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "specs").mkdir(parents=True)
    (repo / "specs" / "a.md").write_text("- `tests/test_a.py::test_x`\n")
    rc, err, _ = _commit(tmp_path, [], files={"tests/test_a.py": "def test_y():\n    pass\n"})
    assert rc != 0 and "tests/test_a.py::test_x" in err


def _cwds(tmp_path: Path) -> list[str]:
    return (tmp_path / "args.cwd").read_text().splitlines()


def test_checks_run_on_the_staged_files_when_the_tree_holds_more(tmp_path: Path) -> None:
    """Saga ledger and replay SU (2026-12-05): two sessions shared one checkout; the hook tested
    the whole working tree, so each one's unfinished work blocked the other's commit, and a later
    session moved the blocked work aside and lost it. Only what is committed is tested now."""
    repo = tmp_path / "repo"
    rc, err, _ = _commit(
        tmp_path, [step(0, ".\n")], files={"uv.lock": ""}, untracked={"theirs.py": "half done\n"}
    )
    assert rc == 0, err
    (cwd,) = _cwds(tmp_path)
    assert Path(cwd) != repo and "the staged files" in err
    seen = json.loads((tmp_path / "args.files").read_text())
    assert "b.txt" in seen and "theirs.py" not in seen and "tests/test_a.py" in seen
    assert not (repo / ".git" / "worktrees").exists() or not any(
        (repo / ".git" / "worktrees").iterdir()
    ), "the temporary checkout is removed"


def test_checks_run_in_place_when_the_tree_is_the_commit(tmp_path: Path) -> None:
    rc, err, _ = _commit(tmp_path, [step(0, ".\n")], files={"uv.lock": ""})
    assert rc == 0, err
    assert _cwds(tmp_path) == [str(tmp_path / "repo")]


def test_a_spec_change_left_unstaged_does_not_block(tmp_path: Path) -> None:
    """Another session's spec line naming a test it has not written yet is not in this commit."""
    rc, err, _ = _commit(
        tmp_path,
        [step(0, ".\n")],
        files={"uv.lock": ""},
        untracked={"specs/theirs.md": "- `tests/test_a.py::test_not_yet`\n"},
    )
    assert rc == 0, err


def test_a_spec_with_a_non_ascii_name_still_guards_its_tests(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "specs").mkdir(parents=True)
    (repo / "specs" / "café.md").write_text("- `tests/test_a.py::test_x`\n")
    rc, err, _ = _commit(tmp_path, [], files={"tests/test_a.py": "def test_y():\n    pass\n"})
    assert rc != 0 and "tests/test_a.py::test_x" in err


def test_coverage_options_are_dropped_from_the_full_run(tmp_path: Path) -> None:
    """sqlite-utils CI runs `pytest --cov=...` after `pip install pytest-cov`, which the lockfile
    lacks: every full run exited 4 and blocked every landing."""
    rc, err, _ = _commit(
        tmp_path,
        [step(0, ".\n")],
        check="uv run --frozen pytest --cov=pkg --cov-report xml:c.xml -v",
    )
    assert rc == 0, err
    run = (tmp_path / "args").read_text().splitlines()[0]
    assert "cov" not in run and "c.xml" not in run and " -v " in run


PYPROJECT = "[tool.pytest.ini_options]\naddopts = ['-q']\n"


@pytest.mark.parametrize(
    ("config", "check", "fixture_runs"),
    [
        ({}, "uv run pytest tests", False),  # CI names its test folder
        ({}, "uv run pytest ./tests/", False),
        ({}, "uv run pytest tests/test_b.py::test_b", False),
        ({}, "uv run pytest -q tests 2>&1 | tee suites", False),
        (
            {"pyproject.toml": PYPROJECT + 'testpaths = [\n  "tests",  # see [docs]\n  "x",\n]\n'},
            None,
            False,
        ),
        ({"pyproject.toml": PYPROJECT + 'testpaths = "tests"\n'}, None, False),
        ({"pytest.ini": "[pytest]\ntestpaths =\n    tests\n    other\n"}, None, False),
        ({"pytest.ini": "[pytest]\ntestpaths = t*\n"}, None, False),  # a glob
        # an option's value is not a test path
        (
            {"pyproject.toml": PYPROJECT + 'testpaths = ["tests"]\n', "src/x.py": ""},
            "uv run pytest --cov src",
            False,
        ),
        # pytest takes the first config file that has a pytest section, even without testpaths
        ({"pyproject.toml": PYPROJECT, "tox.ini": "[pytest]\ntestpaths = old\n"}, None, True),
        ({"pytest.ini": "", "setup.cfg": "[tool:pytest]\ntestpaths = old\n"}, None, True),
    ],
)
def test_a_changed_fixture_test_outside_the_tests_is_not_run(
    tmp_path: Path, config: dict[str, str], check: str | None, fixture_runs: bool
) -> None:
    # harness-eval: a saga fixture's own test file (suites/.../test_s5.py) was passed to pytest,
    # which CI never collects, and the collection error blocked the commit.
    rc, err, _ = _commit(
        tmp_path,
        [step(0, ".\n")],
        uv_lock='name = "pytest"\n',
        files={
            **config,
            "suites/s/hidden/test_s5.py": "import missing_module\n",
            "tests/test_b.py": "def test_b():\n    pass\n",
        },
        check=check,
        branch="work",
    )
    assert rc == 0, err
    ran = (tmp_path / "args").read_text()
    assert "tests/test_b.py" in ran
    assert ("suites/" in ran) is fixture_runs


def test_only_fixture_tests_changed_runs_no_tests(tmp_path: Path) -> None:
    rc, err, _ = _commit(
        tmp_path,
        [],
        uv_lock='name = "pytest"\n',
        files={"suites/s/test_s5.py": "x\n"},
        check="uv run pytest tests",
        branch="work",
    )
    assert rc == 0, err
    assert "no changed test file is among its tests" in err
