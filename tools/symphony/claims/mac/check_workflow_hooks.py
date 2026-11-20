#!/usr/bin/env python3
"""Static check: Symphony WORKFLOW front-matter hook indentation and codex policy.

Exits 0 on PASS. Does not print secrets. Intended for install + repo smoke.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REQUIRED_HOOK_KEYS = ("timeout_ms", "after_create", "before_run", "after_run")


def front_matter(text: str) -> tuple[list[str], int]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing opening --- front matter")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i], i + 1
    raise ValueError("missing closing --- front matter")


def check(path: Path) -> list[str]:
    errors: list[str] = []
    text = path.read_text(encoding="utf-8")
    try:
        fm, _ = front_matter(text)
    except ValueError as e:
        return [str(e)]

    hooks_idx = None
    for i, line in enumerate(fm):
        if line == "hooks:":
            hooks_idx = i
            break
    if hooks_idx is None:
        return ["hooks: key missing"]

    # Collect immediate children of hooks: (exactly two leading spaces, then key).
    children: dict[str, int] = {}
    for j in range(hooks_idx + 1, len(fm)):
        line = fm[j]
        if not line.strip():
            continue
        if re.match(r"^[A-Za-z0-9_]+:", line):
            break  # next top-level key
        m = re.match(r"^  ([A-Za-z0-9_]+):", line)
        if m:
            children[m.group(1)] = j + 2  # approximate file line (after opening ---)
            continue
        # Nested content under a hook value must be deeper than 2 spaces.
        if line.startswith("  ") and not line.startswith("    ") and not line.startswith("  #"):
            # two-space non-key lines under hooks are unexpected (except comments)
            if not re.match(r"^  [A-Za-z0-9_]+:", line):
                errors.append(f"unexpected two-space line under hooks: {line!r}")

    for key in REQUIRED_HOOK_KEYS:
        if key not in children:
            # Detect common failure: unindented after_create sibling of hooks
            bare = any(re.match(rf"^{key}:", line) for line in fm)
            if bare:
                errors.append(
                    f"{key} is not indented under hooks: (would cause "
                    "workflow_parse_error / Invalid block scalar indentation)"
                )
            else:
                errors.append(f"hooks.{key} missing")

    joined = "\n".join(fm)
    if "app-server" not in joined:
        errors.append("codex.command must reference Codex app-server")
    if not re.search(r"(?m)^\s*type:\s*readOnly\s*$", joined):
        errors.append("turn_sandbox_policy.type must be readOnly")
    if not re.search(r"(?m)^\s*networkAccess:\s*(true|false)\s*$", joined):
        errors.append("turn_sandbox_policy.networkAccess must be true or false")

    return errors


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="WORKFLOW.md / WORKFLOW.mac.md paths to check",
    )
    args = p.parse_args()
    failed = 0
    for path in args.paths:
        errs = check(path)
        if errs:
            failed = 1
            print(f"FAIL {path}")
            for e in errs:
                print(f"  - {e}")
        else:
            print(f"PASS {path}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
