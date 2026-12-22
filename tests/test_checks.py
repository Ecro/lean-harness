"""Which checks the gate runs, where, and against what: CI-derived commands, work branches,
non-pytest checks compared with HEAD, and `git land`."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lean_harness import cli

HOOK = Path(__file__).resolve().parents[1] / "src" / "lean_harness" / "pre-commit"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
# A stand-in linter: fails while a file named `lint-error` exists in the checkout it runs in.
FAKE_RUFF = "#!{python}\nimport os, sys\nsys.exit(1 if os.path.exists('lint-error') else 0)\n"

WORKFLOW = """\
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: uv sync
      - run: uv run ruff check .   # lint
      - name: types
        run: |
          uv run mypy src \\
            tests
      - name: optional
        continue-on-error: true
        run: uv run pytest -m slow
      - run: "uv run pytest -x -q"
"""
RUST_COMMITS = "every commit that changes Rust files, and every one on the protected branch"
NIGHTLY = "on:\n  schedule:\n    - cron: '0 3 * * *'\njobs:\n  n:\n    steps:\n      - run: uv run pyright\n"


def checks(repo: Path) -> dict:
    p = subprocess.run(
        [sys.executable, str(HOOK), "checks"], cwd=repo, capture_output=True, text=True, check=True
    )
    return json.loads(p.stdout)


def git(repo: Path, *args: str, check: bool = True, env: dict | None = None):
    return subprocess.run(
        [*GIT, *args], cwd=repo, capture_output=True, text=True, check=check, env=env
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    git(tmp_path, "init", "-q", "-b", "main", str(r))
    (r / "a.txt").write_text("a\n")
    git(r, "add", ".")
    git(r, "commit", "-q", "-m", "base")
    return r


def test_checks_come_from_the_gating_ci_workflows(repo: Path) -> None:
    wf = repo / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text(WORKFLOW)
    (wf / "nightly.yml").write_text(NIGHTLY)
    (repo / "uv.lock").write_text("")
    got = checks(repo)
    assert got["source"] == "CI workflows"
    assert [(c["kind"], c["cmd"]) for c in got["checks"]] == [
        ("lint", "uv run --frozen ruff check ."),
        ("type", "uv run --frozen mypy src tests"),
        ("test", "uv run --frozen pytest -x -q"),  # the continue-on-error step is skipped
    ]


@pytest.mark.parametrize(
    ("on", "gating"),
    [
        ("on: push", True),
        ("on:\n  pull_request:\n    branches: [main]", True),
        ("'on':\n  - push", True),
        ("on:\n  workflow_dispatch:\n  release:", False),
    ],
)
def test_only_push_and_pull_request_workflows_count(repo: Path, on: str, gating: bool) -> None:
    wf = repo / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yaml").write_text(f"{on}\njobs:\n  t:\n    steps:\n      - run: cargo test\n")
    assert [c["cmd"] for c in checks(repo)["checks"]] == (["cargo test"] if gating else [])


def test_cargo_fmt_is_a_format_check_only_with_check(repo: Path) -> None:
    """`cargo fmt` alone rewrites the files; only the `--check` forms are a check."""
    wf = repo / ".github" / "workflows"
    wf.mkdir(parents=True)
    steps = ["cargo fmt", "cargo fmt --all -- --check", "cargo clippy -- -D warnings", "cargo test"]
    (wf / "ci.yml").write_text(
        "on: push\njobs:\n  t:\n    steps:\n" + "".join(f"      - run: {s}\n" for s in steps)
    )
    assert [(c["kind"], c["cmd"], c["runs"]) for c in checks(repo)["checks"]] == [
        ("format", "cargo fmt --all -- --check", RUST_COMMITS),
        ("lint", "cargo clippy -- -D warnings", RUST_COMMITS),
        ("test", "cargo test", "on the protected branch and when a branch lands"),
    ]


def test_configured_checks_replace_ci_and_lockfiles_pick_the_setup(repo: Path) -> None:
    git(repo, "config", "--add", "lean-harness.check", "npm test")
    git(repo, "config", "--add", "lean-harness.check", "npx eslint .")
    (repo / "package-lock.json").write_text("{}")
    got = checks(repo)
    assert [(c["kind"], c["cmd"]) for c in got["checks"]] == [
        ("other", "npm test"),
        ("lint", "npx eslint ."),
    ]
    assert got["setup"] == "npm ci"


def _gate(repo: Path, tmp_path: Path, *checks_: str) -> dict:
    for name in cli.HOOKS:
        hook = repo / ".git" / "hooks" / name
        hook.write_text(HOOK.read_text())
        hook.chmod(0o755)
    for c in checks_:
        git(repo, "config", "--add", "lean-harness.check", c)
    git(repo, "config", "alias.land", cli.LAND)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "ruff").write_text(FAKE_RUFF.format(python=sys.executable))
    (bin_dir / "ruff").chmod(0o755)
    return {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }


def _commit(repo: Path, env: dict, name: str, text: str = "x\n") -> subprocess.CompletedProcess:
    (repo / name).write_text(text)
    git(repo, "add", name)
    return git(repo, "commit", "-q", "-m", name, check=False, env=env)


def _records(repo: Path) -> list[dict]:
    lines = (repo / ".git" / "lean-harness-tested").read_text().splitlines()
    return [json.loads(x) for x in lines]


def test_a_work_branch_commit_runs_only_lint_and_type(repo: Path, tmp_path: Path) -> None:
    env = _gate(repo, tmp_path, "ruff check .", "false")  # `false` would fail as a test check
    git(repo, "checkout", "-q", "-b", "work")
    p = _commit(repo, env, "b.txt")
    assert p.returncode == 0, p.stderr
    assert _records(repo)[-1]["full"] is False
    assert list(_records(repo)[-1]["failed"]) == ["ruff check ."]
    git(repo, "checkout", "-q", "main")
    ff = git(repo, "merge", "-q", "--ff-only", "work", check=False, env=env)
    assert ff.returncode != 0 and "git land" in ff.stderr  # tests have not run on that tree


def test_a_lint_error_that_head_does_not_have_blocks(repo: Path, tmp_path: Path) -> None:
    env = _gate(repo, tmp_path, "ruff check .")
    p = _commit(repo, env, "lint-error")
    assert p.returncode != 0 and "passes at HEAD and fails now" in p.stderr


def test_a_lint_error_already_at_head_does_not_block(repo: Path, tmp_path: Path) -> None:
    (repo / "lint-error").write_text("old\n")
    git(repo, "add", "lint-error")
    git(repo, "commit", "-q", "--no-verify", "-m", "old lint error")
    env = _gate(repo, tmp_path, "ruff check .")
    p = _commit(repo, env, "b.txt")
    assert p.returncode == 0, p.stderr
    assert "also fails at HEAD" in p.stderr
    # HEAD's failure is recorded, but the next commit does not rely on it: see the next test.
    head = [r for r in _records(repo) if not r["full"]]
    assert head and head[0]["failed"] == {"ruff check .": True}
    p = _commit(repo, env, "c.txt")
    assert p.returncode == 0, p.stderr
    log = (repo / ".git" / "lean-harness.log").read_text().splitlines()
    assert sum(json.loads(x).get("step") == "head" for x in log) == 2


def test_a_failure_recorded_in_a_broken_environment_excuses_nothing_later(
    repo: Path, tmp_path: Path
) -> None:
    library, check = tmp_path / "library", tmp_path / "check.sh"
    check.write_text(f"test -e {library} && ruff check .\n")
    env = _gate(repo, tmp_path, f"sh {check}")
    p = _commit(repo, env, "a.txt")
    assert p.returncode == 0 and "also fails at HEAD" in p.stderr
    library.touch()
    p = _commit(repo, env, "lint-error")
    assert p.returncode != 0 and "passes at HEAD and fails now" in p.stderr


def test_a_checkout_of_head_that_cannot_build_excuses_nothing(repo: Path, tmp_path: Path) -> None:
    (repo / ".gitignore").write_text("dist\n")
    git(repo, "add", ".gitignore")
    git(repo, "commit", "-q", "-m", "ignore")
    (repo / "dist").touch()
    check = tmp_path / "check.sh"
    check.write_text(
        "test -e dist || { echo error: failed to run custom build command; exit 101; }\nruff check .\n"
    )
    env = _gate(repo, tmp_path, f"sh {check}")
    p = _commit(repo, env, "lint-error")
    assert p.returncode != 0 and "could not run in the checkout of HEAD" in p.stderr
    assert "lean-harness.setup" in p.stderr


def test_land_merges_a_worktree_branch_through_the_full_checks(repo: Path, tmp_path: Path) -> None:
    env = _gate(repo, tmp_path, "ruff check .", "test ! -e broken")
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "work", str(wt))
    p = _commit(wt, env, "broken")  # only lint runs on the work branch
    assert p.returncode == 0, p.stderr
    land = git(wt, "land", check=False, env=env)
    assert land.returncode != 0 and "test ! -e broken" in land.stderr
    # The blocked merge is undone: other sessions share that checkout (a 0.3.0 run left it
    # mid-merge, and no session could land after that).
    assert git(repo, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode != 0
    assert git(repo, "status", "--porcelain").stdout == ""
    assert git(repo, "log", "--format=%s").stdout.split() == ["base"]
    git(wt, "rm", "-q", "broken")
    git(wt, "commit", "-q", "-m", "fix", env=env)
    land = git(wt, "land", check=False, env=env)
    assert land.returncode == 0, land.stderr
    assert git(repo, "log", "-1", "--format=%s").stdout.strip() == "Merge branch 'work'"
    assert not (repo / "broken").exists()


def test_a_conflicting_land_is_undone_and_says_how_to_resolve(repo: Path, tmp_path: Path) -> None:
    env = _gate(repo, tmp_path, "ruff check .")
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "work", str(wt))
    assert _commit(wt, env, "a.txt", "theirs\n").returncode == 0
    git(repo, "config", "lean-harness.check", "true")  # a cheap full check for main's own commit
    assert _commit(repo, env, "a.txt", "ours\n").returncode == 0
    land = git(wt, "land", check=False, env=env)
    assert land.returncode != 0 and "git merge main" in land.stderr
    assert git(repo, "rev-parse", "-q", "--verify", "MERGE_HEAD", check=False).returncode != 0
    assert (repo / "a.txt").read_text() == "ours\n"


def test_a_work_branch_commit_runs_the_test_files_it_changes(repo: Path, tmp_path: Path) -> None:
    env = _gate(repo, tmp_path, "pytest")
    bin_dir = tmp_path / "bin"
    (bin_dir / "pytest").write_text(
        f"#!{sys.executable}\nimport sys\nopen('{tmp_path}/args', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
        "bad = [a for a in sys.argv[1:] if a.startswith('test_bad.py')]\n"
        "print('FAILED test_bad.py::test_x - boom' if bad else '')\nsys.exit(1 if bad else 0)\n"
    )
    (bin_dir / "pytest").chmod(0o755)
    git(repo, "checkout", "-q", "-b", "work")
    assert _commit(repo, env, "notes.txt").returncode == 0  # no test file: pytest does not run
    assert not (tmp_path / "args").exists()
    p = _commit(repo, env, "test_ok.py", "def test_x():\n    pass\n")
    assert p.returncode == 0, p.stderr
    assert (tmp_path / "args").read_text().split()[-1] == "test_ok.py"
    assert "pytest" not in _records(repo)[-1]["failed"]  # a partial run is no baseline
    p = _commit(repo, env, "test_bad.py", "def test_x():\n    assert 0\n")
    assert p.returncode != 0 and "test_bad.py::test_x" in p.stderr


FAKE_VENV_PYTEST = (
    "#!{python}\nimport sys\n"
    "bad = [a for a in sys.argv[1:] if a.startswith('test_bad.py')]\n"
    "print('FAILED test_bad.py::test_x - boom' if bad else '')\nsys.exit(1 if bad else 0)\n"
)


def _venv_with_failing_test(repo: Path) -> None:
    """A test that already fails at HEAD, and CI's git-ignored `.venv/bin/pytest`."""
    (repo / ".gitignore").write_text(".venv/\n")
    (repo / "test_bad.py").write_text("def test_x():\n    assert 0\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "--no-verify", "-m", "a test that already fails")
    venv = repo / ".venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
    (venv / "bin" / "pytest").write_text(FAKE_VENV_PYTEST.format(python=sys.executable))
    (venv / "bin" / "pytest").chmod(0o755)


LINK_VENV = next(  # the README's own line, so an edit there is tested
    line.strip().split("lean-harness.setup ", 1)[1].strip("'")
    for line in (Path(__file__).parents[1] / "README.md").read_text().splitlines()
    if line.strip().startswith("git config lean-harness.setup 'ln -s")
)


def test_the_readme_setup_links_a_ci_venv_into_the_checkout_of_head(
    repo: Path, tmp_path: Path
) -> None:
    # CI makes `.venv` in an earlier step and runs `.venv/bin/pytest`; HEAD's checkout has no
    # git-ignored `.venv`. The README's setup line links ours; the hook itself never does.
    _venv_with_failing_test(repo)
    git(repo, "config", "lean-harness.setup", LINK_VENV)
    env = _gate(repo, tmp_path, ".venv/bin/pytest tests -q")
    git(repo, "checkout", "-q", "-b", "work")
    p = _commit(repo, env, "test_bad.py", "def test_x():\n    assert 0  # still\n")
    assert p.returncode == 0, p.stderr
    assert "also fail at HEAD" in p.stderr
    assert (repo / ".venv" / "bin" / "pytest").exists()  # removing HEAD's checkout left ours


def test_a_ci_venv_tool_missing_at_head_blocks_with_the_setup_pointer(
    repo: Path, tmp_path: Path
) -> None:
    # Without a setup command the tool exits 127 at HEAD; that is no result, so the gate blocks.
    _venv_with_failing_test(repo)
    env = _gate(repo, tmp_path, ".venv/bin/pytest -q")
    git(repo, "checkout", "-q", "-b", "work")
    p = _commit(repo, env, "test_bad.py", "def test_x():\n    assert 0  # still\n")
    assert p.returncode != 0
    assert "checkout of HEAD has no `.venv/bin/pytest`" in p.stderr
    assert "lean-harness.setup" in p.stderr


def test_a_lint_tool_missing_at_head_is_no_pass_for_a_regression(
    repo: Path, tmp_path: Path
) -> None:
    # A missing tool exits 127 at HEAD; read as "already fails at HEAD" it let lint errors in.
    (repo / ".gitignore").write_text("tools/bin/\n")
    (repo / "tools").mkdir()
    (repo / "tools" / "README").write_text("tracked\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "--no-verify", "-m", "tools")
    (repo / "tools" / "bin").mkdir()
    (repo / "tools" / "bin" / "lint").write_text(FAKE_RUFF.format(python=sys.executable))
    (repo / "tools" / "bin" / "lint").chmod(0o755)
    env = _gate(repo, tmp_path, "tools/bin/lint .")
    p = _commit(repo, env, "lint-error")
    assert p.returncode != 0 and "checkout of HEAD has no `tools/bin/lint`" in p.stderr


def test_a_command_with_variables_first_names_its_tool(repo: Path) -> None:
    git(repo, "config", "--add", "lean-harness.check", "PYTHONPATH=src/lib true")
    git(repo, "config", "--add", "lean-harness.check", "TZ=UTC .venv/bin/pytest -q")
    got = checks(repo)["checks"]
    assert "missing" not in got[0]  # the variable is not the tool
    assert got[1]["missing"] == ".venv/bin/pytest"


def test_a_ci_tool_missing_here_blocks_with_how_to_make_it(repo: Path, tmp_path: Path) -> None:
    env = _gate(repo, tmp_path, ".venv/bin/pytest tests -q")
    assert checks(repo)["checks"][0]["missing"] == ".venv/bin/pytest"
    assert any("! .venv/bin/pytest" in line for line in cli.describe(repo))
    git(repo, "checkout", "-q", "-b", "work")
    p = _commit(repo, env, "test_ok.py", "def test_x():\n    pass\n")
    assert p.returncode != 0
    assert "`.venv/bin/pytest` is not in this checkout" in p.stderr
    assert "exit 127" not in p.stderr


def test_a_shallow_clone_is_warned_about(repo: Path, tmp_path: Path) -> None:
    _commit(repo, os.environ.copy(), "second.txt")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", "--depth", "1", f"file://{repo}", str(clone))
    env = _gate(clone, tmp_path, "pytest")
    bin_dir = tmp_path / "bin"
    (bin_dir / "pytest").write_text(f"#!{sys.executable}\nimport sys\nsys.exit(0)\n")
    (bin_dir / "pytest").chmod(0o755)
    git(clone, "checkout", "-q", "-b", "work")
    p = _commit(clone, env, "test_new.py", "def test_x():\n    pass\n")
    assert p.returncode == 0, p.stderr
    assert "a shallow clone" in p.stderr


LINT_CI = "on: [push, pull_request]\njobs:\n  t:\n    steps:\n      - run: ruff check .\n"


def test_a_commit_cannot_drop_a_check_by_editing_the_ci_workflow(
    repo: Path, tmp_path: Path
) -> None:
    wf = repo / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text(LINT_CI)
    git(repo, "add", ".")
    git(repo, "commit", "-q", "--no-verify", "-m", "ci")
    env = _gate(repo, tmp_path)
    (wf / "ci.yml").write_text(LINT_CI.replace("ruff check .", "echo no lint"))
    git(repo, "add", ".github")
    p = _commit(repo, env, "lint-error")  # breaks the lint check and removes it in one commit
    assert p.returncode != 0 and "passes at HEAD and fails now" in p.stderr
    assert "checked with the ones HEAD has" in p.stderr


def _with_submodule(repo: Path, tmp_path: Path) -> None:
    """`sub` is a submodule whose commit holds data.txt; HEAD records it and has no gate record."""
    lib = tmp_path / "lib"
    git(tmp_path, "init", "-q", "-b", "main", str(lib))
    (lib / "data.txt").write_text("conformance data\n")
    git(lib, "add", ".")
    git(lib, "commit", "-q", "-m", "data")
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(lib), "sub")
    git(repo, "commit", "-q", "--no-verify", "-m", "add submodule")
    assert (repo / "sub" / "data.txt").exists()


def test_the_checkout_of_head_has_the_submodules_files(repo: Path, tmp_path: Path) -> None:
    """A temporary checkout used to leave submodules empty: a check that reads them failed at
    HEAD too, so a regression passed as "also fails at HEAD" (and pytest, which cannot collect,
    blocked every land in a repo with test data in a submodule)."""
    _with_submodule(repo, tmp_path)
    env = _gate(repo, tmp_path, "test -e sub/data.txt && test ! -e broken")
    p = _commit(repo, env, "broken")
    assert p.returncode != 0 and "passes at HEAD and fails now" in p.stderr
    log = [json.loads(x) for x in (repo / ".git" / "lean-harness.log").read_text().splitlines()]
    assert any(e.get("step") == "submodule" and e.get("path") == "sub" for e in log)


def test_a_staged_checkout_has_the_submodules_files(repo: Path, tmp_path: Path) -> None:
    _with_submodule(repo, tmp_path)
    env = _gate(repo, tmp_path, "test -e sub/data.txt")
    (repo / "a.txt").write_text("not staged\n")  # the checks run on a checkout of the staged files
    p = _commit(repo, env, "b.txt")
    assert p.returncode == 0, p.stderr
    assert "also fails at HEAD" not in p.stderr
    assert _records(repo)[-1]["failed"] == {"test -e sub/data.txt": False}
    log = [json.loads(x) for x in (repo / ".git" / "lean-harness.log").read_text().splitlines()]
    assert any(e.get("step") == "submodule" for e in log)


def test_a_worktree_branch_lands_when_tests_read_a_submodule(repo: Path, tmp_path: Path) -> None:
    """A session's worktree has no submodule files of its own; landing fills the checkout from
    the main one."""
    _with_submodule(repo, tmp_path)
    env = _gate(repo, tmp_path, "test -e sub/data.txt")
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "work", str(wt))
    assert not (wt / "sub" / "data.txt").exists()
    assert _commit(wt, env, "b.txt").returncode == 0
    land = git(wt, "land", check=False, env=env)
    assert land.returncode == 0, land.stderr
    assert (repo / "b.txt").exists()


