# lean-harness

Working rules for a coding agent and one gate script installed as three git hooks. They replace a much larger harness
([harness-maker](https://github.com/Ecro/harness-maker)): on the outcomes we could measure, the
results were the same.

## What it installs

- **A rules block** in `CLAUDE.md` (Claude Code) and `AGENTS.md` (Codex), between
  `<!-- lean-harness:begin -->` and `<!-- lean-harness:end -->`. Your own text outside the block
  is kept. The rules cover asking before guessing, getting the plan approved (the plan starts
  with a change card of at most 8 lines: what behaves differently, what stays the same, the
  decisions needed, marking the ones hard to undo, and no code until you approve), keeping
  lessons in `NOTES.md`, keeping decisions with their reasons in a living spec per area in
  `specs/<area>.md` that names the test for each behaviour, fixing issues against that spec,
  writing tests, one reviewer subagent, working in the shared checkout and committing only your
  own files, and ending with a summary of what behaves differently, which of your beliefs
  about the code no longer hold, assumptions, new risks and what is not verified. A file that does not exist yet and that git ignores is not created: it
  would reach no worktree or clone, but your own tests might read it.
- **A commit and merge gate** in `.git/hooks/pre-commit` and `.git/hooks/pre-merge-commit`.
  First, every `tests/<file>.py::<test>` that a spec line added in this commit names, or that
  existed at `HEAD`, must still be defined. Then it runs the whole pytest suite on the working
  tree. If a test fails, it runs that test again, and then runs it at `HEAD` in a temporary
  checkout. The commit is blocked when a test passes at `HEAD` and fails now. A suite that does
  not run to the end also blocks (pytest exit codes other than 0 and 1). A test that passes on the
  re-run, or that already fails at `HEAD`, does not block. Hooks that run at the same time take
  turns. Each run is logged to `.git/lean-harness.log`.
- **A landing gate** in `.git/hooks/reference-transaction`. The branch that was checked out at
  `init` (`git config lean-harness.branch`) only moves to a tree the gate tested, to an older
  commit, or to a commit already on a remote. So a commit made with `--no-verify`, or a rebased
  branch that was never tested as a whole, cannot reach it. A blocked fast-forward leaves the
  branch's changes staged; `git commit` then tests them.

That is the whole harness. The rules are enough for the work an agent already does well. The
gate is the part an instruction could not do: the agent decides it is finished, and the commit
is still checked.

## Use

```
uvx --from git+https://github.com/Ecro/lean-harness lean-harness init     # in your repository
uvx --from git+https://github.com/Ecro/lean-harness lean-harness remove
```

`init` can be run again. It updates the block in place and leaves everything else as it is. It
refuses to replace a hook that it did not install. The hooks live in `.git`, so run
`init` again after a fresh clone.

The gate passes `-n 4` to pytest when `uv.lock` lists pytest-xdist. To set your own arguments:
`git config lean-harness.pytest-args "-n 8 -m 'not slow'"`.

## Codex

Codex reads the same rules from `AGENTS.md` (up to 32 KiB by default; the block is about 2 KiB).
The gate is plain git hooks, so it runs whichever agent commits. Codex's default
`workspace-write` sandbox keeps `.git` read-only, so a commit there fails until it runs outside
the sandbox; the rules tell the agent to ask for that and never to skip the hooks. This has not
been run with Codex yet.

## Limits

- **uv + pytest only.** The comparison at `HEAD` needs its own environment. Without uv, that
  environment could import the working tree and hide the regression.
- **The gate checks the whole working tree.** A failure in another session's uncommitted change
  also blocks your commit. The hook's message says so.
- **It costs a full test run per commit.** On harness-maker that is about 10 minutes.
- **`git commit --no-verify` skips the gate on a side branch.** The landing gate stops that
  commit at the protected branch. Editing files under `.git` by hand is not stopped.
- **No worktrees.** Sessions share one checkout. In a measured run with `claude -w`, neither
  session merged its branch back, so the rules now say not to create worktrees. Sharing the
  checkout gave 0 new regressions in three runs, because the gate tests the combined tree.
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

The gate's two earlier versions let regressions through when the test runner crashed or stopped
early. Both cases are now in `tests/test_gate.py`.

## License

MIT
