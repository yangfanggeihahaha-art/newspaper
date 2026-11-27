# 无字格印刷体逐行校对

## 横排书籍有文字层时

先检查抽样页是否可正常复制文字、文字层是否贴合扫描图，然后用一条命令读取文字与字符坐标、校验行匹配、识别常见页底页码并生成 HTML。脚本需要 PyMuPDF、NumPy 和 Pillow，无需调用 OCR 或联网。

```bash
python scripts/review_materials.py fast-print 原稿.pdf --pages 6-20 --work review-work
```

通常先试自动版心。同版型若要排除装饰线、图注或正文以外的区域，在配置文件的 `default` 中设一次 `regions` 或 `bounds`；特殊页以物理页号覆盖。用 `--grid-config` 指定该文件。若页底数字是正文，设 `keep_footer_line:true` 留作普通印刷行。

`review-work/review-report.json` 列出逐页成功行数、待核行号及框位。待核条目保留原图与可用的文字层线索，进入 HTML 并阻止不完整的 Word 和二审 PDF 导出。先复看报告对应的裁图，可运行 `aids review-work/ledger.json` 生成叠框与编号裁图。边界无误时用 apply 补录对应行并确认几何后再 pack；若报告显示漏行或串栏，先修正区域或台账行框。零条待核表示未发现坐标匹配异常，仍需按交付要求核对文本内容。

## 图像扫描件和其他版面

给 PDF 和页码时直接走 prepare → apply → pack，交付离线校对 HTML。先粗看所选页的版面，确定书籍单栏、报刊分栏或其他区域。断网时可用本地渲染和图像切行。

```bash
python scripts/review_materials.py prepare 原稿.pdf --pages 1-3 --layout print --work review-work
```

横排单栏直接用 `--layout print`。脚本会尝试小角度纠偏、查找双栏间的连续留白，再在各文字区内用投影与波谷分开物理行。竖排印刷体用 `--layout print-vertical`，区内从右往左读列。正文外的页首、页底和页码可用 `--bounds` 排除，按项目规则另录页码。

需要逐字对位且横排 PDF 有可靠文字层时，加 `--print-glyphs`。脚本将可唯一匹配的印刷行拆成原始字位，保留标点与字间空格。核对叠框后可用空 `bands` 和 `geometry_checked:true` 确认已有文字。缺少可靠坐标的行仍用宽幅整行编辑框；查看编号裁图后补录。全页为图像扫描时可先按整行处理。

复杂版面准备一个按物理页配置的 JSON，用 `--grid-config regions.json`。每个矩形为左、上、右、下，坐标按整页的 0–1 比例。区域顺序就是阅读顺序。横跨两栏的标题可单独列为第一块。无框名册以文字栏作为区域，让同栏上下折行各自切开；原稿排成「性／别」两行时，保留成两条可分别校对的文字。切分无需姓名列或固定记录高度。

```json
{"4":{"layout":"print","regions":[[0.06,0.10,0.47,0.89],[0.51,0.10,0.95,0.89]]}}
```

查看每页的 `overlay.jpg` 与带编号裁图。逐区检查粘行、串栏、遗漏的短行和标点。能读到 PDF 文字层或坐标 OCR 时，把它作为定位、识字的参考，与图对照。从裁图录每条完整文字，一条只对应一个编号。发现合切、误拆或漏行，先在台账中拆分、合并或补入区域内的行，给每条行设置独立 `box`、`cell_boxes:[box]`、`tokens:[null]` 与 `print_line:true`，然后运行 aids 重看；已有文字必须回图重新对应。对看不清的片段按项目规则记疑字。

```json
{"page":4,"geometry_checked":true,"bands":{"L01":"第一条实际印刷行","L02":"第二条实际印刷行"}}
```

用 apply 分批入账并 pack。HTML 及二审 PDF 按原稿物理行对照。正文页的 Word 按校对行出段落。对原稿为表格的页，打包前核对表格映射和表头、记录数、列数、空栏、折行归属，从同一份 HTML 导出可编辑无框表。表内文字统一三号，页码沿用[Word 排版规则](formatting.md)。

## 逐行校对后还原印刷表格

- 整页是规则名册时，在该页配置从左到右的 `regions`，并加 `"print_table":{"anchor_region":1}`。锚点栏应有一行表头及每条记录恰好一条字行，例如姓名或序号。列数取区域数，空栏也应划区。脚本按锚点划分记录，把同一单元格的多条裁图按原顺序合并。查看台账的 `print_table.rows` 和原图核实归属。
- 已生成的逐行台账也可用 `apply` 补映射，例如 `{"page":2,"geometry_checked":true,"bands":{},"print_table":{"anchor_region":1,"columns":14}}`。复杂表头、锚点折行或缺值时，按原图明确填写 `print_table.rows`（行 → 栏 → 裁图编号）和 `widths`（相对列宽）。编号从 1 起，每条裁图只能用一次，空栏写 `[]`。需要合并单元格或同页混排时，按 Word 工作流核定复杂版面。
