"""vitest, `node --test` and `cargo test` compared test by test, one command per runner, and what a
work-branch commit runs outside Python. node and cargo are the real ones; vitest is a stand-in that
writes the same JUnit file, since the real one needs a download."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from lean_harness import cli

HOOK = Path(__file__).resolve().parents[1] / "src" / "lean_harness" / "pre-commit"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
needs_cargo = pytest.mark.skipif(not shutil.which("cargo"), reason="cargo is not installed")

# In its test files `pass <name>` and `fail <name>` are the tests; `crash` ends the run without a
# report, `unhandled` is an error outside any test, `flaky` fails the first time only, `shifty` fails
# the first time and is an unhandled error after that, `shifty2` the other way round, and `place` fails
# under a name that holds the path of the checkout. As in the real one, a run that collects no file (those
# in e2e/ are not vitest's) writes no report.
FAKE_VITEST = """#!{python}
import os, sys
from pathlib import Path
from xml.sax.saxutils import quoteattr
args = sys.argv[1:]
with open({log!r}, "a") as f:
    f.write(" ".join(a for a in args if "outputFile" not in a) + " CI=" + os.environ.get("CI", "") + "\\n")
words = [a for a in args if not a.startswith("-") and a != "run"]
files = [p for p in sorted(Path(".").rglob("*.test.ts")) if p.parts[0] != "e2e" and (not words or any(w in str(p) for w in words))]
cases, failed, unhandled = [], 0, False
for path in files:
    for line in path.read_text().splitlines():
        how, _, name = line.partition(" ")
        if how == "crash":
            sys.exit("Startup Error")
        if how == "place":
            how, name = "fail", os.getcwd() + "/" + name
        if how in ("flaky", "shifty", "shifty2"):
            now, later = {{
                "flaky": ("fail", "pass"),
                "shifty": ("fail", "unhandled"),
                "shifty2": ("unhandled", "fail"),
            }}[how]
            how = later if os.path.exists({log!r} + ".flaky") else now
            open({log!r} + ".flaky", "w").close()
        unhandled |= how == "unhandled"
        failed += how == "fail"
        if how in ("pass", "fail"):
            body = "<failure/>" if how == "fail" else ""
            cases.append(f"<testcase classname={{quoteattr(str(path))}} name={{quoteattr(name)}}>{{body}}</testcase>")
if unhandled:
    print("Unhandled Errors")
if not files:
    print("No test files found, exiting with code", int("--passWithNoTests" not in args))
    sys.exit("--passWithNoTests" not in args)
