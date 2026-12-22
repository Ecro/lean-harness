# The gate

How the git hooks decide whether a commit or a landing may pass, and what they do not cover. The
settings are in the [README](../README.md#configuration).

## How the gate decides

1. **Which checks.** The lint, format, type and test commands in the `.github/workflows` files that run on
   push or pull request, one per kind (Python, JavaScript/TypeScript, Go and Rust tools) and for tests one per
   runner, as `HEAD` has them: a commit that edits the workflows is checked with the old ones, so it cannot
   drop a check it would fail. A uv project without CI gets `uv run pytest`.
2. **Where.** On the protected branch and when a branch lands, every check runs. On a work branch, the lint,
   format and type checks run (cargo's only when Rust files change), plus pytest, vitest and `node --test` on
   the changed test files that the test command would run.
3. **On what.** The files being committed. When the working tree holds more (another session's
   uncommitted work), the checks run on a temporary checkout of the staged files. Files that another
   session stages while the checks run were not tested, so the commit is blocked; `git commit -- <files>`
   commits yours alone. `git land` merges and checks in a temporary checkout too, so the protected
   branch's checkout does not change until the checks have passed.
4. **Compared with what.** A commit is blocked when a check that passes at `HEAD` fails now. pytest, vitest,
   `node --test` and `cargo test` are compared test by test: a failing test runs again (a pass drops it as
   flaky), then at `HEAD`. Other commands pass or fail as a whole. When you merge the protected branch into a
   work branch, what already fails there does not block. `HEAD`'s result comes from the record its own commit
   left, or from running the check in a temporary checkout of `HEAD`. A command that failed at `HEAD` as a
   whole runs there again each time it fails, in case only a missing library had failed it.
5. **Fail closed.** A run that does not finish, or whose results cannot be read, blocks: pytest exit codes
   other than 0 and 1, vitest or node without a report, Rust code that does not compile. CI's options that
   stop at the first failure (`-x`, `--maxfail`, `--bail`) and pytest's coverage options are dropped from full
   runs, and `--no-fail-fast` is added to `cargo test`. Each spec line's `tests/<file>.py::<test>` must still
   exist. In any other language the same form is checked by finding the name followed by `(` in that file
   (`crates/core/tests/seed.rs::same_seed`).

Hooks that run at the same time take turns. Every run is logged to `.git/lean-harness.log`.

## Before a pull request

`git land --check [branch]` fetches the protected branch, merges your branch with it in a temporary checkout
and runs every check there, as a landing does. It also blocks when the merged branch has lost tests that the
protected branch has, for example in a conflict resolved by hand. It moves nothing, and stops when it cannot fetch. What fails on
the protected branch as well is listed and does not block. The CI steps that `init` lists as not run (a build,
a script) are not part of it.

## The test keeper

The `commit-msg` hook blocks a commit that removes a test `HEAD` had, or marks it to skip or to fail, unless
the message names it on a `Removes-test: <file>::<test>` line. In JavaScript, TypeScript and Rust it counts
the tests that run instead of naming them, and blocks when the commit has fewer than `HEAD`; there a line may
also name a whole file. It is in releases since 0.3.11, outside Python since 0.4.0. Its benefit is not shown:
in the runs so far, Claude Opus never removed a test it should have kept, so it had nothing to block.

## Files that git ignores

`init` does not create a `CLAUDE.md` or `AGENTS.md` that git ignores: it would reach no worktree or
clone, but your own tests might read it.

## A venv that CI builds

A check that runs a tool a CI step makes first, such as `.venv/bin/pytest`, needs that tool in your
checkout and in the temporary checkouts of `HEAD` and of a landing merge. `init` marks it with `!` when
it is missing, and the gate blocks with that reason instead of reading a missing tool as a failure.

When CI builds that venv with `uv venv` and `uv pip install` (no editable install of your code), link the
main checkout's venv with the `lean-harness.setup` line in the [README](../README.md#configuration). It
replaces the automatic `npm ci` or `poetry install` step, so put that first when you need it
(`npm ci && ln -s ...`).

Do not link when the venv has an editable install of your code or when a check runs `uv run` or
`uv sync`: `HEAD`'s run would import your changed code, or write into your venv through the link. Build a
venv in the checkout instead.

## Limits

- **Per-test comparison covers pytest, vitest, `node --test` and `cargo test`.** Go and jest tests, and every
  lint and type check, pass or fail as a whole, so a check that already fails at `HEAD` guards nothing until
  it passes again. The hook says so on every commit. So does a test command with a pipe, a redirect, `&&`, or
  (vitest and node) a `$`.
- **Outside Python the test keeper counts.** Removing one test and adding another passes, and it does not see
  a test that skips itself while it runs. A `.skip(` in a string counts as a skip. Turning several tests into
  one `.each` counts as a loss and needs `Removes-test:` lines.
- **Tests that stop being collected are not noticed.** A Rust `mod tests;` line that is removed while its file
  stays, or a file added to vitest's `exclude`, passes.
- **`HEAD` is checked in a fresh checkout.** A test that needs a git-ignored file fails there, so a commit
  that breaks it passes on the protected branch as "also fails at HEAD". `lean-harness.setup` can make the
  file. A test recorded as failing at `HEAD` while a tool was missing stays excused until `HEAD` moves.
- **A recorded pass of `HEAD` outlives a tool update.** When a new version of a linter finds errors in old
  code, commits block, as they would in CI. Deleting `.git/lean-harness-tested` makes the gate check `HEAD`
  again.
- **A work-branch commit runs only changed test files, and no Rust tests.** A change to source alone runs no
  test, and neither does a TypeScript test under a plain `node --test`, or a test that pytest starts some
  other way (`node --test x.test.mjs` from `tests/test_x.py`). The hook names the changed test files that no
  check ran. Everything runs when the branch lands. A pull-request flow never lands, so `git land --check`
  before opening the pull request is a rule, not a check.
- **A checkout that cannot build blocks the full checks.** `cargo test` needs the system libraries CI
  installs; without them nothing is compared, so `git land` and `git land --check` stop.
- **Rust code is built in each checkout's own `target` folder.** `CARGO_TARGET_DIR` is not used, because cargo
  can take another checkout's build for this one's. The temporary checkouts of a landing and of `HEAD` build
  from nothing, which takes minutes in a large project. A shared `build.target-dir` in a cargo config still
  applies to the working tree.
- **One command per kind, and one per test runner.** A second command of the same runner is not run. `cargo
  fmt` is read as the format check only with `--check`. Commands that are not a known tool (`make test`, `npm
  test`, `coverage run -m pytest`) need `lean-harness.check`, and then run only on the protected branch and
  when a branch lands. A step's `working-directory` and `env` are not applied. `init` lists all of these.
- **The full suite runs per commit on the protected branch and per landing.** On harness-maker that is
  about 10 minutes; a work-branch commit there takes 2 to 45 seconds.
- **An editable install points at one checkout.** When a repository has more than one checkout, the gate puts
  a small startup file on `PYTHONPATH` that points such an install (pip, poetry, setuptools) at the checkout
  being tested. `python -I`, `-E` and `-S` skip it. setuptools' `editable_mode=strict` keeps its links in a
  git-ignored folder, so a landing blocks until `lean-harness.setup` makes one. A check whose tool is CI-made
  runs on the working tree instead of the staged files, except when a branch lands.
- **A landing is checked in a fresh checkout**, so it has no git-ignored files and builds its own
  environment (`uv run` from its cache, `npm ci`). A git-ignored file that the tests need has to be made
  by `lean-harness.setup`.
- **A shallow clone** gets a warning on every commit: tests that read older commits fail at `HEAD` too,
  so their regressions pass.
- **`git commit --no-verify` skips the gate on a side branch.** The landing gate stops that commit at the
  protected branch. Editing files under `.git` by hand, or deleting the protected branch and making it
  again, is not stopped.
- **Approval and test-first order are rules, not checks, and nothing reviews the diff.** There are no
  SPEC, REVIEW or irreversible-decision documents like harness-maker's.
- **A `specs/` folder at the top of a flat-layout setuptools project breaks packaging.** The gate catches
  it on a fresh build; set `packages` in `pyproject.toml` or keep specs elsewhere.
