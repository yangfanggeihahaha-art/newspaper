# 准备与校准方格手稿

与原稿正文同字号的文字按正文格式录入，包括编号标题，可按原稿另起段。Newspaper 类所有标题均按正文格式。准备台账时传 `--source-kind newspaper`（`prepare`、`fast-print` 均支持）；PDF 位于名为 `newspaper` 的目录下时会自动识别。混合资料可按页配置 `"source_kind":"newspaper"` 或 `"book"`。

## 方格繁体手稿的默认流程

1. 解压或调用已安装技能，在本机读取指定 PDF 物理页。使用 Python 3.9+、Pillow 和 NumPy。脚本优先用 PyMuPDF，缺少时直接调用本机 pdftoppm，使用 pypdf 或 pdfinfo 核实页数。两种方式均可离线执行。两种渲染器均不可用时，可尝试离线编辑器的 PDF 几何切分与素材导出，复核其模板格框后继续逐格入账和打包。大文件可按页范围分批准备到不同工作目录。
2. 先运行一次 prepare。脚本尝试检测连续等距格线；对项目常见的断续格线，可沿用横排 15 行 × 20 格拟合或竖排 20 列 × 20 格模板作为待核候选。页脚容量和刻度不用于数格。横排编号 L，竖排编号 C。长行、长列按每 10 格分段，竖列超过 20 格时输出后续裁图。已知阅读方向时显式指定 `--layout vertical` 或 `--layout horizontal`，避免把横向纸张等同于竖排书写。
3. 查看 `read-p0001/overlay.jpg` 一类的叠图。检查上、中、下和左右边界，贴合就直接读取本页编号行图；偏离时修订该页台账的像素坐标，再运行 aids 重出预览和裁图。保留核过的逐格 `cell_boxes`。有行间空带时，以每行印刷格的上下边界为准，格高与相邻两行的间距分别测量。模板未匹配时用 `--layout custom`，按实际阅读方向与格位填入。边界、底字和页码避免计作正文格。

```bash
python scripts/review_materials.py prepare 原稿.pdf --work review-work --pages 1-3 --dpi 180
python scripts/review_materials.py status review-work/ledger.json
python scripts/review_materials.py aids review-work/ledger.json --pages 2
```

## 指定不同稿纸规格

每页先看 `overlay.jpg`，首录用同目录的编号分组图，页码从 `margins.jpg` 的页首与页脚读取。看不清时放大对应局部。续录同一 PDF 时复用已验证的版式参数，并检查新页叠框。改动格框后用 `aids --pages` 只重出该页素材。

规格写成「物理列数 × 物理行数」，与阅读方向独立。比如 `40x15` 表示纸面横向 40 格、纵向 15 格。格线清楚且检测出的规格一致时，可以只传 `--grid`。若检测不到或需要修正，指定格区 `--bounds`。格区是首末写字格围成的范围，顺序为左、上、右、下，相对整页图取 0–1。下例的格区数字仅为示例，须按原页填写。

```bash
python scripts/review_materials.py prepare 原稿.pdf --work review-work --pages 1 --layout horizontal --grid 40x15 --bounds 0.08,0.10,0.94,0.88
python scripts/review_materials.py prepare 原稿.pdf --work mixed-work --pages 1-4 --grid-config grids.json
```

同一个 PDF 可按物理页覆盖。均匀行间留白用 `row_fill` 指定实际格高占行距的比例，均匀列间留白用 `column_fill` 指定实际格宽占列距的比例。均缺省为 1。有空带时同时给规格和边界。

```json
{
  "1":{"layout":"horizontal","grid":"40x15","bounds":[0.08,0.10,0.94,0.88]},
  "2":{"layout":"vertical","grid":"20x20","bounds":[0.09,0.08,0.94,0.92],"column_fill":0.7}
}
```

均匀分格后查看叠图。透视、折痕、非等距或缺失格线导致明显偏离时，按实际格框修改该页台账并重出裁图。准备到新目录可保留先前录入进度。HTML 的 PDF 几何切分按钮仍提供原有固定模板。混合规格从 WorkBuddy 或命令行 prepare 生成。

格框核定后，按[分批入账与打包](ledger-entry.md)继续。已有台账先运行 `status`。
