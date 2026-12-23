#!/usr/bin/env python3
"""
md_to_pdf.py — 把 markdown 加工成出版级 PDF

能力 5：md → 精美 PDF（复用 md_to_html 的 4 套模板 + Playwright 渲染）

用法
----
# 默认 article 主题 + A4
python3 md_to_pdf.py article.md
python3 md_to_pdf.py article.md -o article.pdf

# 选模板（沿用 md_to_html 的 4 套主题）
python3 md_to_pdf.py article.md --theme article      # Tufte editorial（默认）
python3 md_to_pdf.py report.md  --theme report       # 宽体多表格白皮书
python3 md_to_pdf.py post.md    --theme reading      # Medium 极简
python3 md_to_pdf.py book.md    --theme interactive  # 折叠目录长教程

# 选页面规格
python3 md_to_pdf.py article.md --page-size A4       # 210×297mm（默认）
python3 md_to_pdf.py article.md --page-size A5       # 148×210mm
python3 md_to_pdf.py book.md    --page-size book     # 176×240mm 大32开纸质书
python3 md_to_pdf.py article.md --page-size Letter   # 8.5×11in 美式

# 边距与方向
python3 md_to_pdf.py article.md --margin 18mm
python3 md_to_pdf.py wide-table.md --landscape

# 保留中间 html（默认转完就删）
python3 md_to_pdf.py article.md --keep-html

依赖
----
- pandoc            : brew install pandoc
- playwright (py)   : python3 -m pip install playwright && python3 -m playwright install chromium
- 同目录的 md_to_html.py（复用 4 套模板）

边界
----
本脚本是 stateless 单 md → 单 pdf 转换。
项目级橙皮书（多 fragments、版本号、封面、R2 上传、微信读书）走 huashu-book-pdf skill。
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
MD_TO_HTML = SCRIPT_DIR / "md_to_html.py"

VALID_THEMES = ("article", "report", "reading", "interactive", "wechat")

PAGE_SIZES = {
    "A4":     {"format": "A4"},
    "A5":     {"format": "A5"},
    "Letter": {"format": "Letter"},
    "Legal":  {"format": "Legal"},
    # 大 32 开：176×240mm，国内纸质书常用规格
    "book":   {"width": "176mm", "height": "240mm"},
}


HELP_PLAYWRIGHT = """\
playwright (Python) is not installed. Install it with:

    python3 -m pip install playwright
    python3 -m playwright install chromium

Then re-run this command.
"""


def ensure_playwright():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError:
        sys.stderr.write(HELP_PLAYWRIGHT)
        sys.exit(2)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Convert Markdown to a polished PDF via md_to_html themes + Playwright.",
    )
    p.add_argument("input", help="Input .md file path.")
    p.add_argument(
        "-o", "--output",
        help="Output .pdf path. Defaults to <input-stem>.pdf next to input.",
    )
    p.add_argument(
        "--theme",
        choices=VALID_THEMES,
        default="article",
        help="HTML theme to render through (default: article).",
    )
    p.add_argument(
        "--page-size",
        choices=tuple(PAGE_SIZES.keys()),
        default="A4",
        help="Page size (default: A4). 'book' = 176×240mm 大32开 纸质书.",
    )
    p.add_argument(
        "--landscape",
        action="store_true",
        help="Render in landscape orientation.",
    )
    p.add_argument(
        "--margin",
        default="20mm",
        help="Uniform page margin (default: 20mm). Examples: 18mm, 1in, 0.5cm.",
    )
    p.add_argument(
        "--margin-top",
        help="Override top margin (defaults to --margin).",
    )
    p.add_argument(
        "--margin-bottom",
        help="Override bottom margin (defaults to --margin).",
    )
    p.add_argument(
        "--margin-left",
        help="Override left margin (defaults to --margin).",
    )
    p.add_argument(
        "--margin-right",
        help="Override right margin (defaults to --margin).",
    )
    p.add_argument(
        "--keep-html",
        action="store_true",
        help="Keep the intermediate HTML file (saved next to the PDF).",
    )
    p.add_argument(
        "--wait",
        type=int,
        default=2000,
        help="Wait milliseconds after networkidle before printing (default: 2000). "
             "Bump up if fonts or large images load slowly.",
    )
    p.add_argument(
        "--title",
        help="Override the document title (forwarded to md_to_html).",
    )
    p.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress non-error stderr output.",
    )
    return p.parse_args()


def build_intermediate_html(args: argparse.Namespace, md_path: Path, html_path: Path) -> None:
    """Invoke md_to_html.py as a subprocess so theme/template logic stays in one place."""
    cmd = [
        sys.executable,
        str(MD_TO_HTML),
        str(md_path),
        "-o", str(html_path),
        "--theme", args.theme,
        "--inline-images",  # the HTML is rendered from a temp dir, so relative image paths would break
    ]
    if args.title:
        cmd.extend(["--title", args.title])
    if args.quiet:
        cmd.append("--quiet")

    if not args.quiet:
        sys.stderr.write(f"[md→html] theme={args.theme} → {html_path}\n")

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr or "[error] md_to_html.py failed without stderr.\n")
        sys.exit(proc.returncode or 1)


def render_pdf(args: argparse.Namespace, html_path: Path, pdf_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    margin = {
        "top":    args.margin_top    or args.margin,
        "bottom": args.margin_bottom or args.margin,
        "left":   args.margin_left   or args.margin,
        "right":  args.margin_right  or args.margin,
    }

    page_opts = dict(PAGE_SIZES[args.page_size])
    pdf_kwargs = {
        "path": str(pdf_path),
        "print_background": True,
        "margin": margin,
        "landscape": args.landscape,
        "prefer_css_page_size": True,
        **page_opts,
    }

    if not args.quiet:
        size_label = (
            page_opts.get("format")
            or f"{page_opts.get('width')}×{page_opts.get('height')}"
        )
        orient = "landscape" if args.landscape else "portrait"
        sys.stderr.write(f"[html→pdf] page={size_label} {orient} margin={args.margin}\n")

    file_url = f"file://{html_path.resolve()}"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(file_url, wait_until="networkidle", timeout=60000)
            if args.wait > 0:
                page.wait_for_timeout(args.wait)
            page.pdf(**pdf_kwargs)
        finally:
            browser.close()


def main() -> int:
    ensure_playwright()
    args = parse_args()

    if not MD_TO_HTML.exists():
        sys.stderr.write(f"[error] expected sibling script not found: {MD_TO_HTML}\n")
        return 2

    md_path = Path(args.input).resolve()
    if not md_path.exists():
        sys.stderr.write(f"[error] input file not found: {md_path}\n")
        return 1

    pdf_path = Path(args.output).resolve() if args.output else md_path.with_suffix(".pdf")
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    if args.keep_html:
        html_path = pdf_path.with_suffix(".html")
        tmp_dir = None
    else:
        tmp_dir = tempfile.mkdtemp(prefix="md_to_pdf_")
        html_path = Path(tmp_dir) / (md_path.stem + ".html")

    try:
        build_intermediate_html(args, md_path, html_path)
        render_pdf(args, html_path, pdf_path)
    finally:
        if tmp_dir and not args.keep_html:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    size_mb = pdf_path.stat().st_size / 1024 / 1024
    if not args.quiet:
        sys.stderr.write(f"[ok] {pdf_path}  ({size_mb:.2f} MB)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
