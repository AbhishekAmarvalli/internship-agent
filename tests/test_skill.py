"""Tests for the OpenCode skill packaging."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / ".opencode" / "skills" / "internship-agent"
ROOT_SKILL = ROOT / "SKILL.md"
LOCAL_SKILL = SKILL_DIR / "SKILL.md"


def _frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise AssertionError("missing opening frontmatter")
    data: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return data
        if ":" in line:
            key, value = line.split(":", 1)
            data[key.strip()] = value.strip()
    raise AssertionError("missing closing frontmatter")


class SkillPackagingTests(unittest.TestCase):
    def test_root_skill_is_an_advertised_opencode_skill(self) -> None:
        text = ROOT_SKILL.read_text(encoding="utf-8")
        fm = _frontmatter(text)
        self.assertEqual(fm.get("name"), "Internship Agent")
        self.assertGreater(len(fm.get("description", "")), 40)
        self.assertIn("internship", fm["description"].lower())
        self.assertNotIn("opencode/autoinvoke: false", text)
        self.assertNotIn("disable-model-invocation: true", text)
        self.assertIn("python -X utf8 -m internship_agent status", text)
        self.assertIn("--dry-run", text)

    def test_project_local_skill_is_discoverable_and_points_to_canonical(self) -> None:
        text = LOCAL_SKILL.read_text(encoding="utf-8")
        fm = _frontmatter(text)
        self.assertEqual(fm.get("name"), "Internship Agent")
        self.assertTrue(fm.get("description"))
        self.assertIn("../../../SKILL.md", text)
        self.assertTrue((SKILL_DIR / "../../../SKILL.md").resolve() == ROOT_SKILL.resolve())

    def test_reference_files_exist_and_are_linked(self) -> None:
        local_text = LOCAL_SKILL.read_text(encoding="utf-8")
        for name in ("operations.md", "configuration.md", "troubleshooting.md"):
            ref = SKILL_DIR / "references" / name
            self.assertTrue(ref.is_file(), f"missing reference {ref}")
            self.assertIn(name, local_text)
            self.assertIn(name, ROOT_SKILL.read_text(encoding="utf-8"))

    def test_skill_documents_guardrails(self) -> None:
        text = ROOT_SKILL.read_text(encoding="utf-8")
        for needle in (
            "Never expose secrets",
            "Never commit ignored data",
            "data/agent.db",
            "allow_onsite_outside_india = false",
            "Resend",
            "onboarding@resend.dev",
        ):
            self.assertIn(needle, text)

    def test_readme_mentions_skill_usage(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("## Use as an OpenCode skill", readme)
        self.assertIn(".opencode/skills/internship-agent/SKILL.md", readme)
        self.assertIn("~/.config/opencode/skills/internship-agent", readme)


if __name__ == "__main__":
    unittest.main()
