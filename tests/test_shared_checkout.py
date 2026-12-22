"""Sessions that share one checkout: what another session stages while the gate runs is neither
committed untested nor lost. Checks here are shell commands that play the other session."""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from lean_harness import cli

HOOK = Path(__file__).resolve().parents[1] / "src" / "lean_harness" / "pre-commit"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*GIT, *args], cwd=repo, env=ENV, capture_output=True, text=True, check=check
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    git(tmp_path, "init", "-q", "-b", "main", str(r))
    for name in ("mine.txt", "theirs.txt"):
        (r / name).write_text("base\n")
    git(r, "add", ".")
    git(r, "commit", "-q", "-m", "base")
    for name in cli.HOOKS:
        hook = r / ".git" / "hooks" / name
        hook.write_text(HOOK.read_text())
        hook.chmod(0o755)
    git(r, "config", "alias.land", cli.LAND)
    return r


def _check(repo: Path, command: str) -> None:
    git(repo, "config", "lean-harness.check", command)


def _work_branch(repo: Path, tmp_path: Path, name: str = "work.txt", text: str = "work\n") -> Path:
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "work", str(wt))
    (wt / name).write_text(text)
    git(wt, "add", name)
    git(wt, "commit", "-q", "--no-verify", "-m", "work")
    return wt


def _other_session(repo: Path, then: str, git_args: str = "add theirs.txt") -> str:
    """A check during which another session edits theirs.txt in `repo` and runs git there."""
    return f"echo 'their work' > '{repo}/theirs.txt'; git -C '{repo}' {git_args}; {then}"


def test_a_file_staged_during_the_checks_is_not_committed_untested(repo: Path) -> None:
    _check(repo, _other_session(repo, "true"))
    (repo / "mine.txt").write_text("mine\n")
    git(repo, "add", "mine.txt")
    p = git(repo, "commit", "-q", "-m", "mine", check=False)
    assert p.returncode != 0 and "changed while the checks ran" in p.stderr
    assert "theirs.txt" in p.stderr and "mine.txt" not in p.stderr
    assert git(repo, "log", "--format=%s").stdout.split() == ["base"]
    tested = repo / ".git" / "lean-harness-tested"
    tree = git(repo, "write-tree").stdout.strip()
    assert not tested.exists() or tree not in tested.read_text()  # not recorded as tested
    assert (repo / "theirs.txt").read_text() == "their work\n"


def test_naming_the_files_commits_past_another_sessions_add(repo: Path) -> None:
    """What the block tells the agent to do: `git commit <files>` has an index of its own, and
    keeps the shared one locked meanwhile, so the other session's `git add` waits its turn."""
    _check(repo, _other_session(repo, "true"))
    (repo / "mine.txt").write_text("mine\n")
    p = git(repo, "commit", "-q", "-m", "mine", "mine.txt", check=False)
    assert p.returncode == 0, p.stderr
    assert git(repo, "show", "--name-only", "--format=").stdout.split() == ["mine.txt"]
    assert (repo / "theirs.txt").read_text() == "their work\n"


@pytest.mark.parametrize("passes", [True, False])
def test_land_keeps_what_another_session_stages_during_the_checks(
    repo: Path, tmp_path: Path, passes: bool
) -> None:
    wt = _work_branch(repo, tmp_path)
    _check(repo, _other_session(repo, "true" if passes else "test ! -e work.txt"))
    p = git(wt, "land", check=False)
    assert (p.returncode == 0) is passes, p.stderr
    assert (repo / "theirs.txt").read_text() == "their work\n"
    assert git(repo, "diff", "--cached", "--name-only").stdout.split() == ["theirs.txt"]
    assert (repo / "work.txt").exists() is passes
    if passes:  # only the branch landed
        assert git(repo, "diff", "--name-only", "HEAD~1", "HEAD").stdout.split() == ["work.txt"]


def test_the_main_checkout_does_not_change_while_a_landing_is_checked(
    repo: Path, tmp_path: Path
) -> None:
    wt = _work_branch(repo, tmp_path)
    seen = tmp_path / "seen"
    _check(repo, f"ls '{repo}' > '{seen}'; git -C '{repo}' status --porcelain >> '{seen}'")
    p = git(wt, "land", check=False)
    assert p.returncode == 0, p.stderr
    assert seen.read_text().split() == ["mine.txt", "theirs.txt"]
    assert (repo / "work.txt").exists()
    assert len(git(repo, "worktree", "list").stdout.splitlines()) == 2  # ours is removed


