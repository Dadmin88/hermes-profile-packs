from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_skill_settings", ROOT / "scripts" / "check_skill_settings.py")
assert SPEC and SPEC.loader
settings = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(settings)

REGISTRY = (
    "| Key | Values | Default | Meaning |\n|---|---|---|---|\n"
    "| `garden.zone` | a zone, detect | detect | Climate zone. |\n"
    "| `garden.beds` | names | (empty) | The beds in use. |\n"
)
SKILL = """---
name: plan-beds
description: "Plan the beds"
metadata:
  hermes:
    config:
      - {key: garden.zone, description: "Climate zone", default: "detect"}
      - {key: garden.beds, description: "Beds in use", default: ""}
---
# Plan Beds

## Configuration
- `garden.zone`: decides the sowing dates.
- `garden.beds`: the beds to plan.

## Procedure
1. Plan.
"""


class SkillSettingsTests(unittest.TestCase):
    def errors(self, skill: str, registry: str = REGISTRY, extra: dict[str, str] | None = None) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "docs" / "PORTABLE_SKILLS.md").write_text(registry, encoding="utf-8")
            for name, text in {"plan-beds": skill, **(extra or {})}.items():
                folder = root / "hermes-garden" / "profiles" / "garden-steward" / "skills" / name
                folder.mkdir(parents=True)
                (folder / "SKILL.md").write_text(text, encoding="utf-8")
            return "\n".join(settings.check(root)[0])

    def test_valid_settings_pass(self):
        self.assertEqual("", self.errors(SKILL))

    def test_a_skill_without_settings_is_left_alone(self):
        self.assertEqual("", self.errors(SKILL, extra={"simple": "---\nname: simple\n---\n# Simple\nJust do it.\n"}))

    def test_each_mistake_is_reported(self):
        cases = {
            "is not in docs": SKILL.replace("garden.zone", "garden.climate"),
            "the registry says 'detect'": SKILL.replace('default: "detect"', 'default: "8a"'),
            "does not explain 'garden.zone'": SKILL.replace("- `garden.zone`: decides the sowing dates.\n", ""),
            "no '## Configuration' section": SKILL.replace("## Configuration", "## Notes"),
            "has no description": SKILL.replace('description: "Climate zone", ', ""),
            "not valid YAML": SKILL.replace("name: plan-beds", "name: [plan-beds"),
        }
        for message, text in cases.items():
            with self.subTest(message):
                self.assertIn(message, self.errors(text))

    def test_a_registry_row_nobody_reads_is_reported(self):
        unused = REGISTRY + "| `garden.tools` | names | (empty) | Tools at hand. |\n"
        self.assertIn("no skill reads 'garden.tools'", self.errors(SKILL, registry=unused))

    def test_the_repository_passes(self):
        errors, checked = settings.check(ROOT)
        self.assertEqual([], errors)
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
