# lean-harness

Ten working rules for a coding agent and one git hook. They replace a much larger harness
([harness-maker](https://github.com/Ecro/harness-maker)): on the outcomes we could measure, the
results were the same.

## What it installs

- **A rules block** in `CLAUDE.md` (Claude Code) and `AGENTS.md` (Codex), between
  `<!-- lean-harness:begin -->` and `<!-- lean-harness:end -->`. Your own text outside the block
  is kept. The rules cover asking before guessing, getting the plan approved, keeping decisions
  and lessons in `NOTES.md`, keeping a living spec per area in `specs/<area>.md` and fixing
  issues against it, writing tests, one reviewer subagent, committing only your own files,
  and ending with a summary of assumptions and what is not verified.
- **A pre-commit gate** in `.git/hooks/pre-commit`. It runs the whole pytest suite on the working
  tree. If a test fails, it runs that test again, and then runs it at `HEAD` in a temporary
  checkout. The commit is blocked when a test passes at `HEAD` and fails now. A suite that does
  not run to the end also blocks (pytest exit codes other than 0 and 1). A test that passes on the
  re-run, or that already fails at `HEAD`, does not block. Hooks that run at the same time take
  turns. Each run is logged to `.git/lean-harness.log`.

That is the whole harness. The rules are enough for the work an agent already does well. The
gate is the part an instruction could not do: the agent decides it is finished, and the commit
is still checked.

## Use

```
uvx --from git+https://github.com/Ecro/lean-harness lean-harness init     # in your repository
uvx --from git+https://github.com/Ecro/lean-harness lean-harness remove
```

`init` can be run again. It updates the block in place and leaves everything else as it is. It
refuses to replace a pre-commit hook that it did not install. The hook lives in `.git`, so run
`init` again after a fresh clone.

The gate passes `-n 4` to pytest when `uv.lock` lists pytest-xdist. To set your own arguments:
`git config lean-harness.pytest-args "-n 8 -m 'not slow'"`.

## Limits

- **uv + pytest only.** The comparison at `HEAD` needs its own environment. Without uv, that
  environment could import the working tree and hide the regression.
- **The gate checks the whole working tree.** A failure in another session's uncommitted change
  also blocks your commit. The hook's message says so.
- **It costs a full test run per commit.** On harness-maker that is about 10 minutes.
- **`git commit --no-verify` skips the gate.** The rules tell the agent not to use it, but
  nothing enforces that.
- **What harness-maker made is not made here.** There are no SPEC, REVIEW or IRR documents.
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
it. The spec said the owner chose it and why, so the agent asked instead. Approval before code
was lower with the rule. The cause is not confirmed.

The gate's two earlier versions let regressions through when the test runner crashed or stopped
early. Both cases are now in `tests/test_gate.py`.

## License

MIT
