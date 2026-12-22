# Lessons

- In a hook or alias, drop the inherited `GIT_*` variables before running git with another `cwd`: git
  sets `GIT_DIR` for an alias that starts in a worktree, and it wins over `cwd`, so `git diff` read the
  wrong checkout.
- To list file names in a script, run git with `-z` and split on NUL; without it non-ASCII names come
  back quoted.
- To run the tests faster, start `uv run pytest -q <file>` once per test file in parallel: the whole suite
  takes about 30 s in one process, mostly waiting for git.
- To see whether a new gate test bites, copy the repository, undo the fix in the copy's
  `src/lean_harness/pre-commit`, and run the test there: it must fail. Two of fourteen did not.
- In a test that a check passes, also assert `"also fails at HEAD" not in stderr`: a check that fails on
  both sides lets the commit through.
- To run the slow test files in parallel: `uvx --with pytest-xdist --with-editable . pytest -q -n 4 tests`.
