#!/usr/bin/env python3
"""Build one HTML page with all drafts, so the author can approve the whole batch at once.

Usage: python3 scripts/build_approval_preview.py <drafts folder> <page.html> [--title "..."]

The page shows which stages the batch covers, where every call to action leads and
each draft roughly the way the reader will see it. Images are embedded, so the file
opens on its own. The checks find gaps only: meaning, facts and tone are read by a person.
"""

from __future__ import annotations

import argparse
import base64
import html
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

LOG = logging.getLogger("build_approval_preview")

STAGES = ("внимание", "интерес", "желание", "продажа")
UNITS = {"reel": "Reels", "youtube": "Видео на YouTube", "post": "Пост", "announcement": "Анонс эфира"}
REQUIRED = {"unit": "формат", "title": "заголовок", "stage": "этап", "channel": "площадка",
            "cta": "призыв", "next": "куда ведёт"}
COVER_REQUIRED = ("reel", "youtube")
IMAGE_TYPES = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp", ".gif": "gif", ".svg": "svg+xml"}
TITLE_MAX = 100
URL = re.compile(r"https?://[^\s<>«»\"']*[^\s<>«»\"'.,:;!?)]")

CSS = """
*{box-sizing:border-box}
html{color-scheme:light;-webkit-text-size-adjust:100%}
body{margin:0;background:#f3f3ec;color:#153631;font:16px/1.5 system-ui,sans-serif;overflow-wrap:break-word}
main{max-width:1000px;margin:0 auto;padding:16px 12px 48px}
h1{font-size:28px;line-height:1.2;margin:0 0 12px}
h2{font-size:21px;line-height:1.25;margin:32px 0 12px}
h3{font-size:18px;line-height:1.3;margin:0 0 4px}
h4{font-size:14px;margin:12px 0 4px}
p{margin:0 0 10px}
a{color:#1d4ed8}
/* A link moves to the next line as a whole; it breaks inside only when longer than the line. */
.body a{display:inline-block;max-width:100%}
.pills{display:flex;flex-wrap:wrap;gap:8px}
.pill{display:inline-block;border-radius:999px;padding:3px 12px;font-size:14px;background:#fff;border:1px solid #ccd6d0}
.ok{background:#e4f5dd;border-color:#e4f5dd;color:#1f6b2c}
.wait{background:#fdecea;border-color:#fdecea;color:#b42318}
.stages{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.box{background:#fff;border-radius:14px;padding:12px;min-width:0}
.box b{display:block}
.route,.draft{background:#fff;border-radius:16px;padding:14px;margin-bottom:10px;min-width:0}
.route .to{border-left:4px solid #85bc4b;padding-left:10px;margin:8px 0 0}
.muted{color:#5b6b66;font-size:14px}
.view{max-width:440px;margin:12px 0}
.bubble,.card{background:#f4f7ec;border:1px solid #ccd6d0;border-radius:16px;overflow:hidden}
.body{padding:12px 14px 4px}
.cover{display:block;width:100%;height:auto;object-fit:contain;background:#e6e8de}
.reel .cover{aspect-ratio:9/16;max-width:280px;margin:0 auto}
.youtube .cover{aspect-ratio:16/9}
.button{display:block;margin-top:6px;border:2px solid #153631;border-radius:10px;padding:10px 12px;text-align:center;font-weight:700;background:#fff}
.verdict{border-radius:12px;padding:10px 14px}
.verdict ul{margin:4px 0 0;padding-left:20px}
dl{margin:12px 0 0;font-size:14px}
dt{color:#5b6b66}
dd{margin:0 0 6px}
mark{background:#ffe08a;padding:0 2px}
@media(min-width:720px){
main{padding:28px 20px 64px}
.stages{grid-template-columns:repeat(4,minmax(0,1fr))}
}
"""


@dataclass
class Draft:
    """One draft file: header fields, text sections and the problems found in it."""

    path: Path
    fields: dict[str, str] = field(default_factory=dict)
    sections: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def get(self, name: str) -> str:
        """Return a header field, empty when it is not set."""
        return self.fields.get(name, "")

    @property
    def text(self) -> str:
        """Return all text of the draft."""
        return "\n".join(self.sections.values())


