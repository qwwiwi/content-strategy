"""Checks that the skill documents stay consistent: links, sections, install paths."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name: str) -> str:
    """Return the text of a repository file."""
    return (ROOT / name).read_text(encoding="utf-8")


class FramingAndInstallTest(unittest.TestCase):
    def test_title_has_no_event_framing(self) -> None:
        for name in ("SKILL.md", "README.md"):
            heading = next(line for line in read(name).splitlines() if line.startswith("# "))
            self.assertNotIn("эфир", heading.lower(), name)

    def test_readme_installs_for_claude_code_and_codex(self) -> None:
        readme = read("README.md")
        self.assertIn(".claude/skills/content-strategy", readme)
        self.assertIn(".codex/skills/content-strategy", readme)


if __name__ == "__main__":
    unittest.main()