report = next(a.split("=", 1)[1] for a in args if a.startswith("--outputFile.junit="))
Path(report).write_text("<testsuites><testsuite>" + "".join(cases) + "</testsuite></testsuites>")
sys.exit(1 if failed or unhandled else 0)
"""


class Repo:
    def __init__(self, tmp_path: Path) -> None:
        self.dir = tmp_path / "repo"
        self.log = tmp_path / "vitest.log"
        bin_ = tmp_path / "bin"
        bin_.mkdir()
        (bin_ / "vitest").write_text(FAKE_VITEST.format(python=sys.executable, log=str(self.log)))
        (bin_ / "vitest").chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "NODE_"))}
        self.env["PATH"] = f"{bin_}{os.pathsep}{self.env['PATH']}"
        self.git("init", "-q", "-b", "main", str(self.dir), cwd=tmp_path)

    def git(self, *args: str, cwd: Path | None = None, check: bool = True):
        return subprocess.run(
            [*GIT, *args],
            cwd=cwd or self.dir,
            env=self.env,
            capture_output=True,
            text=True,
            check=check,
        )

    def write(self, files: dict[str, str | None]) -> None:
        for name, text in files.items():
            path = self.dir / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        self.git("add", "-A")

    def base(self, files: dict[str, str | None], *commands: str) -> Repo:
        """The first commit, made without the gate; then the hooks and the checks."""
        self.write(files)
        self.git("commit", "-q", "-m", "base")
        for name in cli.HOOKS:
            hook = self.dir / ".git" / "hooks" / name
            hook.write_text(HOOK.read_text())
            hook.chmod(0o755)
        self.git("config", "alias.land", cli.LAND)
        for c in commands:
            self.git("config", "--add", "lean-harness.check", c)
        return self

    def commit(self, files: dict[str, str | None], message: str = "change") -> tuple[int, str]:
        self.write(files)
        p = self.git("commit", "-q", "-m", message, check=False)
        return p.returncode, p.stderr

    def checks(self) -> dict:
        """What the gate says it runs, as `init` asks for it."""
        p = subprocess.run(
            [sys.executable, str(HOOK), "checks"],
            cwd=self.dir,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(p.stdout)

    def runs(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


VITEST = "vitest run"


def test_a_vitest_regression_blocks_on_main_while_another_test_already_fails(repo: Repo) -> None:
    repo.base({"a.test.ts": "fail old\npass good one\n", "b.test.ts": "pass b\n"}, VITEST)
    rc, err = repo.commit({"b.test.ts": "fail b\n"})
    assert rc == 1 and "b.test.ts::b" in err
    assert "a.test.ts::old" not in err  # HEAD fails it too
    rc, err = repo.commit({"b.test.ts": "pass b\npass c\n"})
    assert rc == 0 and "1 test(s) also fail at HEAD: a.test.ts::old" in err


def test_a_failure_with_a_name_that_already_fails_is_still_new(repo: Repo) -> None:
    repo.base({"a.test.ts": "fail works\npass works\n"}, VITEST)
    rc, err = repo.commit({"a.test.ts": "fail works\nfail works\n"})
    assert rc == 1 and "a.test.ts::works (2)" in err


def test_a_work_branch_commit_runs_the_vitest_files_it_changes(repo: Repo) -> None:
    repo.base({"a.test.ts": "pass a\n", "b.test.ts": "pass b\n", "x.ts": "1\n"}, VITEST)
    repo.git("checkout", "-q", "-b", "work")
    rc, err = repo.commit({"a.test.ts": "fail a\n"})
    assert rc == 1 and "a.test.ts::a" in err
    assert all("a.test.ts" in r and "b.test.ts" not in r for r in repo.runs())
    rc, err = repo.commit({"a.test.ts": "pass a\npass more\n"})
    assert rc == 0, err
    before = repo.runs()
    assert repo.commit({"x.ts": "2\n"})[0] == 0 and repo.runs() == before  # no test file: no run


def test_a_changed_file_that_vitest_does_not_collect_is_named_and_does_not_block(
    repo: Repo,
) -> None:
    repo.base({"a.test.ts": "pass a\n"}, VITEST)
    repo.git("checkout", "-q", "-b", "work")
    said = "1 changed test file(s) are not among vitest's, so nothing ran them: e2e/x.test.ts"
    rc, err = repo.commit({"e2e/x.test.ts": "one\n"})
    assert rc == 0 and said in err
    rc, err = repo.commit({"e2e/x.test.ts": "two\n", "a.test.ts": "pass a\npass b\n"})
    assert rc == 0 and said in err
    rc, err = repo.commit({"e2e/x.test.ts": "three\n", "a.test.ts": "fail a\n"})
    assert rc == 1 and "a.test.ts::a" in err


def test_a_renamed_vitest_file_keeps_its_old_failures(repo: Repo) -> None:
    text = "fail old\n" + "".join(f"pass t{n}\n" for n in range(20))
    repo.base({"a.test.ts": text}, VITEST)
    rc, err = repo.commit({"a.test.ts": None, "moved.test.ts": text})
    assert rc == 0 and "also fail at HEAD: moved.test.ts::old" in err


def test_a_flaky_vitest_test_does_not_block(repo: Repo) -> None:
    repo.base({"a.test.ts": "pass a\n"}, VITEST)
    rc, err = repo.commit({"a.test.ts": "flaky a\n"})
    assert rc == 0 and "1 flaky failure(s) passed on re-run" in err


@pytest.mark.parametrize(
    ("how", "named"), [("shifty", "names no failing test"), ("shifty2", "b.test.ts::b")]
)
def test_a_failure_that_changes_its_form_on_the_rerun_is_not_flaky(
    repo: Repo, how: str, named: str
) -> None:
    repo.base({"a.test.ts": "fail old\n", "b.test.ts": "pass b\n"}, VITEST)
    rc, err = repo.commit({"b.test.ts": f"{how} b\n"})
    assert rc == 1 and named in err


def test_a_command_with_a_shell_variable_is_not_rebuilt(repo: Repo) -> None:
    """Quoted, `$PORTX` would reach the re-run and HEAD as text, and the suite would fail there too."""
    repo.base({"a.test.ts": "pass a\n"}, 'API=$PORTX vitest run "--outputFile.junit=$REPORT"')
    repo.env.update(PORTX="1", REPORT=str(repo.log.parent / "report.xml"))
    rc, err = repo.commit({"a.test.ts": "fail a\n"})
    assert rc == 1 and "passes at HEAD and fails now" in err


@pytest.mark.parametrize(
    "option",
    [
        "--testTimeout 10000",
        "--exclude e2e",
        "--future e2e",
        "--project dev",
        "-t run",
        "--coverage --coverage.include e2e",
        ".",
        "src",
    ],
)
def test_the_value_of_an_option_does_not_leave_out_a_changed_file(repo: Repo, option: str) -> None:
    repo.base({"src/a.test.ts": "pass a\n", "e2e/x.txt": "x\n"}, f"vitest run {option}")
    repo.git("checkout", "-q", "-b", "work")
    rc, err = repo.commit({"src/a.test.ts": "fail a\n"})
    assert rc == 1 and "src/a.test.ts::a" in err


def test_merging_main_into_a_work_branch_passes_what_main_already_fails(repo: Repo) -> None:
    """Both for tests and for whole commands, but not what only the merge breaks."""
    lint = "ruff check ."
    ruff = repo.log.parent / "bin" / "ruff"
    ruff.write_text("#!/bin/sh\ntest ! -e lint-error\n")
    ruff.chmod(0o755)
    repo.base({"a.test.ts": "pass a\n"}, VITEST, lint)
    repo.git("checkout", "-q", "-b", "work")
    assert repo.commit({"w.txt": "w\n"})[0] == 0
    repo.git("config", "lean-harness.branch", "elsewhere")  # main moves here as on a server
    repo.git("checkout", "-q", "main")
    repo.write({"m.test.ts": "fail m\n", "lint-error": "x\n"})
    repo.git("commit", "-q", "--no-verify", "-m", "red main")
    repo.git("checkout", "-q", "work")
    p = repo.git("merge", "--no-edit", "main", check=False)
    assert p.returncode != 0 and "m.test.ts::m" in p.stderr  # not the protected branch
    repo.git("merge", "--abort")
    repo.git("config", "lean-harness.branch", "main")
    p = repo.git("merge", "--no-edit", "main", check=False)
    assert p.returncode == 0, p.stderr
    assert "1 test(s) also fail at HEAD or on main: m.test.ts::m" in p.stderr
    # A merge that stopped is finished with `git commit`; there a new failure still blocks
    repo.git("reset", "-q", "--hard", "HEAD~1")
    repo.git("merge", "--no-commit", "--no-ff", "main")
    rc, err = repo.commit({"n.test.ts": "fail n\n"})
    assert rc == 1 and "n.test.ts::n" in err and "m.test.ts::m" not in err


def test_output_that_is_not_utf8_does_not_stop_the_gate(repo: Repo) -> None:
    repo.base({"a.txt": "a\n"}, "printf '\\377'")
    assert repo.commit({"a.txt": "b\n"})[0] == 0


def test_a_run_without_a_readable_result_blocks_also_when_head_has_none(repo: Repo) -> None:
    repo.base({"a.test.ts": "crash\n"}, VITEST)
    rc, err = repo.commit({"b.test.ts": "pass b\n"})
    assert rc == 1 and "did not run to the end" in err and "Startup Error" in err


def test_a_run_that_fails_without_a_failing_test_blocks(repo: Repo) -> None:
    """An error outside any test, also while another test already fails at HEAD."""
    repo.base({"a.test.ts": "fail old\n", "b.test.ts": "pass b\n"}, VITEST)
    rc, err = repo.commit({"b.test.ts": "pass b\nunhandled\n"})
    assert rc == 1 and "names no failing test" in err and "Unhandled Errors" in err


def test_the_gate_replaces_reporters_and_stop_early_options_of_ci(repo: Repo) -> None:
    repo.base(
        {"src/a.test.ts": "fail a\n", "b.test.ts": "pass b\n"},
        "vitest run src --bail=1 --reporter dot --config vite.config.ts --coverage",
    )
    rc, err = repo.commit({"src/c.test.ts": "fail c\n"})
    assert rc == 1 and "src/c.test.ts::c" in err
    first, second = repo.runs()[:2]
    assert first.endswith("CI=true") and second.endswith("CI=true")
    assert "bail" not in first and "dot" not in first and "--coverage " in first + " "
    # The re-run takes only the failing files, and keeps the config
    assert "src/a.test.ts src/c.test.ts" in second and "--config vite.config.ts" in second
    assert " src " not in second and "--coverage " not in second


@pytest.mark.parametrize("command", ["vitest run | cat", "vitest run && true", "vitest bench"])
def test_a_command_the_gate_cannot_add_to_passes_or_fails_as_a_whole(
    repo: Repo, command: str
) -> None:
    repo.base({"a.txt": "a\n"}, command)
    assert repo.checks()["checks"][0]["runs"] == ("on the protected branch and when a branch lands")


NODE = "node --test web/*.test.js"
JS = "const {test, describe} = require('node:test'); const assert = require('assert');\n"


@needs_node
def test_a_node_regression_blocks_while_another_test_already_fails(repo: Repo) -> None:
    old = JS + "test('works', () => assert(0));\n"
    good = (
        JS + "describe('group', () => { test('works', () => assert(1)); });\n"
        "test('parent', async (t) => { await t.test('child', () => {}); assert(1); });\n"
    )
    repo.base({"web/a.test.js": old, "web/b.test.js": good}, NODE)
    rc, err = repo.commit({"web/b.test.js": good.replace("assert(1)", "assert(0)")})
    assert rc == 1, err
    assert "2 test(s) fail" in err
    assert "web/b.test.js::group > works" in err
    assert "web/b.test.js::parent" in err  # fails itself, after its subtest passed
    rc, err = repo.commit({"web/b.test.js": good + "test('new', () => {});\n"})
    assert rc == 0 and "also fail at HEAD: web/a.test.js::works" in err


@needs_node
def test_a_work_branch_commit_runs_the_node_test_files_it_changes(repo: Repo) -> None:
    repo.base({"web/a.test.js": JS + "test('a', () => {});\n"}, NODE)
    repo.git("checkout", "-q", "-b", "work")
    broken = JS + "test('b', () => assert(0));\n"
    rc, err = repo.commit({"web/b.test.js": broken})
    assert rc == 1 and "web/b.test.js::b" in err, err
    # Outside the files CI's command names, a changed file is not one of its tests
    rc, err = repo.commit({"web/b.test.js": None, "other/b.test.js": broken})
    assert rc == 0 and "no tests" in err


@needs_node
@pytest.mark.parametrize(
    ("command", "name", "runs"),
    [
        ("node --test 'web/**/*.test.js'", "web/b.test.js", True),
        ("node --test 'web/**/*.test.js'", "web/deep/er/b.test.js", True),
        ("node --test 'web/*.{js,mjs}'", "web/b.mjs", True),
        ("node --test web/*.js", "web/b.js", True),  # what the shell makes of it, without `.test.`
        ("node --test web/*.js", "web/deep/b.js", False),
        ("node --test", "src/b.test.js", True),
        ("node --test", "test/b.js", True),
        ("node --test", "src/b.test.tsx", False),  # vitest's: node cannot load it
        ("node --test", "test/[id].test.js", True),  # node reads the name as a pattern
        (
            "node --test --experimental-test-coverage --test-coverage-include 'src/*.js'",
            "b.test.js",
            True,
        ),
        ("node --test-concurrency 1 --test", "src/b.test.js", True),
    ],
)
def test_a_changed_node_test_is_found_as_node_finds_it(
    repo: Repo, command: str, name: str, runs: bool
) -> None:
    repo.base({"web/a.test.js": JS + "test('a', () => {});\n"}, command)
    repo.git("checkout", "-q", "-b", "work")
    broken = "import test from 'node:test'; test('b', () => { throw 1; });\n"
    rc, err = repo.commit(
        {name: broken if name.endswith("mjs") else JS + "test('b', () => assert(0));\n"}
    )
    assert (rc, f"{name}::b" in err) == ((1, True) if runs else (0, False)), err


@needs_node
def test_an_old_failure_named_by_its_place_is_old(repo: Repo) -> None:
    """In node a hook outside any test fails under the path of its file, which differs per checkout."""
    hook = (
        JS + "require('node:test').after(() => { throw new Error('x'); });\ntest('a', () => {});\n"
    )
    repo.base({"web/a.test.js": hook, "a.test.ts": "place a\n"}, NODE, VITEST)
    rc, err = repo.commit({"b.txt": "b\n"})
    assert rc == 0 and err.count("also fail at HEAD") == 2, err


@needs_node
def test_a_test_that_is_flaky_at_head_is_not_recorded_as_failing_there(repo: Repo) -> None:
    """The failure of `a` makes the gate run HEAD twice. `b` fails there the first time only and `c` the
    second time only. Their later regressions must block."""
    count = repo.log.parent / "head-runs"
    a = JS + "test('a', () => assert(0));\n"
    b = (
        JS + "const fs = require('fs'); const count = " + json.dumps(str(count)) + ";\n"
        "let n = 0;\n"
        f"if (process.cwd() !== {json.dumps(str(repo.dir))}) {{\n"
        "  n = fs.existsSync(count) ? 2 : 1; fs.writeFileSync(count, '');\n}\n"
        "test('b', () => assert(n !== 1));\ntest('c', () => assert(n !== 2));\n"
    )
    repo.base({"web/a.test.js": a, "web/b.test.js": b}, NODE)
    broken = JS + "test('b', () => assert(0));\ntest('c', () => assert(0));\n"
    rc, err = repo.commit({"web/b.test.js": broken})
    assert rc == 1 and "web/b.test.js::b" in err and "web/b.test.js::c" in err, err
    assert "web/a.test.js::a" not in err


LIB = "pub fn two() -> i32 { 2 }\n"
UNIT = "#[cfg(test)]\nmod tests { #[test] fn works() { assert_eq!(super::two(), 2); } }\n"


def _crate(repo: Repo, tests: dict[str, str], *commands: str) -> Repo:
    manifest = '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n'
    lock = 'version = 3\n\n[[package]]\nname = "demo"\nversion = "0.1.0"\n'
    files = {"Cargo.toml": manifest, "Cargo.lock": lock, ".gitignore": "target\n", **tests}
    return repo.base(files, *(commands or ("cargo test --offline",)))


@needs_cargo
def test_a_cargo_regression_blocks_while_another_test_already_fails(repo: Repo) -> None:
    """The old failure comes first, in a target of its own: cargo would stop there."""
    old = "#[test]\nfn works() { panic!() }\n"
    good = "#[test]\nfn works() {}\n#[test]\nfn dies() {}\n"
    _crate(repo, {"src/lib.rs": LIB + UNIT, "tests/a.rs": old, "tests/b.rs": good})
    rc, err = repo.commit({"tests/b.rs": good.replace("works() {}", "works() { panic!() }")})
    assert rc == 1 and "--test b::works" in err and "--test a::works" not in err
    rc, err = repo.commit(
        {"tests/b.rs": good.replace("dies() {}", "dies() { std::process::abort() }")}
    )
    assert rc == 1 and "--test b::(did not finish)" in err
    rc, err = repo.commit({"tests/b.rs": good + "#[test]\nfn more() {}\n"})
    assert rc == 0 and "also fail at HEAD: --test a::works" in err


def test_a_killed_cargo_run_is_no_result(repo: Repo, tmp_path: Path) -> None:
    """It printed the old failure before it was killed, and that is not all there is to see."""
    cargo = tmp_path / "bin" / "cargo"
    old = "failures:\n    old\n\ntest result: FAILED. 0 passed; 1 failed\n"
    cargo.write_text(
        f"#!/bin/sh\ncat <<'END'\n{old}error: test failed, to rerun pass `--test a`\nEND\n"
        "test -e big && kill -9 $$\nexit 101\n"
    )
    cargo.chmod(0o755)
    repo.base({"a.txt": "a\n"}, "cargo test")
    rc, err = repo.commit({"b.txt": "b\n"})
    assert rc == 0 and "also fail at HEAD: --test a::old" in err
    rc, err = repo.commit({"big": "x\n"})
    assert rc == 1 and "did not run to the end" in err


@needs_cargo
@pytest.mark.parametrize(
    "options", ["-q", "-- --test-threads=1", "-- --nocapture --test-threads=1"]
)
def test_a_crash_is_seen_however_cargo_prints_it(repo: Repo, options: str) -> None:
    old = "#[test]\nfn old() { panic!() }\n"
    good = "#[test]\nfn dies() {}\n"
    _crate(
        repo,
        {"src/lib.rs": LIB, "tests/a.rs": old, "tests/b.rs": good},
        f"cargo test --offline {options}",
    )
    rc, err = repo.commit({"tests/b.rs": good.replace("{}", "{ std::process::abort() }")})
    assert rc == 1 and "--test b::(did not finish)" in err and "--test a::old" not in err


@needs_cargo
def test_checkouts_that_share_a_cargo_target_folder_test_their_own_code(
    repo: Repo, tmp_path: Path
) -> None:
    """A build of HEAD that is newer than the edit: cargo took it for the edit's own."""
    repo.env["CARGO_TARGET_DIR"] = str(tmp_path / "shared")
    _crate(repo, {"src/lib.rs": LIB + UNIT})
    repo.git("worktree", "add", "-q", "--detach", str(tmp_path / "other"))
    repo.write({"src/lib.rs": LIB.replace("2 }", "3 }") + UNIT})
    subprocess.run(
        ["cargo", "test", "-q", "--offline"],
        cwd=tmp_path / "other",
        env=repo.env,
        capture_output=True,
        check=True,
    )
    for _ in range(2):  # the gate's own build of HEAD comes between the two
        rc, err = repo.commit({})
        assert rc == 1 and "--lib::tests::works" in err


