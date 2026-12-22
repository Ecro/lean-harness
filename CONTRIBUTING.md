# Contributing

Issues and pull requests are welcome, in English or Korean. One person maintains this project, so an
answer can take a while. For a new feature or a change to the rules, open an issue before you write
code.

## Report a bug

Use the [bug form](https://github.com/Ecro/lean-harness/issues/new?template=bug.yml). The most useful
report says which command you ran, what the gate printed, and what you expected instead. Report a
vulnerability as [SECURITY.md](SECURITY.md) says.

## Set up

You need git, Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff check . && uv run ruff format --check . && uv run pytest -q
```

CI runs the same commands on Python 3.11 and 3.13.

## Where things are

| path | what it is |
|---|---|
| `src/lean_harness/block.md` | the rules that `init` writes into `CLAUDE.md` and `AGENTS.md` |
| `src/lean_harness/pre-commit` | the gate: one script, installed as four hooks, that also runs `git land` |
| `src/lean_harness/cli.py` | `init` and `remove` |
| `specs/` | the intended behaviour, the decisions behind it, and the test for each |
| `docs/` | how the gate decides, and the measured results |

## Make a change

- **Fix a bug** with a test that fails before the fix.
- **Change a behaviour** together with its entry in `specs/`, in the same commit. Name the test that
  checks it as `tests/<file>.py::<test>`.
- **Change the rules in `block.md`** only with a [harness-eval](https://github.com/Ecro/harness-eval)
  result that shows what it gains and what it costs. You do not need to run it yourself: say in the issue
  what you expect the change to improve.
- **Change `README.md`** together with `README.ko.md`. `tests/test_docs.py` checks that both have the same
  sections, commands, links and table numbers. If you do not write Korean, copy the parts it checks and
  say so in the pull request. Everything else is in English only.
- **Keep it small.** The project adds only what a model does not do by itself, and it has no runtime
  dependencies.

## Release

For the maintainer. In one pull request, set the version in `pyproject.toml` and
`src/lean_harness/__init__.py`, and add its section to [CHANGELOG.md](CHANGELOG.md); a test checks that
the three agree. When that reaches `main`, CI tags `vX.Y.Z` and publishes the GitHub release with that
section as the notes.