def test_land_stops_before_the_checks_when_the_branch_changes_a_file_edited_on_main(
    repo: Path, tmp_path: Path
) -> None:
    wt = _work_branch(repo, tmp_path, "theirs.txt")
    _check(repo, f"touch '{tmp_path}/ran'")
    (repo / "theirs.txt").write_text("unsaved\n")
    p = git(wt, "land", check=False)
    assert p.returncode != 0 and "theirs.txt" in p.stderr
    assert not (tmp_path / "ran").exists()
    assert (repo / "theirs.txt").read_text() == "unsaved\n"


def test_land_changes_nothing_when_such_an_edit_comes_during_the_checks(
    repo: Path, tmp_path: Path
) -> None:
    wt = _work_branch(repo, tmp_path, "theirs.txt")
    _check(repo, _other_session(repo, "true", "status"))
    p = git(wt, "land", check=False)
    assert p.returncode != 0 and "The checks passed" in p.stderr
    assert (repo / "theirs.txt").read_text() == "their work\n"
    assert git(repo, "log", "--format=%s").stdout.split() == ["base"]


def test_land_merges_again_when_main_moved_during_the_checks(repo: Path, tmp_path: Path) -> None:
    """The other session's commit was tested in its own right; the merge of both was not."""
    wt = _work_branch(repo, tmp_path)
    once = tmp_path / "once"
    their_commit = (
        "-c user.name=o -c user.email=o@localhost -c core.hooksPath=/dev/null commit -qam theirs"
    )
    _check(
        repo,
        f"test -e '{once}' || {{ touch '{once}'; {_other_session(repo, 'true', their_commit)}; }}",
    )
    p = git(wt, "land", check=False)
    assert p.returncode == 0, p.stderr
    assert "moved while the checks ran" in p.stderr
    assert git(repo, "show", "HEAD:theirs.txt").stdout == "their work\n"
    assert git(repo, "show", "HEAD:work.txt").stdout == "work\n"
    tested = (repo / ".git" / "lean-harness-tested").read_text().splitlines()
    tree = git(repo, "rev-parse", "HEAD^{tree}").stdout.strip()
    assert {"tree": tree, "full": True} in [
        {k: r[k] for k in ("tree", "full")} for r in map(json.loads, tested)
    ]


def test_land_prepares_its_checkout_with_the_setup_command(repo: Path, tmp_path: Path) -> None:
    """The merge is checked in a fresh checkout, which has nothing git-ignored in it."""
    (repo / ".git" / "info" / "exclude").write_text("tools/\n")
    wt = _work_branch(repo, tmp_path)
    (repo / "tools").mkdir()
    (repo / "tools" / "lint").write_text("#!/bin/sh\nexit 0\n")
    (repo / "tools" / "lint").chmod(0o755)
    _check(repo, "tools/lint")
    p = git(wt, "land", check=False)
    assert p.returncode != 0 and "lean-harness.setup" in p.stderr
    git(repo, "config", "lean-harness.setup", f"cp -r '{repo}/tools' tools")
    p = git(wt, "land", check=False)
    assert p.returncode == 0, p.stderr


def test_landing_a_branch_that_is_already_in_says_so(repo: Path, tmp_path: Path) -> None:
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "work", str(wt))
    _check(repo, "true")
    p = git(wt, "land", check=False)
    assert p.returncode == 0 and "nothing to land" in p.stderr
    assert git(repo, "log", "--format=%s").stdout.split() == ["base"]


def test_land_does_not_move_another_branch_checked_out_meanwhile(
    repo: Path, tmp_path: Path
) -> None:
    wt = _work_branch(repo, tmp_path)
    _check(repo, f"git -C '{repo}' checkout -q -b feature")
    p = git(wt, "land", check=False)
    assert p.returncode != 0 and "no longer on main" in p.stderr
    for branch in ("main", "feature"):
        assert git(repo, "log", "--format=%s", branch).stdout.split() == ["base"]


@pytest.mark.parametrize("released", [True, False])
def test_an_index_that_another_session_holds_is_waited_for(repo: Path, released: bool) -> None:
    lock = repo / ".git" / "index.lock"
    free = f"(sleep 1; rm -f '{lock}') >/dev/null 2>&1 &" if released else "true"
    _check(repo, f"touch '{lock}'; {free}")
    (repo / "mine.txt").write_text("mine\n")
    git(repo, "add", "mine.txt")
    p = git(repo, "commit", "-q", "-m", "mine", check=False)
    assert (p.returncode == 0) is released, p.stderr
    if not released:
        assert "could not read the staged files" in p.stderr and "index.lock" in p.stderr


