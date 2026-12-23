#!/usr/bin/env python3
"""
md_to_epub.py — 把 markdown 加工成出版级 EPUB

能力 6：md → 精美 EPUB（pandoc 转 html 片段 + ebooklib 打包成标准 EPUB3）

用法
----
# 单文件 → 单章 EPUB
python3 md_to_epub.py article.md --title "我的文章" --author "花叔"

# 多文件 → 一章一文件的书
python3 md_to_epub.py ch01.md ch02.md ch03.md \\
    --title "Agent Skills 入门" --author "花叔" \\
    --cover cover.jpg -o book.epub

# 单文件按 H1 自动切章
python3 md_to_epub.py book.md --split-h1 \\
    --title "Agent Skills" --author "花叔"

# 自定义章节标题（按顺序对应 input 文件）
python3 md_to_epub.py ch01.md ch02.md ch03.md \\
    --chapter-titles "第一章 引言,第二章 实战,第三章 进阶" \\
    --title "Agent Skills" --author "花叔"

# 描述、出版日期、语言
python3 md_to_epub.py article.md \\
    --title "..." --author "花叔" \\
    --description "本书讲..." --pubdate 2026-05-11 --lang zh-CN

参数
----
input            : 一个或多个 md 文件（按命令行顺序成章）
-o / --output    : EPUB 输出路径（默认 <第一个md的stem>.epub）
--title          : 书名（必填，除非 md 文件第一个 H1 能推断）
--author         : 作者（默认 "花叔"）
--cover          : 封面图（jpg/png）
--description    : 元数据描述
--pubdate        : 出版日期 YYYY-MM-DD（默认今天）
--lang           : 语言代码（默认 zh-CN）
--split-h1       : 单 md 文件按 H1 切章（多文件时忽略此参数）
--chapter-titles : 逗号分隔的章节标题，按顺序对应 input 文件
--images-dir     : 图片基准目录（默认 md 所在目录）
--custom-css     : 自定义 CSS 文件路径（覆盖内置 EPUB CSS）

边界
----
本脚本是 stateless md → 标准 EPUB3 转换。
微信读书专属的「复杂表格/流程图截图为 PNG 嵌入 EPUB」走 huashu-book-pdf skill。
项目级橙皮书（多 fragments、版本号、封面设计、上架）也走 huashu-book-pdf skill。

依赖
----
- pandoc      : brew install pandoc
- ebooklib    : python3 -m pip install ebooklib Pillow
"""
from __future__ import annotations

import argparse
import datetime as _dt
import mimetypes
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import unquote

try:
    from ebooklib import epub
except ImportError:
    print(
        "缺少依赖：python3 -m pip install ebooklib Pillow",
        file=sys.stderr,
    )
    sys.exit(1)

try:
    from PIL import Image  # noqa: F401
except ImportError:
    print("缺少依赖：python3 -m pip install Pillow", file=sys.stderr)
    sys.exit(1)


HELP_PANDOC = """\
pandoc is not installed. Install it with:

    brew install pandoc       # macOS
    apt install pandoc        # Debian/Ubuntu
    choco install pandoc      # Windows
"""


def ensure_pandoc() -> str:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        sys.stderr.write(HELP_PANDOC)
        sys.exit(2)
    return pandoc


