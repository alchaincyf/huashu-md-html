# md → EPUB · cookbook

`scripts/md_to_epub.py` 把 md 加工成标准 EPUB3。两步：md → html 片段（pandoc）→ ebooklib 打包成 EPUB（含 metadata、TOC、章节、CSS、嵌入图）。

## 何时用 md_to_epub vs huashu-book-pdf

| 场景 | 用谁 |
|------|-----|
| 把一份完整 md 直接做成可读的 EPUB | **md_to_epub** |
| 多个章节 md 合成一本 EPUB（带封面/作者/目录） | **md_to_epub** |
| 给 Apple Books / Kindle / 多看 / Calibre / 通用阅读器 | **md_to_epub** |
| 上架微信读书 + 复杂排版（表格/流程图/对比框需要截图为 PNG） | **huashu-book-pdf** |
| 橙皮书全流程（版本号管理 / R2 上传 / 落地页更新 / huasheng.ai 发布） | **huashu-book-pdf** |

**为什么微信读书走 book-pdf 不走 md_to_epub**：微信读书的 EPUB 渲染器对复杂表格/CSS 支持差，huashu-book-pdf 内置了「复杂排版自动截图为 PNG 嵌入 EPUB」的兜底机制，md_to_epub 保持简洁不做这个。

## 章节切分逻辑

| 输入 | 默认行为 |
|------|---------|
| 单个 md 文件 | 整本一章（用文件第一个 H1 作章名） |
| 多个 md 文件 | 一个文件一章，按命令行参数顺序 |
| 单 md + `--split-h1` | 按 H1 把单文件切成多章 |
| `--chapter-titles "A,B,C"` | 强制覆盖章节标题 |

## 典型用法

```bash
# 最简：单 md → 单章 EPUB
python3 scripts/md_to_epub.py article.md --title "我的文章" --author "花叔"

# 多文件 → 一本书
python3 scripts/md_to_epub.py ch01.md ch02.md ch03.md \
    --title "Agent Skills 入门" --author "花叔" \
    --cover ./assets/cover.jpg \
    --description "讲清楚 Agent Skills 是怎么工作的" \
    -o agent-skills-入门.epub

# 单文件按 H1 切章
python3 scripts/md_to_epub.py whole-book.md --split-h1 \
    --title "完整书名" --author "花叔" --cover cover.jpg

# 自定义章节标题（顺序对应 input 文件）
python3 scripts/md_to_epub.py ch01.md ch02.md ch03.md \
    --chapter-titles "第一章 开端,第二章 实战,第三章 进阶" \
    --title "Agent Skills" --author "花叔"

# 完整元数据
python3 scripts/md_to_epub.py book.md --split-h1 \
    --title "完整书名" --author "花叔" \
    --description "..." --pubdate 2026-05-11 --lang zh-CN \
    --cover cover.jpg
```

## 默认 CSS（出版社品位 + EPUB 阅读器兼容）

内置一套 EPUB-optimized CSS，覆盖：

- 中文衬线字体（Source Han Serif → PingFang SC → Songti SC fallback）
- 1.8 行高（中文舒适阅读）
- H1 章名 + 赤陶橙 (`#c2410c`) 下边线 + page-break-before（每章独立页）
- H2 节标题 = 赤陶橙加粗
- 引用块 = 左侧赤陶橙竖条 + 浅米底
- 代码块 = 左侧赤陶橙竖条 + 浅米底 + 等宽字体
- 表格 = 边框 + 表头底色 + page-break-inside: avoid
- 图片 = max-width 100% + 居中

**刻意避开**了 CSS variables / clamp() / grid——这些 Kindle 旧引擎和部分国产阅读器支持不全。

要换成自己的 CSS：`--custom-css my.css` 整套替换。

## 图片自动嵌入

脚本会自动扫描每一章 HTML 里的 `<img src="...">`，把本地图片读出来嵌进 EPUB 的 `images/img-NNN.{ext}`，并改写 src 指向新路径。

```markdown
# 第一章

正文里的图：

![架构图](./diagrams/architecture.png)
![流程图](../assets/flow.jpg)
```

→ EPUB 内：`images/img-001.png`、`images/img-002.jpg`，HTML 里的 src 自动重写。

默认从「每个 md 文件所在目录」当作 base 解析图片路径。如果图片都在同一个文件夹，用 `--images-dir ./assets` 显式指定。

## 已知坑

| 现象 | 处理 |
|------|------|
| ebooklib 报 "Document is empty" | 章节 wrap 用了 xml prolog 或 xmlns 干扰 lxml.html——本脚本已用纯 html5 包装规避 |
| 微信读书表格显示成乱码/丢失 | 微信读书引擎不支持复杂 CSS——走 huashu-book-pdf 的截图为 PNG 兜底方案 |
| Kindle 上加粗/斜体看不出来 | Kindle Paperwhite 等灰阶屏对赤陶橙色差小——可以 `--custom-css` 换成纯黑加粗 |
| 章节切分后第一章把前言吞了 | 这是设计：H1 之前的内容会附加到第一章前面，避免数据丢失 |
| EPUB 在 Apple Books 里目录是空的 | TOC 章节标题里有非法字符——脚本已做基础 `<>` 过滤，更复杂的字符要自己清洗 |
| 封面没显示 | 确认是 jpg/png，<2MB，路径用绝对路径或相对当前目录 |

## 验证 EPUB 是否正常

```bash
# 用 zip 命令查看结构（合规的 EPUB 必须包含这些）
unzip -l book.epub
# 应该看到：mimetype / META-INF/container.xml / EPUB/content.opf / EPUB/nav.xhtml / EPUB/toc.ncx

# Mac 上预览
open book.epub  # 自动用 Apple Books 打开

# 用 epubcheck 跑合规校验（如果装了）
java -jar epubcheck.jar book.epub
```

## 与 huashu-book-pdf 协作模式

如果你在写橙皮书，**预览**某一章的 EPUB 效果可以用 md_to_epub 快速出活：

```bash
# 单章预览
python3 <本 skill 目录>/scripts/md_to_epub.py \
    md-source/ch03.md --title "第三章预览" --author "花叔" \
    -o preview-ch3.epub
```

**最终发布**仍走 huashu-book-pdf 的 build-epub-weread.py——它会自动截图复杂表格、加版本号、对接 R2 上传脚本。