def test_a_file_name_that_is_not_utf8_does_not_stop_a_commit(repo: Path) -> None:
    (Path(os.fsdecode(os.fsencode(repo) + b"/caf\xe9.txt"))).write_text("x")
    _check(repo, "true")
    (repo / "mine.txt").write_text("mine\n")
    git(repo, "add", "mine.txt")
    p = git(repo, "commit", "-q", "-m", "mine", check=False)
    assert p.returncode == 0, p.stderr
    git(repo, "add", ".")
    p = git(repo, "commit", "-q", "-m", "theirs", check=False)
    assert p.returncode == 0, p.stderr


def _clone(repo: Path, tmp_path: Path) -> Path:
    """A clone on a work branch, as a cloud session has it, with the gate installed."""
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(repo), str(clone))
    for name in cli.HOOKS:
        shutil.copy(repo / ".git" / "hooks" / name, clone / ".git" / "hooks" / name)
    git(clone, "config", "alias.land", cli.LAND)
    git(clone, "checkout", "-q", "-b", "work")
    (clone / "work.txt").write_text("work\n")
    git(clone, "add", "work.txt")
    git(clone, "commit", "-q", "--no-verify", "-m", "work")
    return clone


def test_land_check_runs_everything_on_the_merge_with_the_newest_main_and_moves_nothing(
    repo: Path, tmp_path: Path
) -> None:
    """Each side passes alone; together they do not. The clone has not fetched the newer main."""
    clone = _clone(repo, tmp_path)
    _check(clone, "test ! -e work.txt || test ! -e newer.txt")
    refs = git(clone, "for-each-ref", "refs/heads").stdout
    p = git(clone, "land", "--check", check=False)
    assert p.returncode == 0 and "work passes every check when merged with origin/main" in p.stderr
    git(repo, "config", "lean-harness.branch", "elsewhere")  # main moves there as on a server
    (repo / "newer.txt").write_text("newer\n")
    git(repo, "add", "newer.txt")
    git(repo, "commit", "-q", "--no-verify", "-m", "newer")
    (clone / "mine.txt").write_text("not committed\n")
    p = git(clone, "land", "--check", check=False)
    assert p.returncode != 0 and "passes at HEAD and fails now" in p.stderr
    assert "uncommitted changes" in p.stderr
    assert git(clone, "for-each-ref", "refs/heads").stdout == refs
    assert git(clone, "worktree", "list").stdout.count("\n") == 1
    assert (clone / "mine.txt").read_text() == "not committed\n"


def test_land_check_names_a_conflict_with_main(repo: Path, tmp_path: Path) -> None:
    clone = _clone(repo, tmp_path)
    _check(clone, "true")
    git(repo, "checkout", "-q", "-b", "side")
    (repo / "work.txt").write_text("theirs\n")
    git(repo, "add", "work.txt")
    git(repo, "commit", "-q", "--no-verify", "-m", "theirs")
    git(repo, "config", "lean-harness.branch", "elsewhere")
    git(repo, "branch", "-q", "-f", "main", "side")
    p = git(clone, "land", "--check", check=False)
    assert p.returncode != 0 and "conflicts with origin/main in work.txt" in p.stderr


def test_land_check_without_a_remote_uses_the_local_main(repo: Path, tmp_path: Path) -> None:
    wt = _work_branch(repo, tmp_path)
    _check(repo, "test ! -e work.txt")
    p = git(wt, "land", "--check", check=False)
    assert p.returncode != 0 and "checking work merged with main" in p.stderr
    p = git(repo, "land", "--check", "work", check=False)  # from the main checkout, by name
    assert p.returncode != 0 and "checking work merged with main" in p.stderr
    _check(repo, "true")
    p = git(wt, "land", "--check", check=False)
    assert p.returncode == 0 and "Nothing was merged or moved" in p.stderr
    assert git(repo, "log", "--format=%s", "main").stdout.split() == ["base"]


