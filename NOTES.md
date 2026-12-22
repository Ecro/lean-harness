# Lessons

- In a hook or alias, drop the inherited `GIT_*` variables before running git with another `cwd`: git
  sets `GIT_DIR` for an alias that starts in a worktree, and it wins over `cwd`, so `git diff` read the
  wrong checkout.
- To list file names in a script, run git with `-z` and split on NUL; without it non-ASCII names come
  back quoted.
- To run the tests faster, start `uv run pytest -q <file>` once per test file in parallel: the whole suite
  takes about 30 s in one process, mostly waiting for git.
