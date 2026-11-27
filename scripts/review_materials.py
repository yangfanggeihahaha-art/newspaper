"""Prepare PDF pages and embed a cell-by-cell draft in the offline editor."""
import argparse
import base64
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
from grid_workflow import (apply_reading, blank_ink_message, build_print_table, detect_rectangular,
                           fit_horizontal, make_reading_aids, reading_status, rectangular_grid,
                           save_ledger, validate_print_table, vertical_blank_ink)

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "review-editor.html"
EDITION_LEADS = TEMPLATE.parents[1] / "references" / "edition-leads.json"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def pdf_source_kind(args, options):
    value = options.get("source_kind") or args.source_kind
    if value is None and any(part.lower() == "newspaper" for part in args.pdf.parent.parts):
        return {"source_kind": "newspaper"}
    if value not in (None, "newspaper", "book"):
        raise ValueError("source_kind 须为 newspaper 或 book")
    return {"source_kind": value} if value else {}


def edition_lookup(pdf):
    digest = sha256()
    with pdf.open("rb") as source:
        for block in iter(lambda: source.read(1024*1024), b""):
            digest.update(block)
    fingerprint = digest.hexdigest()
    return [lead for lead in read_json(EDITION_LEADS) if lead["source_sha256"] == fingerprint]


def report_edition_match(args):
    leads = edition_lookup(args.pdf)
    if not leads:
        print("未命中本地刊本指纹。首录前按 references/edition-search.md "
              "用篇名与原稿短句查刊本，记录结果后继续。")
        return
    output = args.work / "edition-match.json"
    save_ledger(output, leads)
    print(output)
    print("首录前先核对当前篇目的两处原文锚点。超出已核范围或遇到换篇时重新定位。")
    for lead in leads:
        print(f"已知刊本：{lead['title']} {lead['scan_url']}")
        for location in lead["verified_locations"]:
            print(f"手稿 PDF 第 {location['source_pdf_page']} 页 → 刊本扫描第 "
                  f"{location['edition_pdf_page']} 页 | {' / '.join(location['anchors'])}")