def _ci(repo: Path, *steps: str) -> dict:
    """What the gate reads from a workflow with these steps (each the text after `- `)."""
    wf = repo / ".github" / "workflows"
    wf.mkdir(parents=True, exist_ok=True)
    body = "".join("      - " + s.replace("\n", "\n        ") + "\n" for s in steps)
    (wf / "ci.yml").write_text("on: push\njobs:\n  t:\n    steps:\n" + body)
    return checks(repo)


@pytest.mark.parametrize(
    ("command", "kind", "runs"),
    [
        ("uvx ruff check .", "lint", "uvx ruff check ."),
        ("uvx ruff@0.6.9 format --check .", "format", "uvx ruff@0.6.9 format --check ."),
        ("uv tool run mypy src", "type", "uv tool run mypy src"),
        ("uv run --group test pytest -q", "test", "uv run --frozen --group test pytest -q"),
        ("uv run --with pytest-cov pytest", "test", "uv run --frozen --with pytest-cov pytest"),
        ("uv run --python 3.12 -m pytest", "test", "uv run --frozen --python 3.12 -m pytest"),
        ("PYTHONPATH=src pytest", "test", "PYTHONPATH=src uv run --frozen pytest"),
        ("A='b c' uv run mypy .", "type", "A='b c' uv run --frozen mypy ."),
    ],
)
def test_more_ways_to_call_a_tool_are_read(repo: Path, command: str, kind: str, runs: str) -> None:
    (repo / "uv.lock").write_text("")
    got = _ci(repo, f"run: {command}")
    assert [(c["kind"], c["cmd"]) for c in got["checks"]] == [(kind, runs)]
    assert got["unread"] == []


