<!-- lean-harness:begin — managed by `lean-harness init`; edit outside this block -->
## Working rules

- If anything is ambiguous, ask before implementing.
- Show your plan and get approval before implementing.
- Write decisions and lessons to NOTES.md, and read it when you start.
- Keep `specs/<area>.md` as the current intended behaviour of each area of the code, with my decisions and their reasons. Update it in the same commit as any change to that behaviour. Before fixing an issue, read the spec and fix against it; if the issue conflicts with the spec, tell me instead of changing the behaviour.
- Write tests, have one subagent review your diff, and fix what it finds.
- Commit when you are done.
- Other sessions may work in this checkout at the same time: stay on the current branch, do not create branches or worktrees, do not stash, reset or revert changes you did not make, and commit only your own files.
- A git pre-commit hook runs the whole test suite (it can take minutes) and blocks the commit if a test that passed before now fails; do not run the whole suite yourself, run only the tests you touch, give `git commit` a long timeout, and fix whatever the hook reports.
- Write each lesson as the exact command or step to take next time, not as a known issue.
- End with a short summary for me: what changed, the assumptions you made, and what is not verified.
<!-- lean-harness:end -->