def test_land_check_in_a_shallow_clone_says_what_is_missing(repo: Path, tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", "--depth=1", f"file://{repo}", str(clone))
    git(clone, "checkout", "-q", "-b", "work")
    git(repo, "config", "lean-harness.branch", "elsewhere")
    git(repo, "checkout", "-q", "--orphan", "other")
    git(repo, "commit", "-q", "--no-verify", "-m", "other")
    git(repo, "branch", "-q", "-f", "main", "other")
    p = subprocess.run(
        [sys.executable, str(HOOK), "land", "--check"],
        cwd=clone,
        env=ENV,
        capture_output=True,
        text=True,
        check=False,
    )
    assert p.returncode == 1 and "git fetch --unshallow" in p.stderr


def test_land_resolves_the_branch_before_it_leaves_the_checkout(repo: Path, tmp_path: Path) -> None:
    """In the temporary checkout HEAD is main, so `HEAD` read as "already in main"."""
    wt = _work_branch(repo, tmp_path)
    _check(repo, "test ! -e work.txt")
    for args in (["--check", "HEAD"], ["--check", "@"], ["HEAD"]):
        p = git(wt, "land", *args, check=False)
        assert p.returncode != 0 and "passes at HEAD and fails now" in p.stderr
    p = git(wt, "land", "--check", "no-such-branch", check=False)
    assert p.returncode != 0 and "there is no branch no-such-branch" in p.stderr


@pytest.mark.parametrize("args", [["--check"], []])
def test_land_does_not_pass_when_the_checks_did_not_run(
    repo: Path, tmp_path: Path, args: list[str]
) -> None:
    wt = _work_branch(repo, tmp_path)
    _check(repo, "false")
    (repo / ".git" / "hooks" / "pre-merge-commit").chmod(0o644)
    p = git(wt, "land", *args, check=False)
    assert p.returncode != 0 and "the checks did not run" in p.stderr
    assert git(repo, "log", "--format=%s", "main").stdout.split() == ["base"]


def test_land_check_stops_when_it_cannot_fetch_the_newest_main(repo: Path, tmp_path: Path) -> None:
    clone = _clone(repo, tmp_path)
    _check(clone, "true")
    git(clone, "remote", "set-url", "origin", str(tmp_path / "gone"))
    p = git(clone, "land", "--check", check=False)
    assert p.returncode != 0 and "could not fetch origin/main, so nothing was checked" in p.stderr


def test_land_check_reaches_the_remote_the_way_the_callers_git_does(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cloud sessions set the address and the password helper in GIT_* variables."""
    clone = _clone(repo, tmp_path)
    _check(clone, "true")
    git(clone, "remote", "set-url", "origin", "fake:/repo")
    for name, value in {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": f"url.{repo}.insteadOf",
        "GIT_CONFIG_VALUE_0": "fake:/repo",
    }.items():
        monkeypatch.setitem(ENV, name, value)
    p = git(clone, "land", "--check", check=False)
    assert p.returncode == 0, p.stderr


def test_land_check_does_not_sign_and_says_when_a_merge_cannot_be_made(
    repo: Path, tmp_path: Path
) -> None:
    wt = _work_branch(repo, tmp_path)
    _check(repo, "true")
    git(repo, "config", "gpg.program", "false")
    sign = ["-c", "commit.gpgsign=true", "-c", "gpg.format=openpgp"]
    assert git(wt, *sign, "land", "--check", check=False).returncode == 0
    p = git(wt, *sign, "land", check=False)
    assert p.returncode != 0 and "No check has failed" in p.stderr


def test_a_stopped_land_check_leaves_no_checkout_behind(repo: Path, tmp_path: Path) -> None:
    wt = _work_branch(repo, tmp_path)
    _check(repo, f"touch '{tmp_path}/started'; sleep 30")
    with subprocess.Popen(
        [*GIT, "land", "--check"],
        cwd=wt,
        env=ENV,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as p:
        _wait_for(tmp_path / "started")
        os.killpg(p.pid, signal.SIGTERM)
    _wait_for(None, lambda: git(repo, "worktree", "list").stdout.count("\n") == 2)


def test_a_checkout_of_a_killed_process_is_removed_by_the_next_one(
    repo: Path, tmp_path: Path
) -> None:
    """A process that lives holds the lock, also one that this sandbox cannot see."""
    wt = _work_branch(repo, tmp_path)
    _check(repo, "true")
    left, alive, other = (tmp_path / f"lean-harness-{n}" for n in ("left", "alive", "other"))
    for folder in (left, alive, other):
        git(repo, "worktree", "add", "-q", "--detach", str(folder / "tree"))
    (left / "lock").touch()
    with (alive / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert git(wt, "land", "--check", check=False).returncode == 0
    assert not left.exists() and (alive / "tree").exists()
    assert (other / "tree").exists()  # without a lock file it may not be the gate's


def test_a_check_does_not_see_the_merge_around_it(repo: Path, tmp_path: Path) -> None:
    """git names what it merges in GITHEAD_<sha>. A test that runs git would take it for its own."""
    wt = _work_branch(repo, tmp_path)
    _check(repo, "! env | grep -qE '^GIT(HEAD)?_'")
    p = git(wt, "land", "--check", check=False)
    assert p.returncode == 0 and "also fails at HEAD" not in p.stderr, p.stderr


def _wait_for(path: Path | None, true: Callable[[], bool] | None = None) -> None:
    for _ in range(100):
        if path.exists() if path else true():
            return
        time.sleep(0.1)
    raise AssertionError("waited 10 seconds")
