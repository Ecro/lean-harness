# Security

## Report a vulnerability

Report it privately with
[GitHub's form](https://github.com/Ecro/lean-harness/security/advisories/new), in English or Korean.
Please do not open a public issue. One person maintains this project, so there is no promised response
time.

Fixes go into the next release. Older releases do not get them, so update with `lean-harness init`.

## What the hooks run

- **The hooks run your project's own commands.** They read the lint, type and test commands from
  `.github/workflows` and run them on your machine, with your permissions, when you commit or run
  `git land`. Install lean-harness only in a repository whose CI commands you would run yourself.
- **The gate is not a sandbox.** It catches an agent's mistakes. It does not stop an agent, or a person,
  who edits `.git` by hand. [All limits](docs/gate.md#limits).
- **Nothing is sent anywhere by lean-harness itself.** The hooks write their log to
  `.git/lean-harness.log`. The commands they run may use the network, as `npm ci` does.
