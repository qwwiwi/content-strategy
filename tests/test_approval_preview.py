"""Integration tests for scripts/build_approval_preview.py, run the way a user runs it."""

import base64
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_approval_preview.py"
SAMPLES = ROOT / "assets" / "drafts"


def run(*args: object) -> subprocess.CompletedProcess:
    """Run the preview script with the given arguments."""
    command = [sys.executable, "-B", str(SCRIPT), *map(str, args)]
    return subprocess.run(command, capture_output=True, text=True, check=False)


def draft(**fields: str) -> str:
    """Return a complete post draft with some header fields replaced."""
    head = {"unit": "post", "title": "Черновик", "stage": "интерес", "channel": "Канал",
            "cta": "Записаться", "next": "Бот", **fields}
    return "---\n" + "".join(f"{key}: {value}\n" for key, value in head.items()) + "---\n\nТекст поста.\n"


class ApprovalPreviewTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "drafts"
        self.folder.mkdir()
        self.out = Path(temp.name) / "preview.html"

    def build(self) -> str:
        result = run(self.folder, self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.out.read_text(encoding="utf-8")

    def test_samples_give_one_page_with_ready_and_waiting_drafts(self) -> None:
        result = run(SAMPLES, self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = self.out.read_text(encoding="utf-8")
        for part in ("черновиков: 4", "готово: 3", "ждёт: 1", "<mark>нет данных:", "data:image/svg+xml;base64,"):
            self.assertTrue(part in page, part)

    def test_gaps_are_named_and_the_draft_stays_on_the_page(self) -> None:
        (self.folder / "01.md").write_text(draft(next="", stage="доверие", title="Что это?"), encoding="utf-8")
        (self.folder / "02.md").write_text(draft(unit="reel", codeword="ГЛИНА"), encoding="utf-8")
        (self.folder / "03.md").write_text("Текст без шапки.", encoding="utf-8")
        page = self.build()
        for part in ("черновиков: 3", "ждёт: 3", "Не заполнено: куда ведёт (next)", "Этап «доверие»",
                     "вопросительный знак", "Нет обложки", "Нет раздела «## Подпись»", "Нет шапки",
                     "Текст без шапки."):
            self.assertTrue(part in page, part)

    def test_draft_text_cannot_inject_markup_or_pull_outside_files(self) -> None:
        secret = self.folder.parent / "outside.png"
        secret.write_bytes(b"\x89PNG outside the drafts folder")
        text = draft(title="<script>alert(1)</script>", cover="../outside.png", link="javascript:alert(1)")
        (self.folder / "01.md").write_text(text, encoding="utf-8")
        page = self.build()
        self.assertFalse("<script>" in page)
        self.assertFalse('href="javascript:' in page)
        self.assertFalse(base64.b64encode(secret.read_bytes()).decode() in page)

    def test_empty_folder_and_non_html_output_are_refused(self) -> None:
        self.assertEqual(run(self.folder, self.out).returncode, 1)
        self.assertFalse(self.out.exists())
        source = self.folder / "01.md"
        source.write_text(draft(), encoding="utf-8")
        self.assertEqual(run(self.folder, source).returncode, 1)
        self.assertEqual(source.read_text(encoding="utf-8"), draft())


if __name__ == "__main__":
    unittest.main()
