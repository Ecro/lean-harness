# Gate

This spec starts on 2026-12-16 and holds only the behaviours changed since then. The rest of the gate
is described in `docs/gate.md`.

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

- A CI step that runs `cargo fmt` with `--check` is read as the format check, like `ruff format`. Without
  `--check` the command rewrites files, so it is not read as a check:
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
- A check that fails now and could not even be built in the checkout of `HEAD` blocks. That is no failure of
  `HEAD`'s code: `tests/test_checks.py::test_a_checkout_of_head_that_cannot_build_excuses_nothing`
- A recorded pass of `HEAD` is used again; a recorded failure is not, and `HEAD` is checked again. Reason: one
  commit made while a system library was missing had switched the check off for the whole branch, and the
  cost falls only on a check that fails anyway:
  `tests/test_checks.py::test_a_failure_recorded_in_a_broken_environment_excuses_nothing_later`
- A landing does not replace a git-ignored file in the main checkout:
  `tests/test_other_runners.py::test_a_landing_does_not_overwrite_an_ignored_file`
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

- A tool is found behind `uvx`, `uv tool run`, `uv run` options with a value, and leading `NAME=value` words.
  A pytest command with `$` before the tool is not read, because the gate rebuilds it and would lose the
  value; nor is any command with `${{` anywhere, which only CI can fill in:
  `tests/test_checks.py::test_a_command_the_shell_fills_in_before_the_tool_is_shown_not_run`,
  `tests/test_checks.py::test_more_ways_to_call_a_tool_are_read`,
  `tests/test_checks.py::test_a_variable_before_pytest_stays_a_variable`
- `a && b` is read as two commands when both are checks:
  `tests/test_checks.py::test_a_chain_of_checks_is_read_as_each_of_them`. Checks of one kind stay
  together, except pytest: `tests/test_checks.py::test_checks_of_one_kind_in_a_chain_stay_together`
- One command runs per kind of check, and for tests one per runner, so `cargo test` does not leave out vitest:
  `tests/test_other_runners.py::test_one_command_per_test_runner_is_read_from_ci`
- `init` shows what looks like a check and is not run, or is run without the step's `working-directory`
  or `env`. A silent miss reads as "covered":
  `tests/test_checks.py::test_init_names_the_ci_commands_the_gate_does_not_run_as_ci_does`

## Tests outside Python are compared one by one

