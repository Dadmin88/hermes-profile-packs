#!/usr/bin/env python3
"""Check the settings that role-owned skills declare against docs/PORTABLE_SKILLS.md.

A skill that declares no `metadata.hermes.config` is not looked at.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"^\| `([a-z_]+(?:\.[a-z_]+)+)` \|[^|]*\|([^|]*)\|", re.M)


def registry(root: Path) -> dict[str, str]:
    """Each registered key and its default; `(empty)` stands for an empty string."""
    text = (root / "docs" / "PORTABLE_SKILLS.md").read_text(encoding="utf-8")
    return {key: "" if default.strip() == "(empty)" else default.strip() for key, default in ROW.findall(text)}


def check(root: Path) -> tuple[list[str], int]:
    known, used, errors, checked = registry(root), set(), [], 0
    for path in sorted(root.glob("hermes-*/profiles/*/skills/*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        parts = re.split(r"^---\s*$", text, maxsplit=2, flags=re.M)
        if len(parts) < 3 or "config:" not in parts[1]:
            continue
        rel = path.relative_to(root).as_posix()
        try:
            front = yaml.safe_load(parts[1]) or {}
        except yaml.YAMLError as exc:
            errors.append(f"{rel}: frontmatter is not valid YAML ({exc})")
            continue
        declared = ((front.get("metadata") or {}).get("hermes") or {}).get("config")
        if not declared:
            continue
        checked += 1
        section = re.search(r"^## Configuration\s*$(.*?)(?=^## |\Z)", parts[2], re.M | re.S)
        if not section:
            errors.append(f"{rel}: declares settings but has no '## Configuration' section")
        for item in [declared] if isinstance(declared, dict) else declared:
            key, default = item.get("key"), item.get("default")
            if not item.get("description"):
                errors.append(f"{rel}: setting {key!r} has no description, so Hermes ignores it")
            if key not in known:
                errors.append(f"{rel}: setting {key!r} is not in docs/PORTABLE_SKILLS.md")
                continue
            used.add(key)
            if str("" if default is None else default) != known[key]:
                errors.append(f"{rel}: default of {key!r} is {default!r}, the registry says {known[key]!r}")
            if section and f"`{key}`" not in section.group(1):
                errors.append(f"{rel}: '## Configuration' does not explain {key!r}")
    errors += [f"docs/PORTABLE_SKILLS.md: no skill reads {key!r}" for key in known if key not in used]
    return errors, checked


def main() -> int:
    errors, checked = check(ROOT)
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        return 1
    print(f"Skill settings are valid: {checked} skill(s) declare them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
