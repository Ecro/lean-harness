"""`lean-harness init` installs the rules block, the gate and `git land`; `remove` takes them out."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

BEGIN, END = "<!-- lean-harness:begin", "<!-- lean-harness:end -->"
BLOCK_RE = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", re.DOTALL)
GATE_MARK = "lean-harness gate"
INSTRUCTION_FILES = ("CLAUDE.md", "AGENTS.md")  # Claude Code reads the first, Codex the second
# One script, four hooks: commits and merges are tested, a commit keeps the tests HEAD had, and the
# protected branch only moves to a tested tree (it dispatches on the name it is run under).
HOOKS = ("pre-commit", "pre-merge-commit", "commit-msg", "reference-transaction")
LAND = '!"$(git rev-parse --git-path hooks/pre-commit)" land'  # `git land [branch]`


def _git(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", *args], check=False, cwd=repo, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"lean-harness: git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout.strip()


def _hook_paths(repo: Path) -> list[Path]:
    """Honours core.hooksPath, so the gate lands where git will actually run it."""
    hooks = (repo / _git(repo, "rev-parse", "--git-path", "hooks")).resolve()
    return [hooks / name for name in HOOKS]


def _ignored(repo: Path, name: str) -> bool:
    p = subprocess.run(["git", "check-ignore", "-q", name], cwd=repo, check=False)
    return p.returncode == 0


def _ours(hook: Path) -> bool:
    return GATE_MARK in hook.read_text("utf-8", errors="replace")


def init(repo: Path) -> list[str]:
    top = Path(_git(repo, "rev-parse", "--show-toplevel"))
    found = _checks(top)
    if not found["checks"]:
        raise SystemExit(
            "lean-harness: found no lint, type or test command in .github/workflows and no uv.lock;"
            ' name them first with `git config --add lean-harness.check "<command>"`.'
            + "".join(f"\n  CI runs: {u['cmd']}" for u in found["unread"])
        )
    for hook in _hook_paths(top):
        if hook.exists() and not _ours(hook):
            raise SystemExit(
                f"lean-harness: {hook} already exists and is not ours; merge it by hand or remove it."
            )
    done = []
    block = files("lean_harness").joinpath("block.md").read_text("utf-8")
    for name in INSTRUCTION_FILES:
        path = top / name
        old = path.read_text("utf-8") if path.exists() else ""
        if not path.exists() and _ignored(top, name):
            # A new ignored file reaches no worktree or clone, but the project's own tests may
            # still read it, so the gate would compare a working tree that HEAD never has.
            done.append(f"skipped {name} (git ignores it)")
            continue
        if BLOCK_RE.search(old):
            new = BLOCK_RE.sub(lambda _: block, old, count=1)
        else:
            new = (old.rstrip() + "\n\n" if old.strip() else "") + block
        if new != old:
            path.write_text(new, encoding="utf-8")
            done.append(f"{'updated' if old else 'created'} {name}")
    gate = files("lean_harness").joinpath("pre-commit").read_text("utf-8")
    for hook in _hook_paths(top):
        if not hook.exists() or hook.read_text("utf-8") != gate:
            hook.parent.mkdir(parents=True, exist_ok=True)
            hook.write_text(gate, encoding="utf-8")
            hook.chmod(0o755)
            done.append(f"installed {hook}")
    branch = subprocess.run(
        ["git", "symbolic-ref", "--short", "-q", "HEAD"],
        cwd=top,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if branch and branch != _config(top, "lean-harness.branch"):
        _git(top, "config", "lean-harness.branch", branch)
        done.append(f"protected branch: {branch} (moves only to tested trees)")
    if _config(top, "alias.land") != LAND:
        _git(top, "config", "alias.land", LAND)
        done.append("added `git land <branch>` (merges a work branch through the full checks)")
    return done


def describe(top: Path) -> list[str]:
    found = _checks(top)
    out = [f"checks, from {found['source']}:"]
    for c in found["checks"]:
        out.append(f"  {c['kind']:6} {c['cmd']}  ({c['runs']})")
        if c.get("missing"):
            out.append(
                f"         ! {c['missing']} is not in this checkout yet: CI makes it in an "
                "earlier step. Make it here too, or the gate blocks every commit that runs it."
            )
    if found["unread"]:
        out.append(
            "CI commands the gate does not run as CI does (to run your own list instead, name every "
            'check with `git config --add lean-harness.check "<command>"`):'
        )
        out += [f"  {u['cmd']}  ({u['why']})" for u in found["unread"]]
    if found["setup"]:
        out.append(f"  prepares a checkout of HEAD with: {found['setup']}")
    return out


def _checks(top: Path) -> dict:
    """What the gate will run, asked of the gate itself so the two cannot disagree."""
    gate = files("lean_harness").joinpath("pre-commit")
    p = subprocess.run(
        [sys.executable, str(gate), "checks"], cwd=top, capture_output=True, text=True, check=True
    )
    return json.loads(p.stdout)


def _config(repo: Path, key: str) -> str:
    p = subprocess.run(
        ["git", "config", "--get", key], cwd=repo, capture_output=True, text=True, check=False
    )
    return p.stdout.strip()


def remove(repo: Path) -> list[str]:
    top = Path(_git(repo, "rev-parse", "--show-toplevel"))
    done = []
    for name in INSTRUCTION_FILES:
        path = top / name
        if not path.exists():
            continue
        old = path.read_text("utf-8")
        new = BLOCK_RE.sub("", old).rstrip()
        if new == old.rstrip():
            continue
        if new:
            path.write_text(new + "\n", encoding="utf-8")
        else:
            path.unlink()
        done.append(f"removed the block from {name}")
    for hook in _hook_paths(top):
        if hook.exists() and _ours(hook):
            hook.unlink()
            done.append(f"removed {hook}")
    if _config(top, "lean-harness.branch"):
        _git(top, "config", "--unset", "lean-harness.branch")
    if _config(top, "alias.land") == LAND:
        _git(top, "config", "--unset", "alias.land")
        done.append("removed `git land`")
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lean-harness", description=__doc__)
    ap.add_argument("command", choices=["init", "remove"])
    ap.add_argument("--dir", type=Path, default=Path.cwd(), help="repository (default: cwd)")
    args = ap.parse_args(argv)
    done = (init if args.command == "init" else remove)(args.dir)
    print("\n".join(done) if done else "nothing to change", file=sys.stderr)
    if args.command == "init":
        print(
            "\n".join(describe(Path(_git(args.dir, "rev-parse", "--show-toplevel")))),
            file=sys.stderr,
        )
        print(
            "The hook lives in .git, so run `lean-harness init` again after a fresh clone.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
