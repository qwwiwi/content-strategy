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

    def test_symlink_out_of_the_folder_is_not_read(self) -> None:
        outside = self.folder.parent / "outside.md"
        outside.write_text(draft(title="Чужой файл"), encoding="utf-8")
        (self.folder / "01.md").symlink_to(outside)
        page = self.build()
        self.assertFalse("Чужой файл" in page)
        self.assertTrue("Не обычный файл из папки черновиков" in page)

    def test_broken_link_and_folder_named_as_a_draft_do_not_stop_the_build(self) -> None:
        (self.folder / "01.md").symlink_to(self.folder / "missing.md")
        (self.folder / "02.md").mkdir()
        page = self.build()
        self.assertTrue("ждёт: 2" in page)
        self.assertEqual(page.count("Не обычный файл из папки черновиков"), 2)

    def test_links_with_stars_survive_and_bold_still_works(self) -> None:
        body = ("https://example.com/a**b**c\n\n**https://example.com/bold**\n\n"
                "**Смотри https://example.com/end.**\n\nПуть https://example.com/src/**")
        (self.folder / "01.md").write_text(draft() + "\n" + body + "\n", encoding="utf-8")
        page = self.build()
        for url in ("https://example.com/a**b**c", "https://example.com/bold",
                    "https://example.com/end", "https://example.com/src/**"):
            self.assertTrue(f'<a href="{url}" rel="noreferrer">{url}</a>' in page, url)
        self.assertTrue('<b><a href="https://example.com/bold"' in page)
        self.assertTrue("example.com/end</a>.</b>" in page)

    def test_video_must_be_inside_the_folder_and_only_file_names_are_shown(self) -> None:
        (self.folder.parent / "outside.mp4").write_bytes(b"video")
        (self.folder / "inside.mp4").write_bytes(b"video")
        (self.folder / "01.md").write_text(draft(video="../outside.mp4"), encoding="utf-8")
        (self.folder / "02.md").write_text(draft(video=str(self.folder / "inside.mp4")), encoding="utf-8")
        (self.folder / "03.md").write_text(draft(video="C:\\Users\\me\\clip.mp4", cover="/home/me/face.png"),
                                           encoding="utf-8")
        page = self.build()
        self.assertTrue("готово: 1" in page)
        for part in ("Видео не найдено в папке черновиков: outside.mp4", "Видео: inside.mp4",
                     "Видео: clip.mp4", "Обложка не открывается: face.png"):
            self.assertTrue(part in page, part)
        for part in (str(self.folder), "../outside", "Users", "/home/me"):
            self.assertFalse(part in page, part)

    def test_youtube_link_repeated_twice_is_not_one_link(self) -> None:
        (self.folder / "cover.png").write_bytes(b"png")
        head = draft(unit="youtube", cover="cover.png")
        link = "https://example.com/gift"
        (self.folder / "01.md").write_text(f"{head}\n## Описание\n\n{link}\n\n{link}\n", encoding="utf-8")
        self.assertTrue("ровно одна ссылка" in self.build())

    def test_reel_without_a_codeword_says_so_explicitly(self) -> None:
        (self.folder / "cover.png").write_bytes(b"png")
        text = draft(unit="reel", cover="cover.png", codeword="нет") + "\n## Подпись\n\nСохрани шаг.\n"
        (self.folder / "01.md").write_text(text, encoding="utf-8")
        self.assertTrue("готово: 1" in self.build())

    def test_empty_folder_and_non_html_output_are_refused(self) -> None:
        self.assertEqual(run(self.folder, self.out).returncode, 1)
        self.assertFalse(self.out.exists())
        source = self.folder / "01.md"
        source.write_text(draft(), encoding="utf-8")
        self.assertEqual(run(self.folder, source).returncode, 1)
        self.assertEqual(source.read_text(encoding="utf-8"), draft())


if __name__ == "__main__":
    unittest.main()
