# Gate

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

## Sessions that share a checkout do not lose or leak work

Decision (owner, 2026-12-22): fix all eight defects of the 0.3.13 review. The first three below let a
session lose its work or let a regression into the protected branch.

- `git land` merges and checks in a temporary checkout. The checkout that has the protected branch does
  not change until the checks have passed, and then only by a fast-forward. Reason: a merge in place that
  had to be undone also undid what another session had staged there:
  `tests/test_shared_checkout.py::test_the_main_checkout_does_not_change_while_a_landing_is_checked`,
  `tests/test_shared_checkout.py::test_land_keeps_what_another_session_stages_during_the_checks`
- A landing stops, and changes nothing, when the main checkout has uncommitted changes to a file the
  branch changes: before the checks when they are already there, else after them:
  `tests/test_shared_checkout.py::test_land_stops_before_the_checks_when_the_branch_changes_a_file_edited_on_main`,
  `tests/test_shared_checkout.py::test_land_changes_nothing_when_such_an_edit_comes_during_the_checks`
- When the protected branch moved during the checks, the landing merges and checks again (three times at
  most): `tests/test_shared_checkout.py::test_land_merges_again_when_main_moved_during_the_checks`
- The landing checkout is prepared like the one of `HEAD` (submodules, then `lean-harness.setup`). A
  check whose git-ignored tool is missing there blocks, with the setting that makes it:
  `tests/test_shared_checkout.py::test_land_prepares_its_checkout_with_the_setup_command`
- A landing moves the protected branch only: when another branch is checked out there by then, it stops:
  `tests/test_shared_checkout.py::test_land_does_not_move_another_branch_checked_out_meanwhile`
- A check tests the code of the checkout it runs in, also when the environment has the project installed
  in editable mode from another one. A startup file moves the install's paths and keeps their order,
  because folders put first on `PYTHONPATH` would hide standard modules:
  `tests/test_real_pytest.py::test_the_startup_file_moves_an_editable_install`,
  `tests/test_real_pytest.py::test_a_clean_worktree_tests_its_own_code_with_an_editable_install`,
  `tests/test_real_pytest.py::test_land_tests_the_merge_not_the_editable_install_of_main`,
  `tests/test_real_pytest.py::test_a_staged_checkout_tests_its_own_code_with_an_editable_install`
- An index that another session holds for a moment is waited for (10 seconds):
  `tests/test_shared_checkout.py::test_an_index_that_another_session_holds_is_waited_for`
- A commit is blocked when the staged files changed while its checks ran. Only the tree that was checked
  is recorded as tested:
  `tests/test_shared_checkout.py::test_a_file_staged_during_the_checks_is_not_committed_untested`,
  `tests/test_shared_checkout.py::test_naming_the_files_commits_past_another_sessions_add`

## Failing tests are read by their whole name

- Test names may hold spaces, dashes and brackets in their parameters:
  `tests/test_real_pytest.py::test_a_regression_in_a_test_with_a_space_in_its_name_blocks`
- A failing test that `HEAD` does not have is a new failure and is named, also when its file exists at
  `HEAD`: `tests/test_real_pytest.py::test_a_new_failing_test_in_an_old_file_is_named`
- A rename alone does not turn a test that already failed into a new failure, but only when the old file
  was a test file: `tests/test_real_pytest.py::test_a_rename_alone_does_not_make_an_old_failure_new`,
  `tests/test_real_pytest.py::test_a_file_that_was_no_test_file_has_no_old_failures`
- On a work branch a renamed test file runs like an added one, and file names may hold any characters:
  `tests/test_real_pytest.py::test_a_renamed_and_edited_test_file_runs_on_a_work_branch`,
  `tests/test_real_pytest.py::test_a_test_file_with_a_non_ascii_name_runs_on_a_work_branch`,
  `tests/test_tests_kept.py::test_a_test_in_a_file_with_a_non_ascii_name_is_kept`

## The protected branch moves only to a tested tree

- This holds also for moves that git reports without the old value (`git branch -f`, `git update-ref`,
  `git checkout -B`): `tests/test_refs.py::test_a_forced_move_to_an_untested_tip_is_refused`

## Which CI commands are read

- A tool is found behind `uvx`, `uv tool run`, `uv run` options with a value, and leading `NAME=value`
  words. A pytest command with `$` before the tool is not read, because the gate rebuilds it and would lose
  the value; nor is any command with `${{` there: `tests/test_checks.py::test_a_command_the_shell_fills_in_before_the_tool_is_shown_not_run`,
  `tests/test_checks.py::test_more_ways_to_call_a_tool_are_read`,
  `tests/test_checks.py::test_a_variable_before_pytest_stays_a_variable`
- `a && b` is read as two commands when both are checks:
  `tests/test_checks.py::test_a_chain_of_checks_is_read_as_each_of_them`. Checks of one kind stay
  together, except pytest: `tests/test_checks.py::test_checks_of_one_kind_in_a_chain_stay_together`
- `init` shows what looks like a check and is not run, or is run without the step's `working-directory`
  or `env`. A silent miss reads as "covered":
  `tests/test_checks.py::test_init_names_the_ci_commands_the_gate_does_not_run_as_ci_does`

## Not covered yet

When the working tree holds nothing but the commit, the checks run in it. An edit that another session
makes there during the run, without `git add`, can change their result; the commit itself is not changed.


Keeping the tests `HEAD` had, and comparing failures test by test, read Python only. One command per
kind is chosen from CI, so a project with `cargo test` and `pytest` runs only the first.