def parse(path: Path) -> Draft:
    """Read a draft: a `key: value` header between `---` lines, then text with optional `## ` sections.

    Args:
        path: Markdown file of one draft.

    Returns:
        The parsed draft. A file that cannot be read as a draft carries the reason in `errors`.
    """
    draft = Draft(path)
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        draft.errors.append("Файл не в кодировке UTF-8")
        return draft
    match = re.match(r"---\n(.*?)\n---\n?(.*)", raw, re.DOTALL)
    if match is None:
        draft.errors.append("Нет шапки между строками ---")
        draft.sections[""] = raw.strip()
        return draft
    for line in match[1].splitlines():
        key, colon, value = line.partition(":")
        if colon and not key.startswith("#"):
            draft.fields[key.strip()] = value.strip().strip('"')
    parts = re.split(r"^## +(.+)$", match[2], flags=re.MULTILINE)
    if parts[0].strip():
        draft.sections[""] = parts[0].strip()
    for name, text in zip(parts[1::2], parts[2::2]):
        draft.sections[name.strip()] = text.strip()
    return draft


def inside(path: Path, folder: Path) -> bool:
    """Tell whether the path leads to a regular file that really lies inside the folder."""
    return path.is_file() and path.resolve().is_relative_to(folder.resolve())


def file_name(value: str) -> str:
    """Return only the file name of a path written by the author: folders may be private."""
    # The Windows flavour splits on both slashes.
    return PureWindowsPath(value).name


def local_image(draft: Draft, folder: Path) -> Path | None:
    """Return the cover file, only when it is an image inside the drafts folder."""
    value = draft.get("cover")
    if not value:
        return None
    path = (draft.path.parent / value).resolve()
    return path if inside(path, folder) and path.suffix.lower() in IMAGE_TYPES else None


def check(draft: Draft, folder: Path) -> list[str]:
    """Find the gaps of a draft.

    Args:
        draft: Parsed draft with a header.
        folder: Drafts folder, covers and videos must be inside it.

    Returns:
        Problems in plain words, empty when the draft is ready to be read.
    """
    errors = [f"Не заполнено: {label} ({name})" for name, label in REQUIRED.items() if not draft.get(name)]
    unit, stage, title = draft.get("unit"), draft.get("stage"), draft.get("title")
    if unit and unit not in UNITS:
        errors.append(f"Формат «{unit}» неизвестен, есть: {', '.join(UNITS)}")
    if stage and stage not in STAGES:
        errors.append(f"Этап «{stage}» не из карты, есть: {', '.join(STAGES)}")
    if not draft.text.strip():
        errors.append("Нет текста")
    if title.endswith("?"):
        errors.append("В конце заголовка вопросительный знак")
    if len(title) > TITLE_MAX:
        errors.append(f"Заголовок длиннее {TITLE_MAX} знаков")
    if "<<" in draft.text + "".join(draft.fields.values()):
        errors.append("Остались незаполненные места")
    if draft.get("cover") and local_image(draft, folder) is None:
        errors.append(f"Обложка не открывается: {file_name(draft.get('cover'))}. Нужна картинка в папке черновиков")
    if unit in COVER_REQUIRED and not draft.get("cover"):
        errors.append("Нет обложки (cover)")
    video = draft.get("video")
    if video and not inside(draft.path.parent / video, folder):
        errors.append(f"Видео не найдено в папке черновиков: {file_name(video)}")
    if unit == "reel":
        word, caption = draft.get("codeword"), draft.sections.get("Подпись", "")
        if not word:
            errors.append("Нет кодового слова (codeword). Если по слову ничего не выдаёте, напишите «нет»")
        if not caption:
            errors.append("Нет раздела «## Подпись»")
        elif word and word.lower() != "нет" and word not in caption:
            errors.append(f"В подписи нет слова {word}")
    if unit == "youtube":
        if "Описание" not in draft.sections:
            errors.append("Нет раздела «## Описание»")
        elif len(URL.findall(draft.sections["Описание"])) != 1:
            errors.append("В описании должна быть ровно одна ссылка")
    return errors