@needs_cargo
def test_the_build_of_a_landing_is_not_in_the_checkout(repo: Repo) -> None:
    """A linter that scans the checkout would find it, and fail in every landing."""
    files = {
        "src/lib.rs": LIB + UNIT,
        "Cargo.toml": '[package]\nname = "demo"\nversion = "0.1.0"\n',
    }
    repo.base(files, "cargo test", "test -z \"$(find . -name '.rustc_info.json')\"")
    repo.git("checkout", "-q", "-b", "work")
    assert repo.commit({"w.txt": "w\n"})[0] == 0
    p = repo.git("land", "--check", check=False)
    assert p.returncode == 0, p.stderr


@needs_cargo
def test_a_renamed_cargo_test_file_keeps_its_old_failures(repo: Repo) -> None:
    old = "#[test]\nfn old() { panic!() }\n"
    _crate(repo, {"src/lib.rs": LIB, "tests/a.rs": old})
    rc, err = repo.commit({"tests/a.rs": None, "tests/moved.rs": old})
    assert rc == 0 and "also fail at HEAD: --test moved::old" in err


@needs_cargo
def test_code_that_does_not_compile_blocks(repo: Repo) -> None:
    _crate(repo, {"src/lib.rs": LIB + UNIT})
    rc, err = repo.commit({"src/lib.rs": LIB.replace("2 }", "nope }") + UNIT})
    assert rc == 1 and "did not run to the end" in err and "nope" in err