def newspaper_overview(work, pages):
    from PIL import Image, ImageDraw

    for start in range(0, len(pages), 8):
        group = pages[start:start+8]
        sheet = Image.new("RGB", (1200, 440*((len(group)+3)//4)), "white")
        draw = ImageDraw.Draw(sheet)
        for i, page in enumerate(group):
            number = page["page_number"]
            source = work / f"read-p{number:04}" / "overlay.jpg"
            x,y = (i%4)*300, (i//4)*440
            with Image.open(source) as image:
                image.thumbnail((296,405))
                sheet.paste(image,(x,y+27))
            draw.text((x+6,y+6), f"PDF {number} | {page['geometry']}", fill="#154879")
        output = work / f"overview-{group[0]['page_number']:04}-{group[-1]['page_number']:04}.jpg"
        sheet.save(output, quality=92)
        print(output)


def script_pattern(identifier):
    return re.compile(r'(<script id="' + identifier + r'"[^>]*>)(.*?)(</script>)', re.S)


def selected_pages(spec, count):
    if not spec:
        return range(1, count + 1)
    pages = set()
    for piece in spec.split(","):
        match = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", piece)
        if not match:
            raise ValueError("页范围格式示例：22-28 或 1,3-5")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValueError(f"PDF 共 {count} 页，页范围超界：{piece}")
        pages.update(range(first, last + 1))
    return sorted(pages)


def scaled(box, sx, sy):
    return [round(n * (sx if i % 2 == 0 else sy)) for i, n in enumerate(box)]


def grid_shape(value):
    match = re.fullmatch(r"(\d+)[x×X](\d+)", value)
    if not match or any(not 1 <= int(n) <= 300 for n in match.groups()):
        raise ValueError("规格用 列数x行数，每方向 1–300 格，例如 40x15")
    return tuple(map(int, match.groups()))


def grid_bounds(value, size):
    values = [float(x) for x in value.split(",")] if isinstance(value, str) else value
    if not isinstance(values, list) or len(values) != 4:
        raise ValueError("格区用左,上,右,下，范围 0–1")
    l,t,r,b = values
    if not (0 <= l < r <= 1 and 0 <= t < b <= 1):
        raise ValueError("格区用左,上,右,下，范围 0–1")
    return tuple(round(v*size[i%2]) for i,v in enumerate(values))


def grid_geometry(path, size, orientation, options):
    area = options.get("bounds")
    bounds = grid_bounds(area, size) if area is not None else None
    shape = options.get("grid")
    if shape is None:
        if options.get("row_fill",1) != 1 or options.get("column_fill",1) != 1:
            raise ValueError("有行间或列间空带时，同时指定 --grid 和 --bounds")
        detected = detect_rectangular(path, bounds)
        if detected:
            xs,ys = detected
            return rectangular_grid(xs,ys,orientation), f"detected-{len(xs)-1}x{len(ys)-1}"
        return None
    nx,ny = grid_shape(shape)
    if bounds is None:
        detected = detect_rectangular(path)
        if detected and (len(detected[0])-1,len(detected[1])-1)==(nx,ny):
            return rectangular_grid(*detected,orientation), f"detected-{nx}x{ny}"
        raise ValueError("当前页无法从格线确定所指定规格的边界，请提供 --bounds 或页配置")
    l,t,r,b = bounds
    row_fill,column_fill = options.get("row_fill",1),options.get("column_fill",1)
    if not (0 < row_fill <= 1 and 0 < column_fill <= 1):
        raise ValueError("行高占比、列宽占比须大于 0 且不超过 1")
    if (r-l)*column_fill < nx*2 or (b-t)*row_fill < ny*2:
        raise ValueError("格区太小，无法生成足够大的格框")
    # Bounds enclose the first and last writing cells, excluding trailing gutters.
    xs = [l+i*(r-l)/(nx-1+column_fill) for i in range(nx+1)]
    ys = [t+i*(b-t)/(ny-1+row_fill) for i in range(ny+1)]
    return rectangular_grid(xs,ys,orientation,row_fill,column_fill), f"specified-{nx}x{ny}"


def pdf_pages(pdf, spec, dpi, work):
    try:
        import pymupdf
    except ImportError:
        pymupdf = None
    if pymupdf is not None:
        print("PDF 渲染：本机 PyMuPDF")
        with pymupdf.open(pdf) as source:
            if source.needs_pass:
                raise ValueError("PDF 已加密，请提供可读取副本")
            for n in selected_pages(spec, len(source)):
                pixmap = source[n-1].get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB)
                name = f"p{n:04}.png"
                pixmap.save(work / name)
                yield n, name, [pixmap.width, pixmap.height]
        return

    from PIL import Image

    renderer = shutil.which("pdftoppm")
    if not renderer:
        raise ValueError("缺少 PyMuPDF，且找不到 pdftoppm。请使用技能自带编辑器的 PDF 几何切分，或提供可用的本机渲染器。")
    print("PDF 渲染：本机 Poppler (pdftoppm)")
    try:
        from pypdf import PdfReader
    except ImportError:
        pdfinfo = shutil.which("pdfinfo")
        if not pdfinfo:
            raise ValueError("Poppler 渲染需要 pdfinfo 或 pypdf 读取总页数")
        info = subprocess.run([pdfinfo, str(pdf.resolve())], capture_output=True, check=True)
        count = int(re.search(rb"^Pages:\s*(\d+)", info.stdout, re.M)[1])
    else:
        reader = PdfReader(pdf)
        if reader.is_encrypted:
            raise ValueError("PDF 已加密，请提供可读取副本")
        count = len(reader.pages)
    for n in selected_pages(spec, count):
        prefix = work.resolve() / f"p{n:04}"
        result = subprocess.run([renderer, "-f", str(n), "-l", str(n), "-r", str(dpi),
                                 "-png", "-singlefile", str(pdf.resolve()), str(prefix)],
                                capture_output=True)
        if result.returncode:
            raise ValueError(f"PDF 第 {n} 页渲染失败：" + result.stderr.decode(errors="replace").strip())
        image_path = prefix.with_suffix(".png")
        with Image.open(image_path) as image:
            yield n, image_path.name, list(image.size)


def prepare(args):

    profiles = json.loads(script_pattern("pdf-grid-profiles").search(
        TEMPLATE.read_text(encoding="utf-8"))[2])
    args.work.mkdir(parents=True, exist_ok=True)
    path = args.work / "ledger.json"
    if path.exists():
        raise ValueError("此目录已有台账。用 status / apply 继续，或为新任务指定另一目录。")
    overrides = read_json(args.grid_config) if args.grid_config else {}
    defaults = {k:getattr(args,k) for k in ("layout","grid","bounds","row_fill","column_fill")}
    ledger = []
    for number, name, size in pdf_pages(args.pdf, args.pages, args.dpi, args.work):
        options = {**defaults, **overrides.get("default", {}), **overrides.get(str(number),{})}
        source_kind = pdf_source_kind(args, options)
        orientation = options["layout"]
        if orientation in {"print","print-vertical"}:
            from print_lines import align_pdf_glyphs, locate_print_lines

            vertical = orientation == "print-vertical"
            area = grid_bounds(options["bounds"], size) if options["bounds"] is not None else (0,0,*size)
            regions = [grid_bounds(region,size) for region in options.get("regions", [])] or None
            glyphs = (args.print_glyphs or options.get("print_glyphs")) and not vertical
            if glyphs:
                try:
                    import pymupdf
                except ImportError:
                    glyphs = False
            bands = locate_print_lines(args.work/name, area, regions, vertical, rectify=not glyphs)
            if glyphs:
                with pymupdf.open(args.pdf) as pdf:
                    align_pdf_glyphs(pdf[number-1], bands, size)
            page = dict(image=name, image_size=size, page_number=number, source_name=args.pdf.stem,
                        label=f"PDF 第 {number} 页", orientation="vertical" if vertical else "horizontal",
                        geometry="print-lines" if bands else "print-needs-check", draft_complete=False,
                        **source_kind)
            page["columns" if vertical else "rows"] = bands
            if "print_table" in options:
                if vertical or not regions:
                    raise ValueError("印刷表格须按从左到右的顺序配置横排 regions")
                table = options["print_table"]
                page["print_table"] = build_print_table(bands, table["anchor_region"], len(regions))
            ledger.append(page)
            make_reading_aids(args.work, page)
            continue
        if orientation not in {"auto","horizontal","vertical","custom"}:
            raise ValueError(f"PDF {number}: 无效的 layout")
        if orientation == "auto":
            orientation = "vertical" if size[0] > size[1] else "horizontal"
        vertical = orientation == "vertical"
        page = dict(image=name, image_size=size, page_number=number,
                    orientation=orientation, label=f"PDF 第 {number} 页",
                    source_name=args.pdf.stem,
                    source_page_display="", handwritten_page="", draft_complete=False, **source_kind)
        if orientation == "custom":
            page["orientation"] = "horizontal"
        key = "columns" if vertical else "rows"
        profile = profiles.get(orientation)
        page[key] = []
        if profile:
            rw, rh = profile["reference_size"]
            if abs((size[0] / size[1]) / (rw / rh) - 1) <= 0.035:
                sx, sy = size[0] / rw, size[1] / rh
                page[key] = [
                    dict(box=scaled(band["box"], sx, sy),
                         cell_boxes=[scaled(box, sx, sy) for box in band["cell_boxes"]],
                         tokens=[None] * len(band["cell_boxes"]), mapping_status="template")
                    for band in profile["bands"]
                ]
        geometry = None
        shape = grid_shape(options["grid"]) if options["grid"] else None
        measure_first = (orientation == "horizontal" and shape == (20,15) and
                         options["row_fill"] == options["column_fill"] == 1 and
                         (options["bounds"] is None or source_kind.get("source_kind") == "newspaper"))
        if measure_first:
            fitted = fit_horizontal(args.work / name)
            if fitted:
                geometry = fitted, "fitted-15x20"
            elif options["bounds"] is not None:
                bounds = grid_bounds(options["bounds"], size)
                detected = detect_rectangular(args.work/name, bounds)
                if detected and (len(detected[0])-1,len(detected[1])-1) == shape:
                    geometry = rectangular_grid(*detected, orientation), "detected-20x15"
                else:
                    raise ValueError(f"PDF {number} 页：无法测定 20×15 格线。存在行间留白时须测实际格高，"
                                     "再以 --row-fill 配合格区设置；确认需手动等分时选 --layout custom。")
        if geometry is None and (orientation != "custom" or options["grid"]):
            geometry = grid_geometry(args.work/name,size,page["orientation"],options)
        if geometry:
            page[key],page["geometry"] = geometry
        elif options["bounds"] is not None:
            page[key] = []
            page["geometry"] = "custom-needed"
        elif orientation == "horizontal" and page[key]:
            fitted = fit_horizontal(args.work / name)
            if fitted:
                page[key] = fitted
            page["geometry"] = "fitted-15x20" if fitted else "template-needs-check"
        else:
            page["geometry"] = "template-needs-check" if page[key] else "custom-needed"
        ledger.append(page)
        make_reading_aids(args.work, page)
    save_ledger(path, ledger)
    news = [page for page in ledger if page.get("source_kind") == "newspaper"]
    if news:
        newspaper_overview(args.work, news)
        for page in news:
            folder = args.work / f"read-p{page['page_number']:04}"
            first = next(iter(sorted(folder.glob("L*-L*.jpg")) + sorted(folder.glob("C*-C*.jpg"))), None)
            if first:
                print(f"看图试读：{first}（读出一小段并核对格位，再读全批）")
                break
        report_edition_match(args)
    print(path)
    reading_status(args.work, ledger)


def validate_box(box, size):
    if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
        raise ValueError("格框须为整数像素 [左,上,右,下]")
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= size[0] and 0 <= y0 < y1 <= size[1]):
        raise ValueError(f"格框超出原稿：{box}")


def material_name(ledger):
    sources = {page.get("source_name") for page in ledger}
    if len(sources) != 1 or not next(iter(sources)):
        raise ValueError("旧台账或混合来源台账请用 --name 指定材料名（含页码）")
    source = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", next(iter(sources))).strip(" .")
    if not source:
        raise ValueError("请用 --name 指定有效的材料名")
    ranges = []
    for page in ledger:
        number = page["page_number"]
        if ranges and number == ranges[-1][1] + 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    pages = "、".join(str(a) if a == b else f"{a}–{b}" for a,b in ranges)
    return f"{source}-第{pages}页"


def embedded_image(source):
    """Keep pixel coordinates and color while reducing scan storage."""
    from PIL import Image

    with Image.open(io.BytesIO(source)) as image:
        size = list(image.size)
        mime = Image.MIME[image.format]
        if image.format == "PNG" and image.mode in {"L", "RGB"} and "transparency" not in image.info:
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=92, subsampling=0, optimize=True)
            if buffer.tell() < len(source):
                source, mime = buffer.getvalue(), "image/jpeg"
    return size, f"data:{mime};base64," + base64.b64encode(source).decode("ascii")


def write_editor(payload, output):
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html, count = script_pattern("materials").subn(
        lambda match: match[1] + data + match[3], TEMPLATE.read_text(encoding="utf-8"))
    if count != 1:
        raise ValueError("找不到唯一的素材区域")
    output.write_text(html, encoding="utf-8")


def pack(args):
    ledger = read_json(args.ledger)
    if args.source_kind and isinstance(ledger, list):
        for page in ledger:
            page["source_kind"] = args.source_kind
    if args.allow_incomplete:
        if not isinstance(ledger, list) or not ledger:
            raise ValueError("ledger.json 需要至少一个来源页")
        for page in ledger:
            bands = page["columns" if page["orientation"] == "vertical" else "rows"]
            if not bands and page.get("page_kind", "text") == "text":
                bands.append(dict(box=[0,0,*page["image_size"]], mapping_status="pending",
                                  note="尚未建立格框，待复核。"))
            for band in bands:
                if band.get("mapping_status") != "checked" or None in band.get("tokens", []):
                    band.update(mapping_status="pending", note=band.get("note") or "本行尚未完成首录或格位复核。")
    return pack_ledger(ledger, args.ledger.parent, args.name, args.output, allow_pending=args.allow_incomplete)


def pack_ledger(ledger, work, title, output, *, allow_pending=False):
    if not isinstance(ledger, list) or not ledger:
        raise ValueError("ledger.json 需要至少一个来源页")
    images = {}
    previous = 0
    for page in ledger:
        number = page["page_number"]
        if type(number) is not int or number <= previous:
            raise ValueError("PDF 物理页号应按实际顺序递增")
        previous = number
        name = page["image"]
        if Path(name).name != name or not name.lower().endswith((".png", ".jpg", ".jpeg")):
            raise ValueError("图片须为素材目录下的 PNG 或 JPEG 文件名")
        if name not in images:
            images[name] = embedded_image((work / name).read_bytes())
        size, _ = images[name]
        if size != page.get("image_size"):
            raise ValueError(f"PDF {number} 页：格框尺寸与图像不一致")
        if page.get("draft_complete") is not True and not allow_pending:
            raise ValueError(f"PDF {number} 页：逐格初稿未完成")
        orientation = page.get("orientation")
        if orientation not in {"horizontal", "vertical"}:
            raise ValueError(f"PDF {number} 页：请核定阅读方向")
        bands = page["columns" if orientation == "vertical" else "rows"]
        if "print_table" in page:
            validate_print_table(page["print_table"], bands)
        kind = page.get("page_kind", "text")
        if kind not in {"text", "blank", "unreadable"} or bool(bands) != (kind == "text"):
            raise ValueError(f"PDF {number} 页：请核对行列或页级状态")
        for index, band in enumerate(bands, 1):
            validate_box(band["box"], size)
            if allow_pending and band.get("mapping_status") == "pending":
                continue
            if band.get("mapping_status") != "checked":
                raise ValueError(f"PDF {number} 页第 {index} 行/列：先对图确认格框")
            cells = band["tokens"]
            boxes = band["cell_boxes"]
            if not 1 <= len(cells) == len(boxes) <= 300:
                raise ValueError(f"PDF {number} 页第 {index} 行/列：文字与格框数不一致")
            band["slots"] = len(cells)
            for cell, box in zip(cells, boxes):
                validate_box(box, size)
                if isinstance(cell, str) and cell and not re.search(r"[\r\n\t]", cell):
                    continue
                if not isinstance(cell, dict) or not isinstance(cell.get("text"), str):
                    raise ValueError("未读格禁止作为空白打包")
                state = cell.get("state")
                text = cell["text"]
                if re.search(r"[\r\n\t]", text):
                    raise ValueError("单格不能含换行或制表符")
                if not text and state not in {"空白段末", "空白版面"}:
                    raise ValueError("空白格须确认空白状态；有墨迹且不可辨用 ○")
                if text and state in {"空白段末", "空白版面"}:
                    raise ValueError("空白状态不能有文字")
        findings = vertical_blank_ink(page, work)
        if findings:
            message = blank_ink_message(page, findings)
            if not allow_pending:
                raise ValueError(message + "。回看列图，补字、标疑字或确认空格后再打包。")
            print(message)
            page["draft_complete"] = False
            for column, slots in findings.items():
                band = bands[column-1]
                band["blank_ink_slots"] = slots
                for slot in slots:
                    band["tokens"][slot-1] = dict(text="○", state="字", uncertain=True)
    name = title or material_name(ledger)
    if output is None and re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
        raise ValueError("材料名包含文件名不允许的字符，请检查 --name")
    printed = all(page.get("geometry") == "print-lines" for page in ledger)
    pending = any(not p.get("draft_complete") for p in ledger)
    output = output or Path(f"{name}-{'逐行' if printed else '逐格'}校对{'-待续录' if pending else ''}.html")
    write_editor(dict(ledger=ledger, images={key: data for key, (_, data) in images.items()}, name=name), output)
    print(output)


def fast_print(args):
    import pymupdf
    from print_lines import align_pdf_glyphs, locate_print_lines
    from time import perf_counter

    started = perf_counter()
    args.work.mkdir(parents=True, exist_ok=True)
    ledger_path = args.work / "ledger.json"
    if ledger_path.exists():
        raise ValueError("此目录已有台账，请换一个 --work 目录")
    settings = read_json(args.grid_config) if args.grid_config else {}
    ledger, report = [], []
    with pymupdf.open(args.pdf) as pdf:
        if pdf.needs_pass:
            raise ValueError("PDF 已加密，请提供可读取副本")
        for number in selected_pages(args.pages, len(pdf)):
            source = pdf[number-1]
            pix = source.get_pixmap(dpi=args.dpi, colorspace=pymupdf.csRGB)
            size = [pix.width,pix.height]
            name = f"p{number:04}.png"
            path = args.work / name
            pix.save(path)
            options = {**settings.get("default", {}), **settings.get(str(number), {})}
            area = grid_bounds(options["bounds"],size) if "bounds" in options else (0,0,*size)
            regions = [grid_bounds(r,size) for r in options.get("regions",[])] or None
            bands = locate_print_lines(path,area,regions,rectify=False,skip_rules=True)
            footer, missing = align_pdf_glyphs(source,bands,size,
                regions or ([area] if "bounds" in options else None),audit=True,
                take_page_number=not options.get("keep_footer_line"))
            page_fields = {}
            if footer:
                (l,t,r,b), value = footer
                sx, sy = size[0]/source.rect.width, size[1]/source.rect.height
                bands = [band for band in bands if not (
                    (t-4)*sy <= (band["box"][1]+band["box"][3])/2 <= (b+4)*sy and
                    (l-8)*sx < band["box"][2] and band["box"][0] < (r+8)*sx)]
                relative_x = (l+r)/2/source.rect.width
                page_fields.update(source_page_display=value, source_page_position="bottom",
                                   source_page_side="center" if .35 <= relative_x <= .65 else
                                   "left" if relative_x < .35 else "right")
            for band in bands:
                if band.get("print_glyphs"):
                    band["mapping_status"] = "checked"
                else:
                    band.update(mapping_status="pending", note="图像行未能匹配可靠字位，待复核。")
            if missing:
                bands.extend(dict(box=row["box"],mapping_status="pending", print_line=True,
                                  note="文字层有未匹配的内容，待检查是否漏行或裁边。", ai_before=row["text"])
                             for row in missing if row["box"][0]<row["box"][2] and row["box"][1]<row["box"][3])
            if not bands:
                bands.append(dict(box=list(area),mapping_status="pending",print_line=True,
                                  note="未找到可定位的印刷行，请核对原页。"))
            for band in bands:
                if band["mapping_status"] == "pending":
                    band.setdefault("cell_boxes", [band["box"].copy()])
                    band.setdefault("tokens", [None])
            issues = [{"line":i,"box":b["box"],"reason":b["note"],"text_layer":b.get("ai_before","")}
                      for i,b in enumerate(bands,1) if b["mapping_status"] == "pending"]
            page = dict(image=name,image_size=size,page_number=number,source_name=args.pdf.stem,
                        label=f"PDF 第 {number} 页",orientation="horizontal",geometry="print-lines",
                        rows=bands,draft_complete=not issues,**page_fields,**pdf_source_kind(args, options))
            if "print_table" in options:
                if not regions or issues:
                    raise ValueError("表格快跑需有按栏区域和可靠文字坐标，请用 prepare → apply → pack 复核")
                table = options["print_table"]
                page["print_table"] = build_print_table(bands, table["anchor_region"], len(regions))
            ledger.append(page)
            report.append(dict(page=number,aligned_lines=len(bands)-len(issues),review=issues))
    if any(page.get("source_kind") == "newspaper" for page in ledger):
        report_edition_match(args)
    save_ledger(ledger_path,ledger)
    pack_ledger(ledger,args.work,args.name,args.output,allow_pending=True)
    elapsed = round(perf_counter()-started,2)
    (args.work/"review-report.json").write_text(
        json.dumps(dict(seconds=elapsed,pages=report),ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"{len(ledger)} 页，{sum(p['aligned_lines'] for p in report)} 条逐字行，"
          f"{sum(len(p['review']) for p in report)} 条待核，用时 {elapsed:.2f} 秒")
    print(args.work/"review-report.json")


def regenerate_aids(args):
    ledger = read_json(args.ledger)
    if args.pages:
        available = {page["page_number"] for page in ledger}
        wanted = set(selected_pages(args.pages, max(available, default=0)))
        if wanted - available:
            raise ValueError(f"台账缺少指定物理页：{sorted(wanted - available)}")
        ledger = [page for page in ledger if page["page_number"] in wanted]
    for page in ledger:
        make_reading_aids(args.ledger.parent, page)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("pdf", type=Path)
    prep.add_argument("--work", type=Path, required=True)
    prep.add_argument("--pages")
    prep.add_argument("--layout", choices=("auto", "horizontal", "vertical", "custom", "print", "print-vertical"), default="auto")
    prep.add_argument("--dpi", type=int, choices=(150, 180, 200, 240, 300), default=200)
    prep.add_argument("--grid", help="物理列数x行数，例如 40x15")
    prep.add_argument("--bounds", help="格区左,上,右,下，按页图比例 0–1")
    prep.add_argument("--row-fill", type=float, default=1.0)
    prep.add_argument("--column-fill", type=float, default=1.0)
    prep.add_argument("--grid-config", type=Path, help="以 PDF 物理页码为键的 JSON")
    prep.add_argument("--print-glyphs", action="store_true", help="横排印刷体使用 PDF 字符坐标逐字对齐")
    prep.add_argument("--source-kind", choices=("newspaper", "book"), help="按资料类别选择 Word 排版")
    prep.set_defaults(action=prepare)
    fast = commands.add_parser("fast-print", help="有文字层的横排印刷 PDF 直接生成校对 HTML")
    fast.add_argument("pdf", type=Path)
    fast.add_argument("--pages")
    fast.add_argument("--work", type=Path, required=True)
    fast.add_argument("--output", type=Path)
    fast.add_argument("--name")
    fast.add_argument("--dpi", type=int, choices=(150,180,200,240,300), default=200)
    fast.add_argument("--grid-config", type=Path, help="共用 default 版心及按页覆盖")
    fast.add_argument("--source-kind", choices=("newspaper", "book"), help="按资料类别选择 Word 排版")
    fast.set_defaults(action=fast_print)
    build = commands.add_parser("pack")
    build.add_argument("ledger", type=Path)
    build.add_argument("--name", help="覆盖材料名前缀，旧台账可指定原文件名和页码")
    build.add_argument("--output", type=Path, help="覆盖 HTML 输出路径")
    build.add_argument("--source-kind", choices=("newspaper", "book"), help="为已有台账指定资料类别")
    build.add_argument("--allow-incomplete", action="store_true", help="输出当前进度，未完成行显式待核")
    build.set_defaults(action=pack)
    status = commands.add_parser("status")
    status.add_argument("ledger", type=Path)
    status.set_defaults(action=lambda a: reading_status(a.ledger.parent, read_json(a.ledger)))
    aids = commands.add_parser("aids")
    aids.add_argument("ledger", type=Path)
    aids.add_argument("--pages", help="只重出指定 PDF 物理页的素材")
    aids.set_defaults(action=regenerate_aids)
    apply = commands.add_parser("apply")
    apply.add_argument("ledger", type=Path)
    apply.add_argument("batch", type=Path)
    apply.add_argument("--replace", action="store_true")
    apply.set_defaults(action=lambda a: apply_reading(a, read_json(a.ledger), read_json))
    args = parser.parse_args()
    try:
        args.action(args)
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, ImportError, IndexError, AttributeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"校对素材处理失败：{error}\n")


if __name__ == "__main__":
    main()
