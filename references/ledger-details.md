# 特殊格位与版式

常规首录和打包见[分批入账](ledger-entry.md)。

## 填写 ledger.json

- 先按原图阅读顺序处理，竖排稿核定实际列序再填写 `columns`，横排填写 `rows`。段落末、版面留白与涂黑字分别记录。刊本和旧初稿可提供识字候选，落到台账时逐格核实。逐格对照须在整理 Word 段落之前锁定格位。
- 每条行列写 `box`、`cell_boxes` 和等长的 `tokens`。文字和格框按同一顺序填写，标点按实际占格。若一格原有两字或字加标点，可在单个 token 内保留。别用向后平移来填补漏字。
- 已确认的字可用字符串；明确状态可用对象，例如 `{"text":"代表","state":"划除可辨"}`、`{"text":"○","state":"划除不可辨"}`、`{"text":"○","state":"符号"}`、`{"text":"某","state":"字","uncertain":true}`、`{"text":"","state":"空白段末"}`。普通不可辨字用 `"○"`，项目允许的待核候选可用 `uncertain:true`。连续划除的格按原稿依次标记。括号划除说明由 Word 导出生成，无须为其添加原稿格位。按项目规定在初稿录入时应用繁简及指定符号转换，保留原位。
- 每行或列核定几何后设 `mapping_status:"checked"`。该页所有格均按原图处理后设 `draft_complete:true`。未查看的格保留 `null`。真正的空白页或整页不可辨用 `page_kind:"blank"` 或 `"unreadable"`、空行列列表和已核定页状态。
- 记录可见印刷页码 `source_page_display` 和手写页码 `handwritten_page`。机构底字按项目规则保留在原稿图、无需录入 Word。新段落所在行列写 `paragraph_start:true`；`role:"title"` 表示另起正文段的标题。非 Newspaper 资料中，原稿明显大于正文的正式大标题用 `role:"display_title"`，页底注释用 `role:"note"`。需要复杂合并单元格、插图等额外版式时设置 `word_manual:true`，保留逐格 HTML 和二审图，按 [Word 工作流](union-word.md) 另行构建该文档。完成 Word 后读回正文并和校对 HTML 的当前文字核对。
-

## Word 原页码与字符标记

- 在 apply 批次填写 `"source_page_display":"第 39 页"`。默认在正文区页首靠左，明确在右上时使用 `"source_page_side":"right"`。手写数字用 `"handwritten_page":"82","handwritten_page_side":"right","handwritten_page_position":"bottom"`。左侧用 `left`，页首用 `top`。旧台账手写数字缺位置时按原习惯落在右下，复用前检查原图。页首号和手写数字按各自原位记录；同一编号只录一次。
- 格子可用 `{"text":"字","underline":true,"emphasis":true}` 记下划线与下着重号。两个属性按原稿选用，导出时应用到该格文字。
- 普通表格的每个台账行可用 `"table_columns":[8,12]` 表明两个单元格分别占 8、12 个格位，总和等于该行格数。连续标注的行合成同一个可编辑无边框表，下一张紧邻的表首行另加 `"table_start":true`。复杂表格走 Word 重建流程。若 Word 或 WPS 编辑视图显示灰色虚框，在表格布局中关闭「查看网格线／显示虚框」。这个开关属于编辑器视图。