def test_cargo_checks_run_on_a_work_branch_only_when_rust_files_change(
    repo: Repo, tmp_path: Path
) -> None:
    cargo = tmp_path / "bin" / "cargo"
    cargo.write_text(f"#!/bin/sh\necho \"$@\" >> '{repo.log}'\n")
    cargo.chmod(0o755)
    repo.base({"a.ts": "1\n", "src/lib.rs": LIB}, "cargo clippy", "cargo fmt --check", "cargo test")
    repo.git("checkout", "-q", "-b", "work")
    assert repo.commit({"a.ts": "2\n"})[0] == 0 and repo.runs() == []
    assert repo.commit({"src/lib.rs": LIB + "\n"})[0] == 0
    assert repo.runs() == ["clippy", "fmt --check"]  # the tests run when the branch lands
    repo.git("rm", "-q", "src/lib.rs")
    assert repo.commit({})[0] == 0 and len(repo.runs()) == 4  # a removed file is a change too


def test_a_chain_that_starts_with_cargo_runs_on_every_commit(repo: Repo) -> None:
    """Skipping it when no Rust file changed would skip the other command too."""
    repo.base({"a.ts": "1\n"}, "cargo fmt --check && prettier --check .")
    assert repo.checks()["checks"][0]["runs"] == "every commit"


