# md → PDF · cookbook

`scripts/md_to_pdf.py` 把 md 加工成出版级 PDF。两步：md → html（复用能力2的4套模板）→ Playwright/Chromium 渲染成 PDF。

## 何时用 md_to_pdf vs huashu-book-pdf

| 场景 | 用谁 |
|------|-----|
| 单 md 文章 → 一份 PDF 给老板/客户/朋友 | **md_to_pdf** |
| 文档/调研报告 md → A4 PDF 投稿/分享 | **md_to_pdf** |
| 把一篇博客 md 打印成纸面阅读版 | **md_to_pdf** |
| 多章节橙皮书（HTML fragments + 版本号 + R2 上传 + 微信读书上架） | **huashu-book-pdf** |
| 需要 Playwright 截图复杂表格、自动嵌图、章节首页设计、页眉页脚书名 | **huashu-book-pdf** |

边界很清楚：md_to_pdf 是 stateless 单文件转换，book-pdf 是项目级流水线。

## 4 套主题的 PDF 适配

| 主题 | PDF 场景 | 备注 |
|------|---------|------|
| **article** | essay / 博客 / 深度阅读 PDF | 默认，最稳，Tufte 风 |
| **report** | 技术报告 / 白皮书 / 多表格文档 | 宽体多表格，建议配 `--page-size A4` |
| **reading** | 公众号/Medium 风简洁版 | 单栏窄体大字，配 `--page-size book` 或 A5 看上去最对味 |
| **interactive** | 长教程 / 橙皮书章节 | TOC 在 PDF 里不会折叠，是普通目录列表 |
| **wechat** | 公众号风预览 | 用于打印公众号风格预览 |

## 页面规格速查

| `--page-size` | 尺寸 | 何时用 |
|---------------|------|--------|
| **A4** | 210×297mm | 默认，办公/打印/投稿通用 |
| **A5** | 148×210mm | 手册、口袋本、阅读体验更近书本 |
| **book** | 176×240mm | 国内纸质书大32开，给印厂打样 |
| **Letter** | 8.5×11in | 美式办公文件 |
| **Legal** | 8.5×14in | 美式法律文件 |

book 规格用 Playwright 的 `width/height` 自定义维度，其他走 `format` 字段。

## 典型用法

```bash
# 最简：md → A4 PDF
python3 scripts/md_to_pdf.py article.md

# 指定主题 + 输出位置
python3 scripts/md_to_pdf.py article.md --theme reading -o output.pdf

# 大32开纸质书规格（橙皮书外形预览）
python3 scripts/md_to_pdf.py chapter.md --theme article --page-size book

# 横向表格密集文档
python3 scripts/md_to_pdf.py data-report.md --theme report --landscape

# 边距精细控制（适合给印厂打样，预留装订位）
python3 scripts/md_to_pdf.py book.md --page-size book \
    --margin-top 24mm --margin-bottom 24mm \
    --margin-left 22mm --margin-right 18mm

# 保留中间 html（便于二次编辑或排查渲染问题）
python3 scripts/md_to_pdf.py article.md --keep-html
```

## 渲染速度参考

| 文档规模 | 实测时间 |
|---------|---------|
| 单页短文（300字） | ~3 秒 |
| 6 页测试文档（含表格代码块） | ~4 秒 |
| 50 页橙皮书章节 | ~12 秒 |

主要时间花在 Playwright/Chromium 启动（首次 ~2 秒）和 networkidle 等待（默认 +2 秒）。如果文档全部走相对路径图片，可以把 `--wait 0` 跳过额外等待。

## 已知坑

| 现象 | 处理 |
|------|------|
| 中文字体显示成方框 | 系统缺字体——主题 CSS 里 fallback 链已经包含 PingFang SC / Source Han Serif / Songti SC，确认任一已安装 |
| 大图（>5MB）加载慢导致渲染不完整 | 调大 `--wait 5000` 或 `--wait 8000` |
| 表格被分页切断 | 在 md 表格前后加 `<div style="page-break-inside: avoid;">` 或用 report 主题 |
| PDF 里丢图 | 确认 md 里 `![](path)` 是相对 md 文件的有效路径——脚本会把找到的本地图转成 base64 嵌进中间 html，找不到的原样留着，渲染出来就是裂图 |
| Playwright 第一次跑提示 chromium 没下载 | 跑一次 `python3 -m playwright install chromium` |

## 与 huashu-book-pdf 协作模式

如果你在写橙皮书但只想快速预览某一章是不是符合期待的版式，**不要**用 huashu-book-pdf 的 build-pdf.js（依赖整本书 fragments 拼好）。直接用 md_to_pdf：

```bash
# 在橙皮书项目根目录，单章 md 快速出 PDF
python3 <本 skill 目录>/scripts/md_to_pdf.py \
    md-source/chapter-3.md --theme article --page-size book -o preview-ch3.pdf
```

正式发布的 EPUB/PDF 仍走 huashu-book-pdf 的 build-pdf.js（含全书目录、封面、版本号、页眉页脚）。
