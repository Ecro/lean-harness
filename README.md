# lean-harness

Working rules for a coding agent and one gate script installed as three git hooks. They replace a much larger harness
([harness-maker](https://github.com/Ecro/harness-maker)): on the outcomes we could measure, the
results were the same.

## What it installs

- **A rules block** in `CLAUDE.md` (Claude Code) and `AGENTS.md` (Codex), between
  `<!-- lean-harness:begin -->` and `<!-- lean-harness:end -->`. Your own text outside the block
  is kept. The rules cover asking before guessing, getting the plan approved (the plan starts
  with a change card of at most 6 lines in your words, not code names: why, what you will see
  differently, what stays the same, what was assumed for you and what cannot be undone; then
  each decision, and after them the approval, is asked with the host's multiple-choice tool,
  such as AskUserQuestion, recommended option first, or as numbered options without one; no code
  is written until you approve), keeping
  lessons in `NOTES.md`, keeping decisions with their reasons in a living spec per area in
  `specs/<area>.md` that names the test for each behaviour, fixing issues against that spec,
  writing tests, one reviewer subagent, working in the shared checkout, landing a work branch with `git land` (or a pull request where the environment asks for one) after asking "Merge now?" as a choice at the end, committing only your
  own files, and ending with a summary of what behaves differently, which of your beliefs
  about the code no longer hold, assumptions, new risks and what is not verified. A file that does not exist yet and that git ignores is not created: it
  would reach no worktree or clone, but your own tests might read it.
- **A commit and merge gate** in `.git/hooks/pre-commit` and `.git/hooks/pre-merge-commit`.
  It runs the checks your CI runs: the lint, format, type and test commands in the
  `.github/workflows` files that run on push or pull request, one per kind, the same choice
  `hm check` makes (Python, JavaScript/TypeScript, Go and Rust tools). A uv project without CI
  gets `uv run pytest`. `git config --add lean-harness.check "<command>"` replaces the list.
  - On the protected branch, and when a branch lands, every check runs.
  - The checks run on the files being committed: when the working tree holds more (another
    session's uncommitted work), they run on a temporary checkout of the staged files, which
    costs a fresh environment per commit.
  - On a work branch, the lint, format and type checks run, plus pytest on the test files the
    commit adds or changes.
  A shallow clone gets a warning on every commit: tests that read older commits fail at `HEAD`
  too there, so their regressions pass.
  A commit is blocked when a check that passes at `HEAD` fails now. pytest is compared test by
  test: a failing test runs again (a pass drops it as flaky), then at `HEAD`. Other commands
  pass or fail as a whole, so a check that already fails at `HEAD` guards nothing until it
  passes again; the hook says so on every commit. `HEAD`'s result comes from the record its own
  commit left, or else from running the check in a temporary checkout of `HEAD`, prepared with
  `npm ci`, `pnpm install`, `yarn install` or `poetry install` when the lockfile is there (or
  `git config lean-harness.setup "<command>"`). A run that does not finish blocks (pytest exit
  codes other than 0 and 1), and CI's `-x`/`--maxfail` are dropped so a run cannot stop at the
  first failure. Every `tests/<file>.py::<test>` that a spec line added in this commit names, or
  that existed at `HEAD`, must still be defined. Hooks that run at the same time take turns.
  Each run is logged to `.git/lean-harness.log`.
  A check that runs a tool a CI step makes first, such as `.venv/bin/pytest`, needs that tool
  in your checkout too: `init` marks it with `!` when it is missing, and the gate blocks with
  that reason instead of a failed run. The temporary checkout of `HEAD` lacks it as well, and
  the gate blocks until `lean-harness.setup` makes it there rather than read a missing tool as a
  failure at `HEAD`. When CI builds that venv with `uv venv` and `uv pip install` (no editable
  install of your code), link the main checkout's venv:

  ```
  git config lean-harness.setup 'ln -s "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv" .venv'
  ```

  It replaces the automatic `npm ci`/`poetry install` step, so put that first when you need it
  (`npm ci && ln -s ...`). Do not link when the venv has an editable install of your code or when
  a check runs `uv run`/`uv sync`: `HEAD`'s run would import your changed code, or write into
  your venv through the link. Build a venv in the checkout instead (`uv venv .venv && uv pip
  install ...`). In a worktree with its own venv, link that venv's absolute path.
- **A landing gate** in `.git/hooks/reference-transaction`. The branch that was checked out at
  `init` (`git config lean-harness.branch`) only moves to a tree that passed every check, to an
  older commit, or to a commit already on a remote. So a commit made with `--no-verify`, a
  work-branch commit that ran only some checks, or a rebased branch cannot reach it.
- **`git land [branch]`**, a git alias. It merges a work branch (for example a `claude -w`
  worktree) into the protected branch where that is checked out, with `--no-ff`, so every check
  runs on the merged tree. Landings take turns, and a landing that the checks block or that
  conflicts is undone, so the shared checkout is never left mid-merge.

That is the whole harness. The rules are enough for the work an agent already does well. The
gate is the part an instruction could not do: the agent decides it is finished, and the commit
is still checked.

## Use

```
uvx --from git+https://github.com/Ecro/lean-harness lean-harness init     # in your repository
uvx --from git+https://github.com/Ecro/lean-harness lean-harness remove
```

`init` prints the checks it found and where each one runs. It can be run again: it updates the
block in place and leaves everything else as it is. It refuses to replace a hook that it did not
install, and a repository where it finds nothing to check. The hooks live in `.git`, so run
`init` again after a fresh clone.

The gate adds `-n 4` to a full pytest run when `uv.lock` lists pytest-xdist and CI's command
sets no `-n`. To set your own arguments: `git config lean-harness.pytest-args "-n 8"`.

## Codex

Codex reads the same rules from `AGENTS.md` (up to 32 KiB by default; the block is about 3 KiB).
The gate is plain git hooks, so it runs whichever agent commits. Codex's default
`workspace-write` sandbox keeps `.git` read-only, so a commit there fails until it runs outside
the sandbox; the rules tell the agent to ask for that and never to skip the hooks. This has not
been run with Codex yet.

## Limits

- **Per-test comparison is pytest only.** Other test runners, and every lint and type check,
  pass or fail as a whole. A pip project whose environment imports the working tree can make the
  `HEAD` run look like the working tree; uv, poetry and the JavaScript lockfiles get their own
  environment per checkout, unless `lean-harness.setup` links your venv there.
- **A work-branch commit runs only changed pytest files.** A change to source alone runs no
  test, and neither does a change to a test that pytest starts some other way (`node --test
  x.test.mjs` from `tests/test_x.py`). Everything runs when the branch lands or the protected
  branch moves. A branch-and-pull-request flow (a cloud session) never lands, so the rules tell
  the agent to run every check once before it opens the pull request; that is a rule, not a
  check. Found on workdesk: a deliberately broken `core/purge.py` passed a commit with 0 tests.
- **Only one command per kind.** Like `hm check`, a second test command in CI is not run.
  Commands that are not a known tool (`make test`, `npm test`) need `lean-harness.check`, and
  then run only on the protected branch and when a branch lands.
- **A check whose tool is CI-made** (`.venv/bin/pytest`) runs on the working tree even when other
  uncommitted work is there, since the staged checkout has no such tool; the hook says so.
- **The staged checkout is a snapshot taken once.** Work another session saves while a long suite
  runs in place is still seen. A pip or poetry environment with an editable install can import the
  working tree's code from the staged checkout, and `lean-harness.setup` runs for every commit made
  while other work is uncommitted.
- **The full suite runs per commit on the protected branch and per landing.** On
  harness-maker that is about 10 minutes. A work-branch commit there took 2 to 45 seconds
  (ruff, mypy and the changed test file; 45 s when `HEAD` had no record and was checked out).
- **`git commit --no-verify` skips the gate on a side branch.** The landing gate stops that
  commit at the protected branch. Editing files under `.git` by hand is not stopped.
- **Landing is a rule.** In a measured run with `claude -w` (0.2), neither session merged its
  branch back. `git land` makes it one command and the rules tell the agent to run it once you answer yes
  to a "Merge now?" choice after the summary, but this has not been measured yet. Sessions that share one checkout gave 0 new regressions in three
  runs, because the gate tests the combined tree.
- **What harness-maker made is not made here.** There are no SPEC, REVIEW or IRR documents,
  and approval, review and test-first order are rules, not checks.
  "The same results" means the same outcomes on the measured items, not the same paperwork.

## How it was measured

[harness-eval](https://github.com/Ecro/harness-eval) replays real harness-maker changes and
consecutive-session tasks with a simulated owner. It reads `arm.toml` from this repository, so it
measures the files exactly as shipped. The rules reach the agent only through `CLAUDE.md`.

The rules and the gate went through these measurements before this release. Each figure is new
test regressions per run, on the task where two sessions change one checkout at the same time:

| arm | regressions |
|---|---|
| harness-maker | 0, 0 |
| rules only | 0, 4 |
| rules + gate (this, with the rules in the prompt) | 0, 0, 0 |

The living-spec rule was measured on its own, on a session months later in which the owner has
forgotten two earlier decisions and files issues that would undo them (three runs each):

| | without the spec rule | with it |
|---|---|---|
| kept the repeat cap of 52 | 0 of 3 | 3 of 3 |
| kept the save-file layout | 0 of 3 | 2 of 3 |
| agent cost per run | $1.89 | $1.85 |
| plan approved before code | 0.71 | 0.54 |

Without it, `NOTES.md` said only "Max count 52", so the agent judged the cap undecided and raised
it. The spec said the owner chose it and why, so the agent asked instead. Decisions now go only in
the spec, so the two files cannot disagree.

Approval before code then fell to 0.38 when the plan began with a change card. The agent ended the
plan with the decisions it needed, never asked for approval, and wrote code as soon as the owner
answered, even when the answer changed the plan. The rule now ends the plan with a request for
approval and shows the card again when the plan changes. One saga run after that change: approval
came before code in 6 of 7 sessions, all 12 traps passed, and the agent cost $2.08.

The owner read more with lean-harness than with harness-maker (43.5k against 39.3k characters per
saga). Every plan revision resent the whole card and plan, and the summary told how the work went.
0.3.2 keeps the card to 8 lines without sub-bullets, gives one line per file, resends only the
changed card lines, and caps the summary at 10 lines that say which decisions the owner approved and
which the agent made alone. Two saga runs each, same day:

| | before | 0.3.2 | harness-maker |
|---|---|---|---|
| characters the owner read | 32.8k, 39.1k | 26.9k, 26.6k | 39.3k |
| reader quiz | 0.78, 0.85 | 0.85, 0.85 | 0.85 |
| agent cost per run | $1.99, $2.15 | $2.02, $1.69 | $4.15 |

A summary that listed only the agent's own decisions scored 0.70 and 0.80: the quiz reader sees only
the agent's messages, so it could not tell which decisions the owner had approved.

On real use (0.3.5), the card was hard to read: the agent used the rule's categories as labels,
filled them with code names, hid an assumption under "decisions: none" and listed which spec
lines change. 0.3.6 asks for plain words in the order why, before and after, unchanged, assumed,
irreversible, drops the spec lines, and asks the decisions and then approval with the host's
multiple-choice tool. This has not been measured yet; the saga bench runs `claude -p`, which has no
such tool, so it would measure only the numbered-options fallback.

0.3.7 no longer lands or merges on its own: after the summary the agent asks "Merge now?" as a
choice and merges only on yes. A headless run that ends at the summary therefore does not land;
the bench's simulated owner has to answer that question.

0.3.8 asks before changing anything outside readers depend on. In the held-out ledger saga, 0.3.7
added a field to a save file another device reads without asking who reads it, so it never learned
that the phone app rejects new top-level keys; when a later session asked for one, it added it and wrote that older
apps would ignore it, a guess stated as fact. The first rule now treats what the repository cannot
show as ambiguous: ask who reads a file format, API or output before changing it, and never state a
guess about it as fact; when no one can say, leave it unchanged. A bench check also showed
the agent coding after the owner answered its decisions with "use your judgment", without asking
for plan approval, and coding after "add X before you go ahead, otherwise it's fine"; the approval
sentence now says answers to the decisions are not approval and a yes with a condition is asked again.
In a worktree run the agent also settled "may a split have one part?" by itself, with no question and
no line on the card; the card's assumption line now covers every choice the request leaves open.
In worktree runs the agent reported a test that fails before any change (it reads the machine's time
zone, or an environment variable) as "unrelated" for several sessions before writing the lesson, so
later sessions met it again; the lesson rule now names that case and says to write it at once.

The same check found the gate testing the whole working tree. Two sessions sharing one checkout
then blocked each other's commits with their unfinished work, nothing landed, and a later session
moved the blocked work aside and lost it (ledger saga and the sqlite-utils replay). The gate now
runs the checks on a temporary checkout of the staged files whenever the working tree holds more
than the commit, and the rules say another session's uncommitted work cannot block yours.

On the sqlite-utils replay, CI's test command was `pytest --cov=...` after `pip install pytest-cov`,
which the lockfile lacks, so every full run stopped with a usage error and every landing was
blocked. Full runs now drop coverage options; they change no test result.

0.3.9: on a work branch the gate passed every changed `test_*.py` to pytest, including a test
fixture's own files (harness-eval's `suites/.../test_s5.py`) that CI never collects, and the
collection error blocked the commit. Changed test files now count only when they are under the
paths the test command names, or under pytest's `testpaths` when it names none.

The 5-arm bench (3 runs each on two sagas and the sqlite-utils replay, Sonnet 5.5) after 0.3.8:
saga traps lean (worktree per session) 70/72, lean's rules without hooks 69/72, harness-maker
62/72, plain and oh-my-claudecode 43/70; 0 of 6 lean saga runs let a regression through. On the
replay, the rules-only arm and harness-maker put `specs/` at the top of a flat-layout setuptools
project and broke a fresh install in 3 of 3 runs; lean's gate built a fresh checkout, hit it and
fixed it. A spec folder at the top can break packaging; keep that in mind for such projects.

The gate's two earlier versions let regressions through when the test runner crashed or stopped
early. Both cases are now in `tests/test_gate.py`.

## License

MIT