# ============================================================
# Built-in EPUB CSS — kept conservative for broad reader support.
# Avoids CSS variables, clamp(), grid — Kindle/older readers choke on those.
# ============================================================
EPUB_CSS = """\
@charset "utf-8";

body {
    font-family: "Source Han Serif SC", "Noto Serif CJK SC",
                 "PingFang SC", "Songti SC", Georgia, serif;
    line-height: 1.8;
    color: #1a1a1a;
    margin: 0 4%;
    padding: 0;
    text-align: justify;
    text-justify: inter-ideograph;
    word-wrap: break-word;
}

h1, h2, h3, h4 {
    font-weight: bold;
    line-height: 1.4;
    color: #1a1a1a;
    page-break-after: avoid;
    page-break-inside: avoid;
}

h1 {
    font-size: 1.6em;
    margin: 2em 0 0.8em;
    padding-bottom: 0.3em;
    border-bottom: 2px solid #c2410c;
    page-break-before: always;
}

h2 {
    font-size: 1.3em;
    margin: 1.5em 0 0.6em;
    color: #c2410c;
}

h3 {
    font-size: 1.12em;
    margin: 1.2em 0 0.5em;
}

p {
    margin: 0.6em 0;
    text-indent: 0;
}

a {
    color: #c2410c;
    text-decoration: none;
}

ul, ol {
    margin: 0.8em 0;
    padding-left: 1.6em;
}

li {
    margin: 0.3em 0;
}

blockquote {
    margin: 1em 0;
    padding: 0.6em 1em;
    background: #f7f5f0;
    border-left: 3px solid #c2410c;
    color: #4a4a4a;
}

blockquote p { margin: 0.3em 0; }

code {
    font-family: "JetBrains Mono", Menlo, Consolas, monospace;
    font-size: 0.92em;
    background: #f3f0e9;
    padding: 0.1em 0.35em;
    border-radius: 2px;
}

pre {
    font-family: "JetBrains Mono", Menlo, Consolas, monospace;
    font-size: 0.88em;
    background: #f5f5f0;
    border-left: 3px solid #c2410c;
    padding: 0.8em 1em;
    margin: 1em 0;
    line-height: 1.55;
    white-space: pre-wrap;
    word-wrap: break-word;
    overflow-wrap: break-word;
    page-break-inside: avoid;
}

pre code {
    background: transparent;
    padding: 0;
    border-radius: 0;
}

table {
    border-collapse: collapse;
    width: 100%;
    margin: 1em 0;
    font-size: 0.94em;
    page-break-inside: avoid;
}

th, td {
    border: 1px solid #d6d0c4;
    padding: 0.45em 0.7em;
    text-align: left;
    vertical-align: top;
}

th {
    background: #f5f0e6;
    font-weight: bold;
    color: #1a1a1a;
}

img {
    max-width: 100%;
    height: auto;
    display: block;
    margin: 1em auto;
}

hr {
    border: 0;
    border-top: 1px solid #d6d0c4;
    margin: 2em 0;
}

.chapter-title {
    text-align: center;
    margin: 2em 0;
}

.cover-page {
    text-align: center;
    margin: 4em 0;
}

.cover-page img {
    max-width: 90%;
    margin: 0 auto;
}
"""


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Convert Markdown to a polished EPUB3 via pandoc + ebooklib.",
    )
    p.add_argument("inputs", nargs="+", help="One or more .md files (each becomes a chapter).")
    p.add_argument("-o", "--output", help="Output .epub path (default: <first-md-stem>.epub).")
    p.add_argument("--title", help="Book title (defaults to first H1 of first md).")
    p.add_argument("--author", default="花叔", help="Author name (default: 花叔).")
    p.add_argument("--cover", help="Cover image (jpg/png) — will appear before TOC.")
    p.add_argument("--description", default="", help="EPUB metadata description.")
    p.add_argument("--pubdate", help="Publication date YYYY-MM-DD (default: today).")
    p.add_argument("--lang", default="zh-CN", help="Language code (default: zh-CN).")
    p.add_argument(
        "--split-h1",
        action="store_true",
        help="When a single md file is given, split it into chapters at each H1.",
    )
    p.add_argument(
        "--chapter-titles",
        help="Comma-separated chapter titles (overrides per-file H1 detection).",
    )
    p.add_argument(
        "--images-dir",
        help="Base directory for resolving relative image paths (default: dir of each md).",
    )
    p.add_argument(
        "--custom-css",
        help="Path to a custom CSS file (replaces the built-in EPUB stylesheet).",
    )
    p.add_argument("--quiet", action="store_true", help="Suppress non-error stderr output.")
    return p.parse_args()


def extract_first_h1(md_text: str) -> tuple[str | None, str]:
    """Return (h1_title, md_with_that_h1_stripped). If no leading H1, return (None, original)."""
    lines = md_text.splitlines()
    first_non_blank = next((i for i, ln in enumerate(lines) if ln.strip()), None)
    if first_non_blank is None:
        return None, md_text
    first = lines[first_non_blank].strip()
    if first.startswith("# ") and not first.startswith("## "):
        title = first[2:].strip()
        cut = first_non_blank + 1
        while cut < len(lines) and not lines[cut].strip():
            cut += 1
        body = "\n".join(lines[:first_non_blank] + lines[cut:])
        return title, body
    return None, md_text


def split_md_by_h1(md_text: str) -> list[tuple[str, str]]:
    """Split markdown into chapters at each H1. Returns [(title, body_md), ...]."""
    chapters: list[tuple[str, str]] = []
    current_title = None
    current_lines: list[str] = []
    preamble_lines: list[str] = []

    for line in md_text.splitlines():
        stripped = line.strip()
        is_h1 = stripped.startswith("# ") and not stripped.startswith("## ")
        if is_h1:
            if current_title is not None:
                chapters.append((current_title, "\n".join(current_lines).strip()))
            else:
                # accumulated preamble before first H1 — attach to the first chapter later
                pass
            current_title = stripped[2:].strip()
            current_lines = []
        else:
            if current_title is None:
                preamble_lines.append(line)
            else:
                current_lines.append(line)

    if current_title is not None:
        body = "\n".join(current_lines).strip()
        if preamble_lines and not chapters:
            body = "\n".join(preamble_lines).strip() + "\n\n" + body
        chapters.append((current_title, body))

    if not chapters:
        chapters.append(("正文", md_text.strip()))

    return chapters


