"""Checks that the skill documents stay consistent: links, sections, install paths."""

import re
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


class StandardsTest(unittest.TestCase):
    NAMES = ("reel.md", "youtube.md", "headlines.md", "announcement.md")

    def test_each_standard_has_rules_and_both_examples(self) -> None:
        for name in self.NAMES:
            path = ROOT / "references" / "standards" / name
            self.assertTrue(path.is_file(), f"missing {name}")
            text = path.read_text(encoding="utf-8")
            for heading in ("## Правила", "## Хороший пример", "## Плохой пример"):
                self.assertTrue(heading in text, f"{name}: no {heading}")

    def test_skill_says_when_to_read_each_standard(self) -> None:
        skill = read("SKILL.md")
        for name in self.NAMES:
            self.assertTrue(f"references/standards/{name}" in skill, f"SKILL.md does not point to {name}")


class RhythmTest(unittest.TestCase):
    def test_rhythm_template_covers_the_week_and_is_referenced(self) -> None:
        path = ROOT / "references" / "rhythm.md"
        self.assertTrue(path.is_file(), "missing rhythm.md")
        text = path.read_text(encoding="utf-8")
        for day in ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"):
            self.assertTrue(f"| {day} |" in text, f"no row for {day}")
        self.assertTrue("references/rhythm.md" in read("SKILL.md"), "SKILL.md does not point to rhythm.md")

    def test_both_week_tables_have_a_stage_column(self) -> None:
        text = read("references/rhythm.md")
        tables = [line for line in text.splitlines() if line.startswith("| День |")]
        self.assertEqual(len(tables), 2)
        for header in tables:
            self.assertIn("| Этап |", header)
        self.assertIn("| Воскресенье | | продажа |", text)


class StrategyTest(unittest.TestCase):
    def test_strategy_covers_business_events_channels_and_emotion(self) -> None:
        text = read("references/strategy.md")
        for heading in ("Пойми бизнес", "Выбери конверсионное событие", "Разложи площадки", "Выбери категорию", "Найди эмоцию", "Собери план"):
            self.assertRegex(text, rf"(?m)^## \d\. {heading}")
        self.assertIn("references/strategy.md", read("SKILL.md"))

    def test_description_fits_the_skill_limit(self) -> None:
        line = next(row for row in read("SKILL.md").splitlines() if row.startswith("description: "))
        self.assertLessEqual(len(line) - len("description: "), 1024)


class LinksTest(unittest.TestCase):
    def test_relative_links_lead_to_existing_files(self) -> None:
        for doc in ROOT.rglob("*.md"):
            for target in re.findall(r"\]\(([^)#:\s]+)(?:#[^)]*)?\)", doc.read_text(encoding="utf-8")):
                self.assertTrue((doc.parent / target).exists(), f"{doc.name} -> {target}")


if __name__ == "__main__":
    unittest.main()
