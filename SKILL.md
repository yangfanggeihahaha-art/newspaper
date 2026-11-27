---
name: union-manuscript-review
description: 为历史手稿、报刊和扫描书籍生成离线校对 HTML，支持按页续录、刊本核字、工会 Word 和二审对照 PDF。
---

# Newspaper V 1.0

原包署名：杨昊。

## 先选任务

用户给 PDF 和页码，默认交付**可编辑离线校对 HTML**。PDF 物理页从 1 起算。印刷页码、手写页码分别按原图登记。用户指定的范围、格式和规则优先。

| 当前任务 | 先读 |
| --- | --- |
| 方格手稿 | [准备与校准](references/review-editor.md)。报刊抄件另按[报刊首录](references/newspaper-fast.md)处理刊本匹配与竖排防漏。 |
| 无字格印刷件 | [印刷体](references/print-review.md)。有可靠文字层的横排件用 `fast-print`，扫描件、分栏和竖排按版面准备。混排按物理页配置。 |
| 已有 HTML，要继续校对、交接或导出 | [校对台与交接](references/workbench.md)。 |
| 只要文字、查疑字 | 先看原图。Newspaper 按下文先查刊本。纯文本未指定字形时忠实横排。单字不明用 `○`，连续残缺且字数未知时记位置。需要逐行留痕时读[底稿复核](references/line-review.md)。 |
| 工会 Word 或排版检查 | [工会 Word](references/union-word.md)。普通 Word 按本次模板；只有草稿时可检查格式，逐字结论需对应原图。 |

只读当前任务和步骤所需的参考。此仓库附离线 HTML 编辑器。指定的 Word 模板和字体由用户在本机提供。

## PDF 到校对 HTML

1. **准备或续跑。** 从 `scripts/review_materials.py` 运行。已有 `ledger.json` 先用 `status` 找「续录位置」。新任务用 `prepare` 一次生成叠框、编号行图和页眉页脚图。先试读，再核格位，仅重出偏差页。可靠文字层用 `fast-print`，随后检查待核报告。
2. **首录前查刊本。** Newspaper 横排、竖排都按篇先查。试读篇名和清楚的短句，查工作目录记录及本地指纹。未命中当前篇时，按[刊本检索](references/edition-search.md)做一轮查询并记结果，再首录。同篇跨页复用，换篇重新查。报刊用 `fast-print` 时也先查刊本。
3. **当页入账。** 工会材料首录前读[录文规范](references/transcription.md)。按编号读图，用[分批入账](references/ledger-entry.md)把本页正文、页码、疑字一起 `apply`，再读下一页。中断前可先存已读行。刊本供核字，文字、断行和格位以原图为准。
4. **检查并打包。** 用 `status` 查缺行和空格笔迹；回图处理后 `pack`。未读保留 `null`，实际空白才按空格录。若看图受阻或只完成部分，用 `pack --allow-incomplete` 交待续录 HTML 并写清进度。
5. **校对与交付。** 抽查阅读顺序、首尾格、页码和跨页衔接。需要交接时保存带素材和进度的 HTML；按要求从当前稿导出 Word、二审 PDF。工会 Word 中无法辨认的正文单字用标黄空格。交付说明实际物理页范围、刊本查证状态和待核事项。