Decision (owner, 2026-12-22): the gate must work on TypeScript and Rust projects that go in through pull
requests. Reason: most of the owner's work is in such projects, where one old failure made the whole suite
guard nothing. There is still no parser per language: the gate reads the results the runner itself prints
(vitest's JUnit file, node's TAP output, `cargo test`'s lists).

- A test that fails now and not at `HEAD` blocks, also when others already failed, and is named:
  `tests/test_other_runners.py::test_a_vitest_regression_blocks_on_main_while_another_test_already_fails`,
  `tests/test_other_runners.py::test_a_node_regression_blocks_while_another_test_already_fails`,
  `tests/test_other_runners.py::test_a_cargo_regression_blocks_while_another_test_already_fails`
- Tests with one name are told apart by how many of them fail:
  `tests/test_other_runners.py::test_a_failure_with_a_name_that_already_fails_is_still_new`
- As with pytest, a pass on the re-run drops a flaky failure, and renaming a file does not make its old
  failures new: `tests/test_other_runners.py::test_a_flaky_vitest_test_does_not_block`,
  `tests/test_other_runners.py::test_a_renamed_vitest_file_keeps_its_old_failures`,
  `tests/test_other_runners.py::test_a_renamed_cargo_test_file_keeps_its_old_failures`
- A failure that takes another form on the re-run (an assertion, then a crash) is not flaky:
  `tests/test_other_runners.py::test_a_failure_that_changes_its_form_on_the_rerun_is_not_flaky`
- A test that is flaky at `HEAD` is not recorded as failing there:
  `tests/test_other_runners.py::test_a_test_that_is_flaky_at_head_is_not_recorded_as_failing_there`
- A cargo test program that crashes counts as a failure of its own, however cargo prints it:
  `tests/test_other_runners.py::test_a_crash_is_seen_however_cargo_prints_it`
- A failure whose name holds the path of the checkout is the same failure in another checkout:
  `tests/test_other_runners.py::test_an_old_failure_named_by_its_place_is_old`
- Each checkout builds Rust code in its own `target` folder; a `CARGO_TARGET_DIR` that checkouts share is not
  used. A temporary checkout's folder is beside it, where no linter finds it
  (`tests/test_other_runners.py::test_the_build_of_a_landing_is_not_in_the_checkout`). Reason: cargo took
  `HEAD`'s newer build for the edited code's, so the second try of a broken commit passed:
  `tests/test_other_runners.py::test_checkouts_that_share_a_cargo_target_folder_test_their_own_code`
- Output that is not UTF-8 does not stop the gate:
  `tests/test_other_runners.py::test_output_that_is_not_utf8_does_not_stop_the_gate`
- A run that was killed has no result, whatever it had printed:
  `tests/test_other_runners.py::test_a_killed_cargo_run_is_no_result`
- Results that cannot be read block, also when `HEAD` has none either, and so does code that does not compile:
  `tests/test_other_runners.py::test_a_run_without_a_readable_result_blocks_also_when_head_has_none`,
  `tests/test_other_runners.py::test_code_that_does_not_compile_blocks`
- A run that fails without a failing test (an error outside any test) counts as one failure of its own:
  `tests/test_other_runners.py::test_a_run_that_fails_without_a_failing_test_blocks`
- The gate sets the reporters and drops `--bail`, and runs vitest and node with `CI=true`, so that a missing
  snapshot fails as it does in CI:
  `tests/test_other_runners.py::test_the_gate_replaces_reporters_and_stop_early_options_of_ci`
- A command with a pipe, a redirect or `&&` still passes or fails as a whole, because there is no place to add
  an argument, and so does a vitest or node command with a `$`, whose value would be lost:
  `tests/test_other_runners.py::test_a_command_the_gate_cannot_add_to_passes_or_fails_as_a_whole`,
  `tests/test_other_runners.py::test_a_command_with_a_shell_variable_is_not_rebuilt`
- On a work branch the vitest and node test files that a commit changes run, when CI's command would run them:
  `tests/test_other_runners.py::test_a_work_branch_commit_runs_the_vitest_files_it_changes`,
  `tests/test_other_runners.py::test_a_work_branch_commit_runs_the_node_test_files_it_changes`,
  `tests/test_other_runners.py::test_a_changed_node_test_is_found_as_node_finds_it`. A word after an option is
  taken for its value and not for a file filter, because a wrong filter would leave a changed file out without
  a word: `tests/test_other_runners.py::test_the_value_of_an_option_does_not_leave_out_a_changed_file`
- A changed test file that vitest's own config leaves out (a browser test, say) is named and does not block:
  `tests/test_other_runners.py::test_a_changed_file_that_vitest_does_not_collect_is_named_and_does_not_block`
- Merging the protected branch (or a remote's copy of it) into a work branch passes what already fails there,
  for tests and for whole commands. What only the merge breaks blocks, and so does what any other merged
  branch brings:
  `tests/test_other_runners.py::test_merging_main_into_a_work_branch_passes_what_main_already_fails`
- On a work branch cargo's lint and format checks run only when the commit changes Rust files, and its tests
  do not run, because compiling takes minutes:
  `tests/test_other_runners.py::test_cargo_checks_run_on_a_work_branch_only_when_rust_files_change`,
  `tests/test_other_runners.py::test_a_chain_that_starts_with_cargo_runs_on_every_commit`

## Tests outside Python are kept by number

Decision (owner, 2026-12-22, in the approved plan): count tests, do not name them. Reason: names would need a
parser per language.

- In JavaScript, TypeScript and Rust a commit may not have fewer tests that run than `HEAD` had, over all its
  files and per language. Deleted, commented-out, `skip`, `only`, `todo` and `#[ignore]` tests do not run:
  `tests/test_tests_kept.py::test_a_dropped_test_outside_python_blocks`
- `skipIf`, `runIf` and `cfg_attr(..., ignore)` tests run under a condition. Removing one is a loss, and so is
  putting a condition on a test that had none:
  `tests/test_tests_kept.py::test_a_removed_conditional_test_outside_python_blocks`
- Switching off a group (`describe.skip`) or all tests but one (`.only`) blocks, however many tests the commit
  adds: `tests/test_tests_kept.py::test_switching_off_a_group_is_not_made_up_for_by_new_tests`
- A landing compares the merged tests with the protected branch's, because a conflict resolved by hand can
  lose some and no commit's own check sees it. `Removes-test:` lines of the branch's commits count:
  `tests/test_other_runners.py::test_a_landing_blocks_when_a_merge_on_the_branch_lost_tests_of_main`
- Renamed and moved tests, and new tests that are skipped, pass:
  `tests/test_tests_kept.py::test_renamed_moved_and_new_skipped_tests_outside_python_pass`
- Each `Removes-test: <file>::<test>` line allows one test, and `Removes-test: <file>` a whole file:
  `tests/test_tests_kept.py::test_a_removed_test_file_outside_python_needs_its_name_in_the_message`

## `git land --check` is the full check before a pull request

Decision (owner, 2026-12-04 and 2026-12-22): no pre-push hook; one command that the rules name.

- It runs every check on the branch merged with the newest protected branch, fetched from the remote, in a
  temporary checkout. No branch and no file in the checkout changes, and it says so when uncommitted changes
  are left out:
  `tests/test_shared_checkout.py::test_land_check_runs_everything_on_the_merge_with_the_newest_main_and_moves_nothing`
- A conflict is named: `tests/test_shared_checkout.py::test_land_check_names_a_conflict_with_main`
- It stops when it cannot fetch the newest protected branch, because an old copy could pass where the newest
  does not: `tests/test_shared_checkout.py::test_land_check_stops_when_it_cannot_fetch_the_newest_main`. It
  reaches the remote with the caller's own git settings:
  `tests/test_shared_checkout.py::test_land_check_reaches_the_remote_the_way_the_callers_git_does`
- The branch is resolved before the temporary checkout is made (there `HEAD` is the main branch), here and in
  a landing: `tests/test_shared_checkout.py::test_land_resolves_the_branch_before_it_leaves_the_checkout`
- The checks do not see the variables git sets for the merge around them:
  `tests/test_shared_checkout.py::test_a_check_does_not_see_the_merge_around_it`
- Neither passes when the checks did not run, for example because the hook is missing:
  `tests/test_shared_checkout.py::test_land_does_not_pass_when_the_checks_did_not_run`
- Its merge is thrown away, so it is not signed. A merge that git cannot commit is not reported as a failed
  check: `tests/test_shared_checkout.py::test_land_check_does_not_sign_and_says_when_a_merge_cannot_be_made`
- A run that is stopped removes its temporary checkout, and the next one removes those of killed processes,
  which it knows by a lock they no longer hold:
  `tests/test_shared_checkout.py::test_a_stopped_land_check_leaves_no_checkout_behind`,
  `tests/test_shared_checkout.py::test_a_checkout_of_a_killed_process_is_removed_by_the_next_one`
- Without a remote it uses the local protected branch:
  `tests/test_shared_checkout.py::test_land_check_without_a_remote_uses_the_local_main`
- A shallow clone that shares no commit with the protected branch is told to fetch the rest:
  `tests/test_shared_checkout.py::test_land_check_in_a_shallow_clone_says_what_is_missing`

## Not covered yet

When the working tree holds nothing but the commit, the checks run in it. An edit that another session
makes there during the run, without `git add`, can change their result; the commit itself is not changed.

Go and jest tests pass or fail as a whole, and Go tests are not counted. A commit that removes one JavaScript
or Rust test and adds another keeps the number, so it passes. Nothing makes an agent run `git land --check`;
it is a rule.