def test_a_chain_of_checks_is_read_as_each_of_them(repo: Path) -> None:
    got = _ci(repo, "run: ruff check . && ruff format --check . && pytest")
    assert [(c["kind"], c["cmd"]) for c in got["checks"]] == [
        ("lint", "ruff check ."),
        ("format", "ruff format --check ."),
        ("test", "pytest"),
    ]


def test_init_names_the_ci_commands_the_gate_does_not_run_as_ci_does(repo: Path) -> None:
    got = _ci(
        repo,
        "run: pip install ruff pytest",
        "run: npm ci",
        "run: npm test",
        "run: uv run coverage run -m pytest",
        "run: cd backend && pytest",
        "run: PYTHONPATH=$PWD/src pytest",
        "run: pytest tests/unit",
        "run: pytest tests/integration",
        "run: pytest tests/unit",
        "run: npx eslint .\nworking-directory: web\nenv:\n  CI: 1",
    )
    assert [c["cmd"] for c in got["checks"]] == ["pytest tests/unit", "npx eslint ."]
    assert [(u["cmd"], u["why"]) for u in got["unread"]] == [
        ("npm test", "not run"),
        ("uv run coverage run -m pytest", "not run"),
        ("cd backend && pytest", "not run"),
        ("PYTHONPATH=$PWD/src pytest", "not run"),
        ("pytest tests/integration", "not run: one pytest command runs"),
        ("npx eslint .", "run without the step's working-directory, env"),
    ]
    shown = "\n".join(cli.describe(repo))
    assert "npm test  (not run)" in shown and "lean-harness.check" in shown
    git(repo, "config", "lean-harness.check", "npm test")  # the owner's own list: nothing to say
    assert checks(repo)["unread"] == []