def test_one_command_per_test_runner_is_read_from_ci(repo: Repo) -> None:
    steps = [
        "pnpm exec vitest run",
        "cargo test",
        "node --test web/*.js",
        "vitest run extra",
        "node a.js --test",
        "npx jest --shard=${{ matrix.n }}/2",
    ]
    text = "on: push\njobs:\n  t:\n    steps:\n" + "".join(f"      - run: {s}\n" for s in steps)
    repo.base({".github/workflows/ci.yml": text})
    found = repo.checks()
    assert [c["cmd"] for c in found["checks"]] == steps[:3]
    assert found["unread"] == [
        {"cmd": steps[3], "why": "not run: one vitest command runs"},
        {"cmd": steps[5], "why": "not run"},  # CI fills in the shard; here it would be an error
    ]


def test_a_landing_blocks_when_a_merge_on_the_branch_lost_tests_of_main(repo: Repo) -> None:
    """`git checkout --ours` in a conflict: no commit's own check compares the result with main."""
    repo.base({"a.test.ts": "it('a')\n"}, "true")
    repo.git("checkout", "-q", "-b", "work")
    assert repo.commit({"a.test.ts": "it('a')\nit('mine')\n"})[0] == 0
    repo.git("checkout", "-q", "main")
    assert repo.commit({"a.test.ts": "it('a')\nit('x')\nit('y')\n"})[0] == 0
    repo.git("checkout", "-q", "work")
    assert repo.git("merge", "main", check=False).returncode == 1
    repo.git("checkout", "--ours", "a.test.ts")
    assert repo.commit({}, "merge")[0] == 0
    p = repo.git("land", "--check", check=False)
    assert p.returncode == 1 and "a.test.ts: 3 test(s) that run at HEAD, 2 now" in p.stderr
    repo.git("commit", "-q", "--allow-empty", "-m", "agreed\n\nRemoves-test: a.test.ts::y")
    p = repo.git("land", "--check", check=False)
    assert p.returncode == 0, p.stderr


def test_a_landing_does_not_overwrite_an_ignored_file(repo: Repo, tmp_path: Path) -> None:
    repo.base({".gitignore": "out/\n"}, "true")
    (repo.dir / "out").mkdir()
    (repo.dir / "out" / "x").write_text("mine\n")
    wt = tmp_path / "wt"
    repo.git("worktree", "add", "-q", "-b", "work", str(wt))
    (wt / "out").mkdir()
    (wt / "out" / "x").write_text("theirs\n")
    repo.git("add", "-f", "out/x", cwd=wt)
    repo.git("commit", "-q", "-m", "x", cwd=wt)
    p = repo.git("land", cwd=wt, check=False)
    assert p.returncode == 1 and "could not take the merge" in p.stderr
    assert (repo.dir / "out" / "x").read_text() == "mine\n"
