# 分批入账与打包

从[准备与校准](review-editor.md)生成的编号行图和台账开始。要接手校对 HTML 或导出成稿时，读[校对台与交接](workbench.md)。

## 分批首录和续跑

Newspaper 类方格手稿按[报刊快速首录](newspaper-fast.md)使用下一页预读、刊本指纹匹配与起止格简写。

一页一批。看编号行图定位起止格，用 `margins.jpg` 核页首和页脚。同一批提交正文、可见原稿页码和疑字，再开始下一页。需提前停下时，先提交本页已读行，未读行保留 `null`。字形不明用 ○，待核候选用 `{"text":"某","uncertain":true}`，实际空白用 `_` 或 `~`。

有刊本线索时看 [刊本检索](edition-search.md)。利用刊本核字，依据原图格号记录断行与标点。

批次格式示例仅展示一行，实际可填多行。叠图核对通过后，可在首次提交时同时设 `geometry_checked:true`。每条行是按格号排列的完整 token 数。竖排批次使用 `"bands":{"C01":…}`，同样先看叠图。

```json
{"page":1,"geometry_checked":true,"handwritten_page":"81","bands":{"L01":"_|_|工|友|到|会|。|~|~|~|~|~|~|~|~|~|~|~|~|~"}}
```

```bash
python scripts/review_materials.py apply review-work/ledger.json p0001-L01-L03.json
python scripts/review_materials.py status review-work/ledger.json
```

可用 token 数组记录共格、标黄候选和划除。需要段落或标题属性时，一行可写成 `{"tokens":"…","paragraph_start":true,"role":"title"}`。重试同一批是幂等的。复核修订已录的行时加 `--replace`。台账保存后可以关闭会话，从 status 列出的缺行继续。准备命令会保护已有台账。完成所有待处理行后直接打包。

遇到共格、复杂留白、页码、表格或字符格式时，查[特殊格位与版式](ledger-details.md)。

## 检查与打包

每页可先核对首尾格、段末空位和同手疑字，再确认该页。检查没有把模板偏移、漏字和空格互相抵消。

```bash
python scripts/review_materials.py pack review-work/ledger.json
```

重打包前明确选用哪个台账。重新拟合后，从新台账打包，并回读 HTML 的 `materials.ledger`，对照新台账核验格框坐标和文字；图像压缩成功与格框更新是两项独立检查。

由 `pack` 生成交付 HTML。脚本在像素尺寸不变的情况下压缩扫描图，HTML 内每张素材只存一份，仍可离线打开。原 PDF 与工作目录内的 PNG 保留原样。若扫描模糊，核字时可回看原 PDF。

打包时默认从准备台账读取原 PDF 文件名，并根据本次实际打包的物理页生成材料名。比如处理 00000055-02-08.pdf 的第 1–3 页，会生成 `00000055-02-08-第1–3页-逐格校对.html`。保存进度及导出初稿、修订稿和二审 PDF 都沿用相同材料名前缀。旧台账缺少来源名时，用 `--name 00000055-02-08-第1–3页` 指定完整前缀；如需指定 HTML 保存目录，也可传完整的 `--output` 路径。打包后交付生成的 HTML。允许时在浏览器打开校对页，检查页号、首末格、原图与初稿位置以及任一跨页例子。若用户要求独立 Word 初稿，可以打开 HTML 点「下载原始初稿 Word」，或使用本地文档工具依据同一台账生成。HTML 里的格内底稿与这个 Word 初稿来自同一份数据。