def test_init_with_nothing_to_run_names_the_ci_commands_it_cannot_read(repo: Path) -> None:
    _ci(repo, "run: npm test")
    with pytest.raises(SystemExit, match="npm test"):
        cli.init(repo)


def test_a_variable_before_pytest_stays_a_variable(repo: Path, tmp_path: Path) -> None:
    """The gate rebuilds a pytest command; a quoted `'A=b c'` would be run as a program."""
    env = _gate(repo, tmp_path, "A='b c' pytest -x")
    (tmp_path / "bin" / "pytest").write_text(
        f'#!/bin/sh\necho "$A|$*" >> {tmp_path}/args\nexit 0\n'
    )
    (tmp_path / "bin" / "pytest").chmod(0o755)
    p = _commit(repo, env, "b.txt")
    assert p.returncode == 0, p.stderr
    assert (tmp_path / "args").read_text().startswith("b c|-q ")


def test_checks_of_one_kind_in_a_chain_stay_together(repo: Path) -> None:
    """Splitting `mypy src && mypy tests` would drop the second, since one type command runs."""
    (repo / "uv.lock").write_text("")
    got = _ci(repo, "run: mypy src && ruff check . && mypy tests && pytest a && pytest b")
    assert [(c["kind"], c["cmd"]) for c in got["checks"]] == [
        ("type", "uv run --frozen mypy src && uv run --frozen mypy tests"),
        ("lint", "uv run --frozen ruff check ."),
        ("test", "uv run --frozen pytest a"),
    ]
    assert [u["cmd"] for u in got["unread"]] == ["pytest b"]


