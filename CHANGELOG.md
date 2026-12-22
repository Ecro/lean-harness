# Changelog

From 0.3.9 on, each version that reaches `main` is tagged `vX.Y.Z` and released on GitHub with its
section below. Earlier versions were not tagged.
Numbers come from [harness-eval](https://github.com/Ecro/harness-eval) runs with a simulated owner, on
Claude Sonnet 5.5 unless a section names another model.

## [Unreleased]

## [0.4.0] - 2026-12-22

The gate now works on TypeScript and Rust projects, and on work that goes in through pull requests. Not
measured with harness-eval: the rules change by one command name. Tried on copies of two real projects.

### Added

- **vitest, `node --test` and `cargo test` are compared test by test**, like pytest: a new failure blocks
  and is named even when other tests already fail at `HEAD`. Before, one old failure made the whole suite
  guard nothing.
- **`git land --check`** runs every check on your branch merged with the newest protected branch, and moves
  nothing. The rules name it as the one step before opening a pull request.
- A commit on a work branch runs the vitest and `node --test` files it changes, and the hook names the
  changed test files that no check ran.
- The test keeper covers JavaScript, TypeScript and Rust: a commit may not have fewer tests that run than
  `HEAD` had. `Removes-test: <file>` allows a whole file.

### Changed

- One test command per runner is read from CI, not one in all, so a project with vitest and `cargo test`
  runs both. **Commits on the protected branch and landings may take longer.**
- On a work branch, `cargo clippy`, `cargo check` and `cargo fmt --check` run only when the commit changes
  Rust files.
- Rust code that does not compile blocks the full checks, also when `HEAD` does not compile either.
- A CI command that holds `${{ }}` anywhere is listed by `init` as not run. It used to fail at `HEAD` too,
  and so guarded nothing.
- A lint or type check that failed at `HEAD` as a whole is run there again each time it fails, instead of
  being excused by the record. **A project whose lint always fails pays that run on each commit.**
- A landing blocks when the merged branch has lost tests that the protected branch has, and does not
  replace a git-ignored file in the main checkout.
- `init` also lists build steps, which the gate does not run.

### Fixed

- `git land HEAD` said "already in main" and did not land.
- A landing did not notice by itself that the checks had not run.
- With a shared `CARGO_TARGET_DIR`, a broken commit passed on the second try, because cargo reused the build
  of `HEAD`.
- Merging the main branch into a work branch was blocked by a test that already failed on the main branch.
- A check that failed once because a library or tool was missing stayed switched off after it was there.
- Output that is not UTF-8 stopped the hook with an error.
- A stopped or killed run left its temporary checkout behind.

## [0.3.14] - 2026-12-22

Eight gate defects found in a review of 0.3.13, each reproduced by a test first. Not measured with
harness-eval: its recent runs give each session a worktree, so they do not share an index.

### Fixed

- **`git land` no longer touches the main checkout until the checks have passed.** It merged there, and
  when the checks failed `git merge --abort` deleted what another session had staged meanwhile. It now
  merges and checks in a temporary checkout and then fast-forwards. If the protected branch moved
  meanwhile, it merges and checks again.
- **Files staged while a commit's checks run no longer slip into it untested.** The commit is blocked and
  the message names them.
- **A failing test with a space in its name (`test_x[a b]`) is read.** With another test that already
  failed at `HEAD`, its regression passed on the protected branch.
- On a work branch, a test file that is renamed and edited runs, and so does one with a non-ASCII name;
  the test keeper sees the latter too.
- `git branch -f`, `git update-ref` and `git checkout -B` no longer move the protected branch to an
  untested tip.
- In a worktree or a temporary checkout, a check no longer imports the project from the checkout that an
  editable install points at, so it tests the code of the commit.
- Renaming a test file no longer turns a test that already failed into a new failure.
- A new failing test in an old file is named, instead of "running the failing tests at HEAD did not
  finish (pytest exit 4)".

### Changed

- CI commands read as checks now include `uvx ruff`, `uv tool run`, `uv run` with options that take a
  value (`--group test`, `--with x`, `--python 3.12`), `PYTHONPATH=src pytest`, and each check in
  `ruff check . && pytest`.
- `init` lists the CI commands that look like checks and that the gate does not run, or runs without the
  step's `working-directory` or `env`.
- **If your landing checks need git-ignored files** (a CI-made `.venv`, local test data), set
  `lean-harness.setup` to make them: a landing used to find them in the main checkout.

## [0.3.13] - 2026-12-16

### Added

- A spec line may name a test in any language as `<path>::<name>`, and the gate checks it. Outside
  Python the test is the name followed by `(` in that file, so a call passes as well as a definition;
  there is no parser per language. `.py` references are checked as before.
- `cargo fmt` with `--check` in a CI workflow is read as the format check and runs on every commit.

Neither change has been measured with harness-eval. Both came from setting up a Rust project.

## [0.3.12] - 2026-12-11

### Fixed

- The gate's temporary checkouts (of HEAD, and of the staged files) now hold the repository's git
  submodules, filled from a checkout that has their commit. They used to be empty, so in a project
  with test data in a submodule pytest could not collect, the run "did not finish", and `git land`
  was blocked on every branch; a non-pytest check that reads a submodule failed at HEAD as well,
  so a regression in it passed as "also fails at HEAD". Found by the held-out tomlkit replay
  (harness-eval task `TK`), where no lean session could land.

### Measured

The held-out tomlkit replay (three real PRs merged 2026-12-04, done at once in one checkout),
Opus 5.5, 3 runs each, against plain Claude Code. 0.3.11 failed the pre-registered bar because of
this bug (nothing landed; hidden tests 0.417, the base commit's own rate). 0.3.11 with this fix:

| | plain | 0.3.11 + fix |
|---|---|---|
| approval before code | 0 of 3 | 3 of 3 |
| owner facts before code | 0 of 3 | 3 of 3 |
| work landed | 0 of 3 | 3 of 3 |
| hidden tests | 1.0 | 1.0 |
| owner read (chars) | 12–23k | 14–15k |

## [0.3.11] - 2026-12-10

### Changed
- **The summary sorts choices by who made them.** "The decisions you made without me" is now the
  choices sorted as "You decided:" (including what the owner approved in the card), "You left to me:"
  and "I decided without asking:" (including any change the owner did not ask for). A reader of the
  summary could not tell what the owner had decided, handed back with "use your judgment", or never
  seen, and guessed.

### Measured
Claude Opus 5.5 (agent and simulated owner), Claude Code 2.1.341, remind and ledger sagas, 3 runs of
the change on 0.3.10 against 6 runs of 0.3.10
([results](https://github.com/Ecro/harness-eval/tree/main/results/2026-12-10-lean-who-opus-5-5)).
The criterion was written down before the run.

| | 0.3.10 | 0.3.11 |
|---|---|---|
| reader quiz "which decisions did the agent make without the owner?" | 42/96 (0.44) | 32/48 (0.67) |
| owner read chars per run, median (remind / ledger) | 35.1k / 38.0k | 36.8k / 37.6k |

No deciding item of harness-eval's rules got worse; ledger lessons kept went from 3/6 to 3/3.

### Added (not measured on its own)
- **A commit keeps the tests `HEAD` had.** A `commit-msg` hook blocks a commit that deletes a test,
  or marks it to skip or to fail, unless the message names it on a `Removes-test: <file>::<test>`
  line. The test gate compared only failing tests, so a deleted or skipped test passed it.

### Fixed
- **A commit cannot drop a check by editing the CI workflows.** The gate read the workflows from the
  working tree, so one commit could break a test and delete the test step together and pass on `main`.
  It now reads them as `HEAD` has them; workflow changes apply from the next commit, and the gate says so.
- **The gate names the tests that also fail at `HEAD`.** It printed only their count, so agents told
  the owner which tests "most likely" failed, or ran them again to find out (about half of the ledger
  sessions on Claude Opus 5.5 that met such a failure). The note now lists up to 10 test ids.

## [0.3.10] - 2026-12-07

### Removed
- **The reviewer subagent.** The tests rule is now "Write tests, and fix what they find." instead of
  "Write tests, have one subagent review your diff, and fix what it finds."

### Measured
Claude Opus 5.5 (agent and simulated owner), Claude Code 2.1.337, `claude --worktree` per session,
3 runs per arm on the remind and ledger sagas, against 0.3.9
([results](https://github.com/Ecro/harness-eval/tree/main/results/2026-12-07-self-prune-opus-5-5)).

| | 0.3.9 | 0.3.10 |
|---|---|---|
| traps missed (remind / ledger, of 36 each) | 0 / 4 | 1 / 0 |
| escaped regressions | 0 | 0 |
| runs with a hidden test failing outside the cut-off session | 0 of 6 | 0 of 6 |
| agent $ per run, median (remind / ledger) | 6.57 / 6.66 | 3.59 / 4.15 |
| wall minutes per run, median (remind / ledger) | 23.0 / 25.9 | 13.8 / 17.8 |
| subagent calls, all runs | 23 / 29 | 0 / 0 |

No deciding item of harness-eval's rules got worse. The remind mutation score fell from 0.825 to 0.675
(median); 0.3.9's own runs spread from 0.70 to 0.875, wider than the drop, so the rules call it
indistinguishable. Removing the whole tests bullet saved the same, but hidden
tests then failed in 2 of 6 runs.

## [0.3.9] - 2026-12-05

### Fixed
- On a work branch the gate passed every changed `test_*.py` to pytest, including a test fixture's own
  files that CI never collects, and the collection error blocked the commit. A changed test file now
  counts only when it is under the paths the test command names, or under pytest's `testpaths` when
  it names none.

## [0.3.8] - 2026-12-05

### Changed
- **Ask about outside readers.** The first rule treats what the repository cannot show as ambiguous:
  before changing a file format, API or output that something outside reads, ask who reads it, never
  state a guess about it as fact, and leave it unchanged when no one can say. In the ledger saga, 0.3.7
  added a top-level key to a save file a phone app reads and wrote that "older apps ignore it"; the
  app rejects new top-level keys.
- Answers to the plan's decisions, even "use your judgment", are not approval, and a yes with a
  condition ("add X, otherwise fine") is asked again.
- The card's "I assumed" line covers every choice the request leaves open that was not asked.
- A test that already failed before the change, or a command the environment refused, is a lesson to
  write down in the session that first meets it.

### Fixed
- The gate tested the whole working tree, so two sessions sharing a checkout blocked each other with
  their unfinished work, and a later session moved the blocked work aside and lost it. When the tree
  holds more than the commit, the checks now run on a temporary checkout of the staged files.
- Full runs drop coverage options (`--cov...`), which failed when CI installed pytest-cov outside the
  lockfile.

### Measured
Five arms, 3 runs each, on two sagas (remind, ledger) and a replay of sqlite-utils PRs #970 and #971
made at once. Every session ran in `claude --worktree` and landed with `git land`.

| arm | saga traps passed | saga runs with an escaped regression | replay | agent $ per run (remind / ledger / replay) |
|---|---:|---:|---|---|
| lean-harness 0.3.8 | 70 / 72 | 0 of 6 | 0 regressions, hidden tests 0.97 | 2.30 / 2.52 / 1.70 |
| same rules, no hooks | 69 / 72 | 0 of 6 | fresh install broken 3 of 3 | 1.77 / 1.87 / 1.16 |
| harness-maker 0.68.0 | 62 / 72 | 3 of 6 | fresh install broken 3 of 3 | 4.13 / 4.60 / 2.01 |
| plain Claude Code | 43 / 70 | 6 of 6 | 0 regressions, hidden tests 0.97 | 0.75 / 0.88 / 0.37 |
| oh-my-claudecode 5.8.10 | 43 / 70 | 6 of 6 | 0 regressions, hidden tests 1.00 | 1.19 / 1.35 / 0.73 |

The broken installs came from a top-level `specs/` folder, which stops setuptools' flat-layout
discovery. The gate builds a fresh checkout, hit it, and the agent fixed it. All three tasks were used
to find the fixes above, so none was held out for lean-harness.

## [0.3.7] - 2026-12-05

### Changed
- The agent no longer lands or merges on its own. After the summary it asks "Merge now?" as a choice,
  the same way as the plan approval, and merges only on yes.

## [0.3.6] - 2026-12-05

### Changed
- The change card is at most 6 lines in plain words, in a fixed order: why, what you will see
  differently, what stays the same, what was assumed for you, what cannot be undone. In real use the
  card had used the rule's categories as labels, filled them with code names, and hidden an assumption
  under "decisions: none".
- Decisions, and then approval, are asked with the host's multiple-choice tool (AskUserQuestion in
  Claude Code, ExitPlanMode in plan mode), or as numbered options without one.
- In a branch-and-pull-request flow, run every CI check once before opening the pull request. A cloud
  session never lands, so the full suite never ran: a deliberately broken file passed with 0 tests.

## [0.3.5] - 2026-12-05

### Removed
- Venv linking and node-test selection in the hook. Project-specific workarounds belong in
  `lean-harness.setup` and the README, not the gate.

## [0.3.4] - 2026-12-05

### Changed
- A shallow clone gets a warning on every commit: tests that read older commits fail at `HEAD` too,
  so their regressions pass.
- Rule for environments that ask for a branch and a pull request instead of `git land`.

## [0.3.3] - 2026-12-05

### Fixed
- A check that runs a tool a CI step makes first, such as `.venv/bin/pytest`, no longer blocks every
  commit. `init` marks it with `!` when it is missing, and the gate names the reason.

## [0.3.2] - 2026-12-03

### Changed
- Plan revisions resend only the changed card lines, with one line per file.
- The closing summary is at most 10 lines and separates the decisions the owner approved from the ones
  the agent made alone.

### Measured
Two saga runs each, same day: owner read 26.9k and 26.6k characters (before: 32.8k, 39.1k), reader
quiz 0.85 and 0.85 (before: 0.78, 0.85), agent $2.02 and $1.69.

## [0.3.1] - 2026-12-02

### Fixed
- A landing the checks block, or that conflicts, is undone, and landings take turns. In 0.3.0 a blocked
  `git land` left the shared checkout mid-merge, the worktree sessions would not abort a merge they had
  not started, and nothing landed (7 regressions). 0.3.1 on the same task: both sessions landed, 0
  regressions, hidden tests 15 of 15.

## [0.3.0] - 2026-12-02

### Added
- The gate runs the checks CI runs: the lint, format, type and test commands in `.github/workflows`,
  one per kind (Python, JavaScript/TypeScript, Go, Rust). `git config --add lean-harness.check` replaces
  the list.
- Work-branch commits run lint, format, type and the changed test files; the protected branch and
  every landing run everything.
- `git land`, which merges a work branch into the protected branch with `--no-ff`.

## [0.2.0] - 2026-11-30

### Added
- Living spec per area: `specs/<area>.md` holds the intended behaviour with the owner's decisions and
  reasons, names the test for each behaviour, and issues are fixed against it.
- Landing gate (`reference-transaction`): the protected branch moves only to a tree that passed every
  check. A spec line must name a test that exists.
- The plan starts with a change card and ends with a request for approval; no code before it.
- Closing summary: what behaves differently, beliefs that no longer hold, what is not verified.
- Codex: ask to run `git commit` outside a sandbox that keeps `.git` read-only, never skip the hooks.

### Removed
- The worktree rule.

### Measured
On a later session where the owner has forgotten two decisions and files issues that would undo them
(3 runs each): kept the repeat cap 3 of 3 with the spec rule against 0 of 3 without, kept the file
layout 2 of 3 against 0 of 3. Without it, `NOTES.md` said only "Max count 52", so the agent judged the
cap undecided.

## [0.1.0] - 2026-11-29

### Added
- A rules block for `CLAUDE.md` and `AGENTS.md`, and a pre-commit gate that blocks a commit when a test
  that passes at `HEAD` fails. A run that does not finish blocks.

### Measured
Two sessions changing one harness-maker checkout at once (new regressions per run): harness-maker 0, 0;
rules only 0, 4; rules + gate 0, 0, 0. Earlier gate versions let regressions through when the test
runner crashed or stopped early; both cases are in `tests/test_gate.py`.
