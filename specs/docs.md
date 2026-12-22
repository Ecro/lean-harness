# Documents

Written for people who meet the project for the first time, and for those who want to contribute.

## Languages

Decision (owner, 2026-12-22): the README is in English and Korean, and everything else is in English
only. Reason: these are the two languages one maintainer can keep correct.

- The two READMEs have the same sections, commands, links and table numbers. The wording is not
  compared, so a changed sentence still has to be carried over by hand:
  `tests/test_docs.py::test_the_korean_readme_matches_the_english_one`,
  `tests/test_docs.py::test_a_change_to_one_readme_alone_is_seen`

## What goes where

Decision (owner, 2026-12-22): the README is short, and starts with what the project is and how to
install it. The results that went against lean-harness stay in it.

- `docs/gate.md` holds how the gate decides and all its limits, `docs/results.md` all measured results.
  Links between the documents lead to a file and a heading that exist:
  `tests/test_docs.py::test_the_links_between_documents_work`,
  `tests/test_docs.py::test_a_link_to_a_missing_file_or_heading_is_seen`
- The README keeps the `lean-harness.setup` line that links a venv, because the gate's own message sends
  people there:
  `tests/test_checks.py::test_the_readme_setup_links_a_ci_venv_into_the_checkout_of_head`
- There is no code of conduct, because it needs a public contact address (owner, 2026-12-22, in the
  approved plan).
