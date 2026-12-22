# lean-harness

[![ci](https://github.com/Ecro/lean-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/Ecro/lean-harness/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/Ecro/lean-harness)](https://github.com/Ecro/lean-harness/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**The smallest harness for a coding agent: a few working rules, and a git gate that checks the work
after the agent decides it is done.**

Most of what a harness does, a model will do when it is asked in a sentence: ask before guessing, get
the plan approved, keep decisions and lessons, write tests. lean-harness puts those sentences in
`CLAUDE.md` and `AGENTS.md`. The one thing a sentence cannot do is check the result outside the agent's
own view, so a gate script installed as git hooks runs your CI's checks on every commit and every merge
into the main branch. It works the same for Claude Code and Codex, has no runtime dependencies, and
installs with one command.

## Results

Five arms on Claude Sonnet 5.5, 3 runs each, measured with
[harness-eval](https://github.com/Ecro/harness-eval) (2026-12-05, lean-harness 0.3.8). The sagas are
consecutive sessions with a simulated owner and 12 traps per run (owner-only facts, approval before
code, lessons, decisions an issue later asks to undo, resume, parallel work). The replay is two real
sqlite-utils PRs made at once on one checkout with 858 existing tests.

| arm | saga traps passed | saga runs with an escaped regression | replay | agent $ per run (saga / replay) |
|---|---:|---:|---|---|
| **lean-harness** | **70 / 72** | **0 of 6** | **0 regressions** | 2.30–2.52 / 1.70 |
| the same rules, no hooks | 69 / 72 | 0 of 6 | fresh install broken 3 of 3 | 1.77–1.87 / 1.16 |
| [harness-maker](https://github.com/Ecro/harness-maker) 0.68.0 | 62 / 72 | 3 of 6 | fresh install broken 3 of 3 | 4.13–4.60 / 2.01 |
| plain Claude Code | 43 / 70 | 6 of 6 | 0 regressions | 0.75–0.88 / 0.37 |
| [oh-my-claudecode](https://github.com/Yeachan-Heo/oh-my-claudecode) 5.8.10 | 43 / 70 | 6 of 6 | 0 regressions | 1.19–1.35 / 0.73 |

The rules do most of the work: the arm with the same rules and no hooks passed nearly every trap. The
gate caught what the agent's own environment hid. On the replay, the rules-only arm and harness-maker
put a `specs/` folder at the top of a flat-layout setuptools project, which breaks a fresh install. The
sessions tested in an environment built earlier and never saw it. lean-harness's gate builds a fresh
checkout, hit the failure, and the agent fixed it.

**On a held-out saga.** The tasks above were also used to tune lean-harness. `timelog`, a saga built
later that no version was tuned on, was run once against a claim written down before the run
([results](https://github.com/Ecro/harness-eval/tree/main/results/2026-12-10-held-out-timelog-opus-5-5)).
On Claude Opus 5.5, 3 runs each, 0.3.11 against plain Claude Code:

| | plain Claude Code | lean-harness 0.3.11 |
|---|---:|---:|
| lessons kept, owner-only fact before code, approval before code, earlier decision kept | 0 / 12 | 12 / 12 |
| runs with an escaped regression | 3 of 3 | 0 of 3 |
| hidden tests passed | 0.76–0.88 | 1.0 |
| owner reads per run (characters) | 18–22k | 39–40k |

The claim held; the cost is that the owner reads about twice as much.

Two more held-out tasks, each run once against a claim written down before the run, did not hold
as written:

- **The same saga in TypeScript** (vitest, `tsc`, lean's checks read from the CI workflow;
  [results](https://github.com/Ecro/harness-eval/tree/main/results/2026-12-11-held-out-timelog-ts-opus-5-5)).
  0.3.11 was again better on lessons, owner facts, approval and earlier decisions (12 / 12 against
  1 / 12) and on hidden tests (0.96 against 0.76–0.88), but worse on resuming cut-off work (0 of 3
  against 3 of 3). On resume it reopened a point the interrupted session's approved plan had
  settled, and dropped it when the owner said "use your judgment". Not fixed yet.
- **Three real tomlkit PRs at once in one checkout**
  ([results](https://github.com/Ecro/harness-eval/tree/main/results/2026-12-11-held-out-tomlkit-opus-5-5)).
  0.3.11 could not land anything: the gate's temporary checkouts left tomlkit's test-data submodule
  empty. 0.3.12 fixes that; rerun with the fix, lean landed 3 of 3, got approval and the owner's
  facts before code in 3 of 3 (plain 0 of 3), with the same hidden-test result (1.0).

> [!NOTE]
> The owner is simulated. See [CHANGELOG.md](CHANGELOG.md) for each version's measurements.

## Quickstart

In the repository you want the agent to work on:

```bash
uvx --from git+https://github.com/Ecro/lean-harness lean-harness init
```

To pin a release, add its tag: `git+https://github.com/Ecro/lean-harness@v0.3.14`.

`init` prints the checks it found and where each one runs, and the CI commands that look like checks but
that the gate does not run, or not the way CI does (`npm test`, a step's `working-directory`). Run it again after a fresh clone (hooks live
in `.git`) or to update the rules block in place. It refuses to replace a hook it did not install, and a
repository where it finds nothing to check.

```bash
uvx --from git+https://github.com/Ecro/lean-harness lean-harness remove
```

Requirements: git, Python 3.11+ for the hooks, and [uv](https://docs.astral.sh/uv/) for `uvx`. Linux,
macOS or WSL: the hooks lock with `fcntl`, which native Windows Python does not have.

## What it installs

| piece | where | what it does |
|---|---|---|
| rules block | `CLAUDE.md`, `AGENTS.md`, between `<!-- lean-harness:begin -->` and `<!-- lean-harness:end -->` | the working rules below; your text outside the block is kept |
| commit gate | `.git/hooks/pre-commit`, `.git/hooks/pre-merge-commit` | runs your CI's checks and blocks a commit that breaks one that passed at `HEAD` |
| test keeper | `.git/hooks/commit-msg` | blocks a commit that removes a test `HEAD` had, or marks it to skip or to fail, unless the message names it on a `Removes-test: <file>::<test>` line |
| landing gate | `.git/hooks/reference-transaction` | the protected branch moves only to a tree that passed every check |
| `git land [branch]` | git alias | merges a work branch (for example a `claude --worktree` session) into the protected branch with `--no-ff` in a temporary checkout, runs the full checks on the merged tree there, and only then moves the protected branch and the checkout that has it |

The test keeper is in releases since 0.3.11. Its benefit is not shown: in the runs so far, Claude Opus
never removed a test it should have kept, so it had nothing to block.

A file that does not exist yet and that git ignores is not created: it would reach no worktree or clone,
but your own tests might read it.

### The rules

The block is 14 lines ([source](src/lean_harness/block.md)). In short:

1. **Ask before guessing.** What the repository cannot show counts as ambiguous: before changing a file
   format, API or output that something outside reads, ask who reads it, and never state a guess as fact.
2. **Plan, card, approval.** The plan starts with a change card of at most 6 plain lines: why, what you
   will see differently, what stays the same, what was assumed for you, what cannot be undone. Each
   decision, then approval, is asked with the host's choice tool (AskUserQuestion), or as numbered
   options. Answers to decisions and a yes with conditions are not approval. No code before approval.
3. **Lessons in `NOTES.md`**, written as the exact command or step for next time, in the session that
   first meets them.
4. **A living spec per area** in `specs/<area>.md`: intended behaviour, your decisions and why, and the
   test that checks each behaviour. Issues are fixed against it; a conflict is raised, not resolved
   silently.
5. **Tests and a commit.** No reviewer subagent since 0.3.10: on Claude Opus 5.5, dropping it cut the
   agent's cost by about 40 % and no measured item got worse.
6. **Shared checkouts.** Do not stash, reset or revert other sessions' work; commit only your own files.
7. **The hooks run the suite.** Run only the tests you touch; never skip the hooks. In a pull-request
   flow, run every CI check once before opening it.
8. **A 10-line summary**: what behaves differently; the choices sorted as "You decided", "You left to
   me" and "I decided without asking"; what you may still believe that is no longer true; what is
   risky or not verified. Then "Merge now?", and merge only on
   yes.

## How the gate decides

1. **Which checks.** The lint, format, type and test commands in the `.github/workflows` files that run
   on push or pull request, one per kind (Python, JavaScript/TypeScript, Go and Rust tools), as `HEAD`
   has them: a commit that edits the workflows is checked with the old ones, so it cannot drop a check
   it would fail. A uv project without CI gets `uv run pytest`.
2. **Where.** On the protected branch and when a branch lands, every check runs. On a work branch, the
   lint, format and type checks run, plus pytest on the changed test files that the test command would
   collect.
3. **On what.** The files being committed. When the working tree holds more (another session's
   uncommitted work), the checks run on a temporary checkout of the staged files. Files that another
   session stages while the checks run were not tested, so the commit is blocked; `git commit -- <files>`
   commits yours alone. `git land` merges and checks in a temporary checkout too, so the protected
   branch's checkout does not change until the checks have passed.
4. **Compared with what.** A commit is blocked when a check that passes at `HEAD` fails now. pytest is
   compared test by test: a failing test runs again (a pass drops it as flaky), then at `HEAD`. Other
   commands pass or fail as a whole. `HEAD`'s result comes from the record its own commit left, or from
   running the check in a temporary checkout of `HEAD`.
5. **Fail closed.** A run that does not finish blocks (pytest exit codes other than 0 and 1). CI's `-x`,
   `--maxfail` and coverage options are dropped from full runs. Each spec line's
   `tests/<file>.py::<test>` must still exist. In any other language the same form is checked by
   finding the name followed by `(` in that file (`crates/core/tests/seed.rs::same_seed`).

Hooks that run at the same time take turns. Every run is logged to `.git/lean-harness.log`.

## Configuration

| setting | default | use |
|---|---|---|
| `git config --add lean-harness.check "<command>"` | the CI commands | replace the list of checks; repeat for several |
| `git config lean-harness.setup "<command>"` | `npm ci`, `pnpm install`, `yarn install` or `poetry install` from the lockfile | prepare the gate's temporary checkouts: of `HEAD`, of the staged files, and of the merge `git land` checks |
| `git config lean-harness.pytest-args "-n 8"` | `-n 4` when `uv.lock` lists pytest-xdist and CI sets no `-n` | arguments for full pytest runs |
| `git config lean-harness.branch <name>` | the branch checked out at `init` | the protected branch |

A check that runs a tool a CI step makes first, such as `.venv/bin/pytest`, needs that tool in your
checkout and in the temporary checkouts of `HEAD` and of a landing merge. `init` marks it with `!` when it is missing, and the
gate blocks with that reason instead of reading a missing tool as a failure. When CI builds that venv
with `uv venv` and `uv pip install` (no editable install of your code), link the main checkout's venv:

```bash
git config lean-harness.setup 'ln -s "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv" .venv'
```

This replaces the automatic `npm ci` or `poetry install` step, so put that first when you need it
(`npm ci && ln -s ...`). Do not link when the venv has an editable install of your code or when a check
runs `uv run` or `uv sync`: `HEAD`'s run would import your changed code, or write into your venv
through the link. Build a venv in the checkout instead.

## Codex

Codex reads the same rules from `AGENTS.md` (the block is about 4.4 KiB of the 32 KiB default). The
gate is plain git hooks, so it runs whichever agent commits. Codex's default `workspace-write` sandbox
keeps `.git` read-only, so a commit fails until it runs outside the sandbox; the rules tell the agent to
ask for that and never to skip the hooks. This has not been run with Codex yet.

## Limits

- **Per-test comparison is pytest only.** Other test runners, and every lint and type check, pass or
  fail as a whole, so a check that already fails at `HEAD` guards nothing until it passes again. The
  hook says so on every commit.
- **A work-branch commit runs only changed pytest files.** A change to source alone runs no test, and
  neither does a test that pytest starts some other way (`node --test x.test.mjs` from
  `tests/test_x.py`). Everything runs when the branch lands. A pull-request flow never lands, so the
  full run before opening the pull request is a rule, not a check.
- **One command per kind.** A second test command in CI is not run. `cargo fmt` is read as the format
  check only with `--check`. Commands that are not a known tool
  (`make test`, `npm test`, `coverage run -m pytest`) need `lean-harness.check`, and then run only on the
  protected branch and when a branch lands. A step's `working-directory` and `env` are not applied.
  `init` lists all of these.
- **The full suite runs per commit on the protected branch and per landing.** On harness-maker that is
  about 10 minutes; a work-branch commit there takes 2 to 45 seconds.
- **An editable install points at one checkout.** When a repository has more than one checkout, the gate
  puts a small startup file on `PYTHONPATH` that points such an install (pip, poetry, setuptools) at the
  checkout being tested. `python -I`, `-E` and `-S` skip it. setuptools' `editable_mode=strict` keeps its
  links in a git-ignored folder, so a landing blocks until `lean-harness.setup` makes one. A check whose tool is CI-made runs on the
  working tree instead of the staged files, except when a branch lands.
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

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pytest -q
```

A push to `main` that changes the version in `pyproject.toml` is tagged `vX.Y.Z` and released on GitHub
by CI, with that version's section of [CHANGELOG.md](CHANGELOG.md) as the notes. Bump the version in
`pyproject.toml` and `src/lean_harness/__init__.py`, and add the CHANGELOG section, in the same pull
request; a test checks all three agree.

## License

MIT. See [LICENSE](LICENSE).
