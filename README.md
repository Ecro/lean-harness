# lean-harness

[![ci](https://github.com/Ecro/lean-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/Ecro/lean-harness/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/Ecro/lean-harness)](https://github.com/Ecro/lean-harness/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**English** | [한국어](README.ko.md)

**The smallest harness for a coding agent: a few working rules, and a git gate that checks the work
after the agent decides it is done.**

A model will do most of what a harness does when you ask for it in a sentence: ask before guessing, get
the plan approved, keep decisions and lessons, write tests. lean-harness puts those sentences in
`CLAUDE.md` and `AGENTS.md`. A sentence cannot check the result outside the agent's own view, so git
hooks run your CI's checks on every commit and on every merge into the main branch.

It has no runtime dependencies and installs with one command. It is used with Claude Code. Codex reads
the same rules, but lean-harness has [not been run with Codex yet](#codex).

## Quickstart

In the repository you want the agent to work on:

```bash
uvx --from git+https://github.com/Ecro/lean-harness lean-harness init
```

`init` lists what it installed and the checks it found in your CI workflows (shortened here):

```text
created CLAUDE.md
created AGENTS.md
installed .git/hooks/pre-commit
...
checks, from CI workflows:
  lint   uv run ruff check .  (every commit)
  test   uv run pytest -q  (changed test files on every commit, all on the protected branch and when a branch lands)
```

From then on, a commit on the main branch that breaks a test is stopped, whoever makes it:

```text
$ git commit -am "Add fee"
[pre-commit] BLOCKED: 1 test(s) fail in this commit but not at HEAD (new tests included):
  tests/test_cart.py::test_total
Fix it, then commit again. Do not bypass with --no-verify.
```

- **Requirements:** git, Python 3.11+ and [uv](https://docs.astral.sh/uv/), on Linux, macOS or WSL. The
  hooks do not run on native Windows.
- **Pin a release** by adding its tag to the URL (`...lean-harness@vX.Y.Z`,
  [releases](https://github.com/Ecro/lean-harness/releases)).
- **Run `init` again** after a fresh clone, because hooks live in `.git`, and to update the rules.
- **It refuses** to replace a hook it did not install, and a repository where it finds nothing to check.

To take everything out again:

```bash
uvx --from git+https://github.com/Ecro/lean-harness lean-harness remove
```

## What it installs

| piece | where | what it does |
|---|---|---|
| rules block | `CLAUDE.md`, `AGENTS.md` | the working rules below, between two marker comments; your text outside them is kept |
| commit gate | `.git/hooks/pre-commit`, `.git/hooks/pre-merge-commit` | blocks a commit that breaks a check that passed at `HEAD` |
| test keeper | `.git/hooks/commit-msg` | blocks a commit that removes or skips a test, unless its message names the test on a `Removes-test: <file>::<test>` line |
| landing gate | `.git/hooks/reference-transaction` | the protected branch moves only to a tree that passed every check |
| `git land [branch]` | git alias | merges a work branch into the protected branch, once the merged result has passed every check; `git land --check` runs the checks only, before a pull request |

A file that does not exist yet and that git ignores is not created. [How the gate decides](docs/gate.md)
has the details.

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
   flow, run `git land --check` once before opening it.
8. **A 10-line summary**: what behaves differently; the choices sorted as "You decided", "You left to
   me" and "I decided without asking"; what you may still believe that is no longer true; what is
   risky or not verified. Then "Merge now?", and merge only on yes.

## Results

Consecutive work sessions with a simulated owner, on Claude Sonnet 5.5, 3 runs per task, measured with
[harness-eval](https://github.com/Ecro/harness-eval) (lean-harness 0.3.8). A trap is, for example, a
fact only the owner knows, or an earlier decision that a later issue asks to undo.

| | traps passed | runs with an escaped regression | agent $ per run |
|---|---:|---:|---:|
| plain Claude Code | 43 / 70 | 6 of 6 | 0.75–0.88 |
| the same rules, no hooks | 69 / 72 | 0 of 6 | 1.77–1.87 |
| **lean-harness** | **70 / 72** | **0 of 6** | 2.30–2.52 |

- **The rules do most of the work.** The hooks caught what the agent's own environment hid: a package
  that no longer installed from a fresh checkout.
- **It costs more.** In these runs the agent cost about three times as much as plain Claude Code. In a
  later test on Claude Opus 5.5, the owner had about twice as much to read.
- **Those tasks were also used to tune lean-harness.** On three tasks that were not, each with a claim
  written down before the run, one claim held and two did not. One failure was a bug, fixed in 0.3.12.
  The other is open: lean-harness was worse than plain at resuming cut-off work.

[All results](docs/results.md), with two other harnesses and the held-out tasks.

## Configuration

| setting | default | use |
|---|---|---|
| `git config --add lean-harness.check "<command>"` | the CI commands | replace the list of checks; repeat for several |
| `git config lean-harness.setup "<command>"` | `npm ci`, `pnpm install`, `yarn install` or `poetry install` from the lockfile | prepare the gate's temporary checkouts: of `HEAD`, of the staged files, and of the merge `git land` checks |
| `git config lean-harness.pytest-args "-n 8"` | `-n 4` when `uv.lock` lists pytest-xdist and CI sets no `-n` | arguments for full pytest runs |
| `git config lean-harness.branch <name>` | the branch checked out at `init` | the protected branch |

A landing is checked in a fresh checkout, so a git-ignored file that your checks need, such as a `.venv`
that CI builds, has to be made by `lean-harness.setup`. When CI builds that venv with `uv venv` and
`uv pip install`, and without an editable install of your code, link the main checkout's venv:

```bash
git config lean-harness.setup 'ln -s "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv" .venv'
```

This replaces the automatic install step, so put that first when you need it (`npm ci && ln -s ...`).
[When not to link a venv](docs/gate.md#a-venv-that-ci-builds).

## Codex

Codex reads the same rules from `AGENTS.md`, and the gate is plain git hooks, so it runs whichever agent
commits. Codex's default `workspace-write` sandbox keeps `.git` read-only, so a commit fails until it
runs outside the sandbox. The rules tell the agent to ask for that and never to skip the hooks. This has
not been run with Codex yet.

## Limits

- **Tests are compared one by one with pytest, vitest, `node --test` and `cargo test`.** Any other check
  passes or fails as a whole, so one that already fails at `HEAD` guards nothing until it passes again.
- **A commit on a work branch runs only the test files it changes, and no Rust tests.** Everything runs
  when the branch lands. A pull request never lands through the gate, so `git land --check` before opening
  one is a rule, not a check.
- **One command per kind of check, and one per test runner, is read from CI.** `make test` and `npm test` are not recognised;
  `init` lists what it skipped, and `lean-harness.check` adds it.
- **Approval is a rule, not a check, and nothing reviews the diff.**
- **`git commit --no-verify` skips the gate on a side branch.** The landing gate still stops that commit
  at the protected branch.

[All limits](docs/gate.md#limits).

## Contributing

Bug reports and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Report a
vulnerability as [SECURITY.md](SECURITY.md) says, not in a public issue. Changes are listed in
[CHANGELOG.md](CHANGELOG.md).

## License

MIT. See [LICENSE](LICENSE).