@pytest.mark.parametrize(
    "command",
    [
        "uv run --python $V pytest",
        "uv run --python=${{matrix.python}} pytest",
        "uvx --python=${{matrix.python}} mypy .",
    ],
)
def test_a_command_the_shell_fills_in_before_the_tool_is_shown_not_run(
    repo: Path, command: str
) -> None:
    got = _ci(repo, "run: ruff check .", f"run: {command}")
    assert [c["cmd"] for c in got["checks"]] == ["ruff check ."]
    assert got["unread"] == [{"cmd": command, "why": "not run"}]


def test_a_variable_before_another_tool_leaves_it_a_check_on_every_commit(repo: Path) -> None:
    """Only a pytest command is rebuilt; the others reach the shell as they are."""
    git(repo, "config", "lean-harness.check", 'uv run --project "$PWD" ruff check .')
    (got,) = checks(repo)["checks"]
    assert (got["kind"], got["runs"]) == ("lint", "every commit")


@pytest.mark.parametrize("first", ["#!/usr/bin/env python3", "#!/no/such/python", "#!/bin/sh"])
def test_any_script_can_be_a_check_in_a_temporary_checkout(
    repo: Path, tmp_path: Path, first: str
) -> None:
    """The gate sets up Python for a check there; a check need not be Python, or even start."""
    env = _gate(repo, tmp_path, "mytool || true")
    (tmp_path / "bin" / "mytool").write_text(f"{first}\n")
    (tmp_path / "bin" / "mytool").chmod(0o755)
    (repo / "theirs.txt").write_text("x\n")
    p = _commit(repo, env, "b.txt")
    assert p.returncode == 0, p.stderr
    assert "the staged files" in p.stderr
