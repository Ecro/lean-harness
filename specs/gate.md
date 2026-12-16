# Gate: spec lines and Rust checks

This spec starts on 2026-12-16 and holds only the behaviours changed since then. The rest of the gate
is described in the README under "How the gate decides".

## A spec line names a real test, in any language

Decision (owner, 2026-12-16): the gate must fit projects in any language, and stay light. So there is
one form for every language, `<path>::<name>`, the form Python already had, and no parser per language.

- In a `.py` file the test is a `def <name>(`: `tests/test_gate.py::test_specs_must_name_real_tests`
- In a file with any other extension the test is the name followed by `(` anywhere in that file
  (`fn name(`, `func Name(`, `void name(`). A call of that name passes as well as its definition;
  that is the price of having no parser per language:
  `tests/test_gate.py::test_specs_name_tests_in_any_language`
- Only the last name after `::` is looked up, so a reference with a module in the middle
  (`::tests::hit` after a `.rs` path) finds `hit`:
  `tests/test_gate.py::test_specs_name_tests_in_any_language`
- As before, only what the commit breaks blocks it: a reference on a spec line the commit adds, or one
  whose test existed at `HEAD`: `tests/test_gate.py::test_a_reference_that_was_already_stale_does_not_block`,
  `tests/test_gate.py::test_removing_a_test_the_spec_names_blocks`

## `cargo fmt --check` is the format check

- A CI step that runs `cargo fmt` with `--check` is read as the format check and runs on every commit,
  like `ruff format`. Without `--check` the command rewrites files, so it is not read as a check:
  `tests/test_checks.py::test_cargo_fmt_is_a_format_check_only_with_check`

## Not covered yet

Keeping the tests `HEAD` had, and comparing failures test by test, read Python only. One command per
kind is chosen from CI, so a project with `cargo test` and `pytest` runs only the first.