def md_to_html_fragment(pandoc_bin: str, md_text: str) -> str:
    """Run pandoc to convert a markdown body into an HTML fragment (no <html> wrapper)."""
    cmd = [
        pandoc_bin,
        "--from", "markdown+smart+pipe_tables+task_lists+fenced_divs+bracketed_spans",
        "--to", "html5",
        "--wrap=none",
    ]
    proc = subprocess.run(cmd, input=md_text, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr or "[error] pandoc failed.\n")
        sys.exit(proc.returncode or 1)
    return proc.stdout


def wrap_chapter_html(title: str, body_html: str, lang: str) -> str:
    """Wrap chapter body in a minimal html+body shell.

    ebooklib's EpubHtml.get_content() rebuilds the full XHTML frame itself; we
    only need to hand it valid body markup. Keeping the wrapper plain HTML5
    (no xml prolog, no xmlns) is what lxml.html.parse_html_string() expects.
    """
    safe_title = re.sub(r"[<>]", "", title)
    return f"<html><body><h1>{safe_title}</h1>\n{body_html}\n</body></html>"


def collect_local_images(html: str, base_dir: Path) -> list[Path]:
    """Find local image references in an HTML fragment."""
    pattern = re.compile(r'<img[^>]+src="([^"]+)"', re.IGNORECASE)
    found: list[Path] = []
    seen: set[Path] = set()
    for m in pattern.finditer(html):
        src = m.group(1)
        if src.startswith(("http://", "https://", "data:")):
            continue
        candidate = (base_dir / unquote(src)).resolve()
        if candidate.exists() and candidate.is_file() and candidate not in seen:
            seen.add(candidate)
            found.append(candidate)
    return found


def rewrite_image_srcs(html: str, base_dir: Path, src_to_epub_path: dict[Path, str]) -> str:
    """Rewrite <img src="..."> to point at the epub-internal path."""
    pattern = re.compile(r'(<img[^>]+src=)"([^"]+)"', re.IGNORECASE)

    def repl(match: re.Match[str]) -> str:
        prefix, src = match.group(1), match.group(2)
        if src.startswith(("http://", "https://", "data:")):
            return match.group(0)
        resolved = (base_dir / unquote(src)).resolve()
        if resolved in src_to_epub_path:
            return f'{prefix}"{src_to_epub_path[resolved]}"'
        return match.group(0)

    return pattern.sub(repl, html)


def build_chapters(
    pandoc_bin: str,
    args: argparse.Namespace,
) -> tuple[list[tuple[str, str, Path]], str | None]:
    """Return ([(chapter_title, raw_body_html, md_dir), ...], inferred_book_title)."""
    md_paths = [Path(p).resolve() for p in args.inputs]
    for p in md_paths:
        if not p.exists():
            sys.stderr.write(f"[error] input not found: {p}\n")
            sys.exit(1)

    override_titles: list[str] | None = None
    if args.chapter_titles:
        override_titles = [t.strip() for t in args.chapter_titles.split(",") if t.strip()]

    chapters: list[tuple[str, str, Path]] = []
    inferred_book_title: str | None = None

    if len(md_paths) == 1 and args.split_h1:
        md_path = md_paths[0]
        md_text = md_path.read_text(encoding="utf-8")
        # capture book title from very first H1 if not provided
        first_h1, _ = extract_first_h1(md_text)
        inferred_book_title = first_h1
        for idx, (title, body_md) in enumerate(split_md_by_h1(md_text)):
            if override_titles and idx < len(override_titles):
                title = override_titles[idx]
            body_html = md_to_html_fragment(pandoc_bin, body_md)
            chapters.append((title, body_html, md_path.parent))
    else:
        for idx, md_path in enumerate(md_paths):
            md_text = md_path.read_text(encoding="utf-8")
            extracted, stripped_body = extract_first_h1(md_text)
            if override_titles and idx < len(override_titles):
                title = override_titles[idx]
            elif extracted:
                title = extracted
            else:
                title = md_path.stem
            if idx == 0 and extracted:
                inferred_book_title = extracted
            body_html = md_to_html_fragment(pandoc_bin, stripped_body)
            chapters.append((title, body_html, md_path.parent))

    return chapters, inferred_book_title


