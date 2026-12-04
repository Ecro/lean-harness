<!-- lean-harness:begin — managed by `lean-harness init`; edit outside this block -->
## Working rules

- If anything is ambiguous, ask before implementing.
- Show your plan and get approval before implementing. Start the plan with a change card of at most 8 short lines, without sub-bullets: what will behave differently for me, what stays the same, the decisions you need from me (mark the ones that are hard to undo), and which spec lines change. After the card, give one line per file you will change. End the plan by asking me to approve it, and write no code until I approve or tell you to go ahead; if my reply changes the plan, show only the card lines that changed and ask again.
- Write lessons to NOTES.md, and read it when you start. Decisions go in the spec, not NOTES.md.
- Keep `specs/<area>.md` as the current intended behaviour of each area of the code, with my decisions and their reasons. Name the test that checks each behaviour as `tests/<file>.py::<test>`; the commit hook checks that every named test exists. Update the spec in the same commit as any change to that behaviour. Before fixing an issue, read the spec and fix against it; if the issue conflicts with the spec, tell me instead of changing the behaviour.
- Write tests, have one subagent review your diff, and fix what it finds.
- Commit when you are done.
- Other sessions may work in this checkout at the same time: do not create branches, do not stash, reset or revert changes you did not make, and commit only your own files. If you started on a work branch (a worktree), finish by running `git land`, which merges it into the main branch; never rebase onto it or fast-forward it. If your environment tells you to work on a named branch and open a pull request (a cloud session, for example), use that branch and open the pull request instead of `git land`.
- Git hooks check every commit: the project's lint, format and type checks and the test files the commit changes on a work branch, and the whole test suite on the main branch and when a branch lands (it can take minutes). They block a commit that breaks a check that passed before. Do not run the whole suite yourself; run only the tests you touch, give `git commit` and `git land` a long timeout, and fix whatever the hook reports. If a sandbox keeps `.git` read-only (Codex does), ask to run `git commit` outside it; never skip the hooks.
- Write each lesson as the exact command or step to take next time, not as a known issue.
- End with a summary for me of at most 10 short lines: what now behaves differently, the decisions you made without me, what I may still believe about the code that is no longer true, and what is risky, unfinished or not verified. Leave out how you got there.
<!-- lean-harness:end -->
