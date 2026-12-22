## Why

<!-- What is wrong or missing today. Link the issue if there is one. -->

## What changes

<!-- What someone who uses lean-harness will see differently, before and after. -->

## Checked

- [ ] `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` passes
- [ ] A changed behaviour has a test and its entry in `specs/`
- [ ] A changed `README.md` has the same change in `README.ko.md`
- [ ] A changed rule in `block.md` has a harness-eval result, or an issue that asks for one