def load_css(args: argparse.Namespace) -> str:
    if args.custom_css:
        css_path = Path(args.custom_css).resolve()
        if not css_path.exists():
            sys.stderr.write(f"[error] custom CSS not found: {css_path}\n")
            sys.exit(1)
        return css_path.read_text(encoding="utf-8")
    return EPUB_CSS


def attach_cover(book: epub.EpubBook, cover_path: Path) -> None:
    if not cover_path.exists():
        sys.stderr.write(f"[warn] cover not found, skipping: {cover_path}\n")
        return
    mime, _ = mimetypes.guess_type(cover_path)
    suffix = cover_path.suffix.lower().lstrip(".")
    if suffix not in {"jpg", "jpeg", "png", "gif"}:
        sys.stderr.write(f"[warn] unsupported cover format ({suffix}), skipping.\n")
        return
    book.set_cover(f"cover.{suffix}", cover_path.read_bytes())


def collect_and_embed_images(
    book: epub.EpubBook,
    chapters: list[tuple[str, str, Path]],
    images_dir_override: str | None,
    quiet: bool,
) -> list[tuple[str, str, str]]:
    """Embed images into the EPUB and rewrite <img src=> in chapter HTML.

    Returns the same list of chapters with rewritten HTML.
    """
    src_to_epub_path: dict[Path, str] = {}
    counter = 0

    rewritten: list[tuple[str, str, str]] = []
    for title, html, md_dir in chapters:
        base_dir = Path(images_dir_override).resolve() if images_dir_override else md_dir
        for img_path in collect_local_images(html, base_dir):
            if img_path in src_to_epub_path:
                continue
            counter += 1
            ext = img_path.suffix.lower().lstrip(".") or "png"
            epub_name = f"images/img-{counter:03d}.{ext}"
            mime, _ = mimetypes.guess_type(img_path)
            if not mime:
                mime = f"image/{ext}"
            item = epub.EpubItem(
                uid=f"img_{counter:03d}",
                file_name=epub_name,
                media_type=mime,
                content=img_path.read_bytes(),
            )
            book.add_item(item)
            src_to_epub_path[img_path] = epub_name
            if not quiet:
                sys.stderr.write(f"[embed] {img_path.name} → {epub_name}\n")

        new_html = rewrite_image_srcs(html, base_dir, src_to_epub_path)
        rewritten.append((title, new_html, str(md_dir)))

    return rewritten


def main() -> int:
    pandoc_bin = ensure_pandoc()
    args = parse_args()

    chapters_raw, inferred_book_title = build_chapters(pandoc_bin, args)

    book_title = args.title or inferred_book_title or Path(args.inputs[0]).stem
    if not args.title and not args.quiet:
        sys.stderr.write(f"[info] book title inferred from H1: {book_title}\n")

    book = epub.EpubBook()
    book.set_identifier(f"huashu-{uuid.uuid4()}")
    book.set_title(book_title)
    book.set_language(args.lang)
    book.add_author(args.author)
    if args.description:
        book.add_metadata("DC", "description", args.description)
    pubdate = args.pubdate or _dt.date.today().isoformat()
    book.add_metadata("DC", "date", pubdate)

    if args.cover:
        attach_cover(book, Path(args.cover).resolve())

    css_content = load_css(args)
    css_item = epub.EpubItem(
        uid="style_main",
        file_name="style/main.css",
        media_type="text/css",
        content=css_content,
    )
    book.add_item(css_item)

    chapters_with_imgs = collect_and_embed_images(
        book, chapters_raw, args.images_dir, args.quiet
    )

    epub_chapters: list[epub.EpubHtml] = []
    for idx, (title, body_html, _md_dir) in enumerate(chapters_with_imgs, start=1):
        chapter = epub.EpubHtml(
            title=title,
            file_name=f"chap_{idx:02d}.xhtml",
            lang=args.lang,
        )
        chapter.content = wrap_chapter_html(title, body_html, args.lang)
        chapter.add_item(css_item)
        book.add_item(chapter)
        epub_chapters.append(chapter)

    book.toc = tuple(epub_chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav"] + epub_chapters

    output = (
        Path(args.output).resolve()
        if args.output
        else Path(args.inputs[0]).resolve().with_suffix(".epub")
    )
    output.parent.mkdir(parents=True, exist_ok=True)

    epub.write_epub(str(output), book, {})

    size_kb = output.stat().st_size / 1024
    if not args.quiet:
        sys.stderr.write(
            f"[ok] {output}  ({size_kb:.1f} KB · {len(epub_chapters)} chapters)\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
