# Measured results

What lean-harness was measured to do, including the runs that went against it. The owner is simulated
in every run. Each version's own measurements are in [CHANGELOG.md](../CHANGELOG.md).

## Five arms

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

## A held-out saga

The tasks above were also used to tune lean-harness. `timelog`, a saga built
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

## Two more held-out tasks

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