def load(folder: Path) -> list[Draft]:
    """Parse and check every `*.md` of the folder except README.md, in file name order.

    A name that is not a regular file of the folder (a link leading outside, a broken link,
    a directory) is not read and stays on the page as a waiting draft.
    """
    drafts = []
    for path in sorted(folder.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        if not inside(path, folder):
            drafts.append(Draft(path, errors=["Не обычный файл из папки черновиков"]))
            continue
        draft = parse(path)
        if not draft.errors:
            draft.errors = check(draft, folder)
        drafts.append(draft)
    return drafts


def esc(text: str) -> str:
    """Escape text for HTML and highlight unfilled `<<...>>` places."""
    safe = html.escape(text)
    return re.sub(r"&lt;&lt;(?:PLACEHOLDER:\s*)?(.*?)&gt;&gt;", r"<mark>нет данных: \1</mark>", safe, flags=re.DOTALL)


def cut_links(paragraph: str) -> tuple[str, list[str]]:
    """Replace links with numbered marks, so that bold markup never reaches inside a link.

    Args:
        paragraph: Raw text without NUL characters.

    Returns:
        The text with `\\0<number>\\0` marks and the ready link tags by number.
    """
    pieces: list[str] = []
    links: list[str] = []
    last = stars = 0
    for match in URL.finditer(paragraph):
        url, before = match[0], paragraph[last:match.start()]
        stars += before.count("**")
        # `**` at the end of a link closes bold text opened before it.
        if url.endswith("**") and stars % 2:
            url = url[:-2].rstrip(".,:;!?)]")
        safe = html.escape(url)
        pieces += [before, f"\0{len(links)}\0"]
        links.append(f'<a href="{safe}" rel="noreferrer">{safe}</a>')
        last = match.start() + len(url)
    pieces.append(paragraph[last:])
    return "".join(pieces), links


def rich(text: str) -> str:
    """Render message text: paragraphs, **bold** and http links, everything else escaped."""
    parts: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text.replace("\0", "").strip()):
        if not paragraph:
            continue
        marked, links = cut_links(paragraph)
        bold = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(marked), flags=re.DOTALL)
        joined = re.sub("\0(\\d+)\0", lambda match: links[int(match[1])], bold)
        parts.append(f"<p>{joined.replace(chr(10), '<br>')}</p>")
    return "".join(parts)


def cover_tag(draft: Draft, folder: Path) -> str:
    """Embed the cover as a data URI, empty when there is none."""
    path = local_image(draft, folder)
    if path is None:
        return ""
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f'<img class="cover" src="data:image/{IMAGE_TYPES[path.suffix.lower()]};base64,{data}" alt="Обложка">'


def view(draft: Draft, folder: Path) -> str:
    """Render the draft roughly the way the reader will see it."""
    unit = draft.get("unit")
    cover = cover_tag(draft, folder)
    video = f'<p class="muted">Видео: {esc(file_name(draft.get("video")))}</p>' if draft.get("video") else ""
    sections = "".join((f"<h4>{esc(name)}</h4>" if name else "") + rich(text) for name, text in draft.sections.items())
    if unit in ("reel", "youtube"):
        title = f"<h3>{esc(draft.get('title'))}</h3>" if unit == "youtube" else ""
        return f'<div class="view {unit}"><div class="card">{cover}<div class="body">{title}{sections}</div></div>{video}</div>'
    button = f'<span class="button">{esc(draft.get("cta"))}</span>' if draft.get("cta") else ""
    return f'<div class="view"><div class="bubble">{cover}<div class="body">{sections}</div></div>{button}{video}</div>'


def badge(draft: Draft) -> str:
    """Return the ready or waiting mark of a draft."""
    return '<span class="pill wait">ждёт</span>' if draft.errors else '<span class="pill ok">готово</span>'


def overview(drafts: list[Draft]) -> str:
    """Render the four stages with the numbers of the drafts on each, so empty stages are seen."""
    boxes = []
    for stage in STAGES:
        numbers = ", ".join(f"№{number}" for number, draft in enumerate(drafts, 1) if draft.get("stage") == stage)
        boxes.append(f'<div class="box"><b>{stage.capitalize()}</b><span class="muted">{numbers or "пусто"}</span></div>')
    return f'<div class="stages">{"".join(boxes)}</div>'


def route(number: int, draft: Draft) -> str:
    """Render one line of the plan: when, where, what and where the call to action leads."""
    meta = " · ".join(filter(None, (draft.get("publish_at"), draft.get("channel"), draft.get("stage"))))
    return (f'<div class="route"><span class="muted"><a href="#d{number}">№{number}</a> · {esc(meta)}</span>'
            f'<h3>{esc(draft.get("title") or draft.path.name)}</h3>{badge(draft)}'
            f'<p class="to">{esc(draft.get("cta") or "призыва нет")} → <b>{esc(draft.get("next") or "неизвестно куда")}</b></p></div>')


def article(number: int, draft: Draft, folder: Path) -> str:
    """Render one draft with its verdict and service fields."""
    if draft.errors:
        listed = "".join(f"<li>{esc(error)}</li>" for error in draft.errors)
        verdict = f'<div class="verdict wait"><b>Ждёт исправлений</b><ul>{listed}</ul></div>'
    else:
        verdict = '<div class="verdict ok"><b>Пропусков не найдено</b></div>'
    rows = (("Площадка", draft.get("channel")), ("Когда", draft.get("publish_at")), ("Этап", draft.get("stage")),
            ("Призыв", draft.get("cta")), ("Куда ведёт", draft.get("next")), ("Кодовое слово", draft.get("codeword")),
            ("Откуда факты", draft.get("facts")), ("Файл", draft.path.name))
    listed = "".join(f"<dt>{name}</dt><dd>{esc(value)}</dd>" for name, value in rows if value)
    kind = UNITS.get(draft.get("unit"), "Черновик")
    return (f'<article class="draft" id="d{number}"><span class="muted">№{number} · {kind}</span>'
            f'<h3>{esc(draft.get("title") or draft.path.name)}</h3>{verdict}{view(draft, folder)}<dl>{listed}</dl></article>')


def build(drafts: list[Draft], folder: Path, title: str) -> str:
    """Build the page for a batch.

    Args:
        drafts: Checked drafts in the order of publishing.
        folder: Drafts folder with the covers.
        title: Heading of the page.

    Returns:
        The complete HTML document.
    """
    waiting = sum(1 for draft in drafts if draft.errors)
    routes = "".join(route(number, draft) for number, draft in enumerate(drafts, 1))
    articles = "".join(article(number, draft, folder) for number, draft in enumerate(drafts, 1))
    return (f'<!doctype html><html lang="ru"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main><h1>{esc(title)}</h1>'
            f'<div class="pills"><span class="pill">черновиков: {len(drafts)}</span>'
            f'<span class="pill ok">готово: {len(drafts) - waiting}</span>'
            f'<span class="pill wait">ждёт: {waiting}</span></div>'
            f'<p class="muted">Ответьте номером: что оставить, убрать и поправить. Публикация только после слова «публикуй». '
            f'Отметка «готово» означает, что нет пропусков. Смысл, факты и тон проверяете вы.</p>'
            f'<h2>Этапы</h2>{overview(drafts)}<h2>Порядок и куда ведёт призыв</h2>{routes}'
            f'<h2>Черновики</h2>{articles}</main></body></html>\n')


def main(argv: list[str]) -> int:
    """Build the page. Return 1 when there is nothing to show or the output path is not a page."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Одна HTML-страница со всеми черновиками на согласование")
    parser.add_argument("folder", type=Path, help="папка с черновиками *.md")
    parser.add_argument("out", type=Path, help="куда записать страницу .html")
    parser.add_argument("--title", default="Контент на согласование")
    args = parser.parse_args(argv)
    # Only an .html target: a mistyped command must not overwrite a draft.
    if args.out.suffix.lower() != ".html":
        LOG.error("Страница должна называться *.html: %s", args.out)
        return 1
    drafts = load(args.folder) if args.folder.is_dir() else []
    if not drafts:
        LOG.error("Черновиков не найдено: %s", args.folder)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(build(drafts, args.folder, args.title), encoding="utf-8")
    LOG.info("Страница: %s, черновиков %d, ждут %d", args.out, len(drafts), sum(1 for d in drafts if d.errors))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
