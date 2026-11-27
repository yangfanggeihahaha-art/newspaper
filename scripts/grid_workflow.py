"""Local geometry and resumable reading for the project horizontal grid."""
from itertools import product
import json
from pathlib import Path


def fit_horizontal(path):
    import numpy as np
    from PIL import Image

    with Image.open(path) as source:
        w, h = source.size
        a = np.asarray(source.convert("L").resize((1335, 1887)))
    ink = (a < 115).astype(np.float32)
    # Fit all 30 horizontal boundaries together. A printed footer is outside the search.
    xs = np.arange(155, 1180, 3)
    offsets = np.array([0, 55])
    rows = np.arange(15)
    best = (-1, None)
    for pitch, rise in product(np.arange(96.5, 100.6, .5), range(-4, 13, 2)):
        sample = np.arange(160, 1735)[:, None] + np.rint(rise * (xs - 125) / 1110).astype(int)
        scores = ink[sample, xs].mean(axis=1)
        scores = np.convolve(scores, [0.2, 0.6, 0.2], mode="same")
        for top in range(170, 244):
            indices = np.rint(top + rows[:, None] * pitch + offsets).astype(int) - 160
            values = scores[indices]
            score = float(np.median(values) + .25 * np.quantile(values, .2))
            if score > best[0]:
                best = (score, (top, pitch, rise))
    score, (top, pitch, rise) = best
    if score < .12:
        return None

    # Side edges are dotted across each writing band, including bands without ink.
    def edge(start, stop, drifts):
        ys = np.rint(top + rows[:, None] * pitch + np.arange(7, 49)).astype(int)
        best_edge = (-1, None)
        for x, drift in product(range(start, stop), drifts):
            xx = np.rint(x + drift * (ys - top) / (14 * pitch)).astype(int)
            strength = float((ink[ys, xx] + .25 * (ink[ys, xx-1] + ink[ys, xx+1])).mean())
            if strength > best_edge[0]:
                best_edge = (strength, (x, drift))
        return best_edge

    left_score, (left, left_drift) = edge(92, 160, range(-32, 17, 2))
    # The two outside edges of this stock should lean together. Do not fit a
    # diagonal through handwriting when the right-hand ruling is faint.
    right_score, (right, right_drift) = edge(left + 1098, left + 1127,
                                           range(left_drift-8, left_drift+9, 2))
    if left_score < .18 or right_score < .15:
        return None
    # Look for each printed boundary near the fitted lattice. A wider window
    # across neighboring cells gives the dotted horizontal rules more support.
    def refine(guess, score_at, radius):
        guesses = range(round(guess)-radius, round(guess)+radius+1)
        measured = [(score_at(value)-.009*abs(value-guess), value) for value in guesses]
        strength, value = max(measured)
        return value if strength >= .15 else guess

    bands = []
    for i in range(15):
        y = top + i * pitch
        start, end = left + left_drift*i/14, right + right_drift*i/14
        step = (end-start)/20
        xs = start + step*np.arange(21)
        for j, guess in enumerate(xs):
            baseline = y + rise*j/20
            sample_y = round(baseline) + np.arange(7, 49)
            xs[j] = refine(guess, lambda x: ink[sample_y, x].mean(), 8)

        def horizontal_edge(j, offset):
            sample_x = np.arange(round(xs[max(0,j-1)])+3, round(xs[min(20,j+2)])-3)
            slopes = np.rint(rise*(sample_x-(start+step*(j+.5)))/(end-start)).astype(int)
            guess = y + rise*(j+.5)/20 + offset
            return refine(guess, lambda yy: ink[yy+slopes, sample_x].mean(), 7)

        boxes = []
        for j in range(20):
            box = [xs[j], horizontal_edge(j, 0), xs[j+1], horizontal_edge(j, 55)]
            boxes.append([round(v*(w/1335 if k%2==0 else h/1887)) for k,v in enumerate(box)])
        bands.append(dict(box=[boxes[0][0], min(b[1] for b in boxes), boxes[-1][2], max(b[3] for b in boxes)],
                          cell_boxes=boxes, tokens=[None]*20, mapping_status="template"))
    return bands


def rectangular_grid(xs, ys, orientation, row_fill=1.0, column_fill=1.0):
    """Use physical X/Y boundaries and emit bands in reading order."""
    def cell(x, y):
        right = xs[x] + (xs[x + 1] - xs[x]) * column_fill
        bottom = ys[y] + (ys[y + 1] - ys[y]) * row_fill
        return [round(v) for v in (xs[x], ys[y], right, bottom)]

    if orientation == "vertical":
        groups = ([cell(x, y) for y in range(len(ys)-1)] for x in reversed(range(len(xs)-1)))
    else:
        groups = ([cell(x, y) for x in range(len(xs)-1)] for y in range(len(ys)-1))
    return [
        dict(box=[boxes[0][0], boxes[0][1], boxes[-1][2], boxes[-1][3]],
             cell_boxes=boxes, tokens=[None]*len(boxes), mapping_status="template")
        for boxes in groups
    ]


def detect_rectangular(path, bounds=None):
    """Find a clean periodic lattice. Return None for uncertain axes."""
    import numpy as np
    from PIL import Image

    with Image.open(path) as source:
        full = np.asarray(source.convert("L"))
    h,w = full.shape
    l,t,r,b = bounds or (0,0,w,h)
    gray = full[t:b,l:r].astype(np.float32)
    # Test darkness relative to the page background, including dotted rulings.
    ink = gray < min(205, float(np.percentile(gray, 80))-28)

    def axis(profile):
        background = float(np.median(profile))
        threshold = max(.11, background + .085, .40 * float(profile.max()))
        runs = np.split(np.flatnonzero(profile >= threshold),
                        np.where(np.diff(np.flatnonzero(profile >= threshold)) > 1)[0]+1)
        peaks = np.array([int(run[np.argmax(profile[run])]) for run in runs if len(run)])
        best = None
        for start, end in zip(peaks[:-1], peaks[1:]):
            pitch = end-start
            if pitch < 8:
                continue
            chain = [int(start), int(end)]
            while True:
                predicted = start + len(chain)*pitch
                nearby = peaks[(peaks > chain[-1]) & (abs(peaks-predicted) <= max(2, pitch*.11))]
                if not len(nearby):
                    break
                chain.append(int(nearby[np.argmin(abs(nearby-predicted))]))
                pitch = (chain[-1]-chain[0])/(len(chain)-1)
            if len(chain) >= 5 and chain[-1]-chain[0] >= len(profile)*.46:
                if best is None or len(chain) > len(best):
                    best = chain
        if best is None:
            return None
        # Refuse candidates that skipped visible lines inside the lattice.
        outside = [x for x in peaks if best[0]+4 < x < best[-1]-4 and min(abs(x-y) for y in best)>4]
        return None if outside else best

    xs,ys = axis(ink.mean(axis=0)), axis(ink.mean(axis=1))
    if xs is None or ys is None:
        return None
    return [x+l for x in xs], [y+t for y in ys]


def bands_for(page):
    return page["columns" if page["orientation"] == "vertical" else "rows"]


def save_margin_aid(image, folder):
    from PIL import Image, ImageDraw

    depth = max(1, round(image.height * 0.18))
    top = image.crop((0, 0, image.width, depth))
    bottom = image.crop((0, image.height-depth, image.width, image.height))
    for strip in (top, bottom):
        strip.thumbnail((1450, 600))
    sheet = Image.new("RGB", (top.width, top.height+bottom.height+44), "white")
    draw = ImageDraw.Draw(sheet)
    draw.text((5, 4), "TOP / PAGE HEADER", fill="#14395b")
    sheet.paste(top, (0, 20))
    draw.text((5, top.height+24), "BOTTOM / PAGE FOOTER", fill="#14395b")
    sheet.paste(bottom, (0, top.height+44))
    sheet.save(folder / "margins.jpg", quality=94)


def make_reading_aids(work, page):
    from PIL import Image, ImageDraw

    folder = work / f"read-p{page['page_number']:04}"
    folder.mkdir(exist_ok=True)
    with Image.open(work / page["image"]) as source:
        image = source.convert("RGB")
    bands = bands_for(page)
    overlay = image.copy()
    draw = ImageDraw.Draw(overlay)
    for band in bands:
        for box in band["cell_boxes"]:
            draw.rectangle(box, outline="#1577d0", width=max(1, image.width//850))
    overlay.thumbnail((1050, 1450))
    overlay.save(folder / "overlay.jpg", quality=91)
    save_margin_aid(image, folder)
    if page.get("geometry") == "print-lines":
        from print_lines import make_print_aids
        make_print_aids(folder, image, bands, page["orientation"] == "vertical")
        return
    if page["orientation"] == "vertical":
        make_vertical_aids(folder, image, bands)
        return
    for start in range(0, len(bands), 3):
        strips = []
        for index, band in enumerate(bands[start:start+3], start+1):
            boxes = band["cell_boxes"]
            for offset in range(0, len(boxes), 10):
                part = boxes[offset:offset+10]
                l,t,r,b = (min(x[0] for x in part),min(x[1] for x in part),
                           max(x[2] for x in part),max(x[3] for x in part))
                crop = image.crop((max(0,l-3),max(0,t-10),min(image.width,r+3),min(image.height,b+10)))
                scale = min(1.6, 950/crop.width)
                crop = crop.resize((round(crop.width*scale), round(crop.height*scale)), Image.Resampling.LANCZOS)
                strips.append((index, offset, crop, part, max(0,l-3), scale))
        if not strips:
            continue
        contact = Image.new("RGB", (1010, sum(im.height+33 for _,_,im,_,_,_ in strips)+16), "white")
        labels = ImageDraw.Draw(contact)
        y=8
        for index, offset, crop, boxes, left, scale in strips:
            labels.text((12,y),f"L{index:02}  {offset+1:02}-{offset+len(boxes):02}",fill="#14395b")
            contact.paste(crop,(48,y+24))
            for i, (x0,_,x1,_) in enumerate(boxes):
                x=48+((x0+x1)/2-left)*scale
                labels.text((x,y+11),str(offset+1+i),fill="#205483",anchor="mt")
            y+=crop.height+33
        contact.save(folder / f"L{start+1:02}-L{min(start+3,len(bands)):02}.jpg",quality=94)


def make_vertical_aids(folder, image, columns):
    from PIL import Image, ImageDraw

    # Keep glyphs upright and split long columns into 20-slot sheets.
    for start in range(0, len(columns), 4):
        group = columns[start:start+4]
        for offset in range(0, max(len(b["cell_boxes"]) for b in group), 20):
            make_vertical_sheet(folder, image, group, start, offset)


def make_vertical_sheet(folder, image, group, start, first_slot):
    from PIL import Image, ImageDraw
    contact = Image.new("RGB", (760, 1390), "white")
    draw = ImageDraw.Draw(contact)
    for column_index, band in enumerate(group):
        column_number = start + column_index + 1
        x = 740 - 185 * column_index
        for part, offset in enumerate(range(first_slot, min(first_slot+20,len(band["cell_boxes"])), 10)):
            boxes = band["cell_boxes"][offset:offset+10]
            l = max(0, min(box[0] for box in boxes)-4)
            t = max(0, min(box[1] for box in boxes)-5)
            r = min(image.width, max(box[2] for box in boxes)+4)
            b = min(image.height, max(box[3] for box in boxes)+5)
            y = part * 680 + 45
            scale = min(140/(r-l), 630/(b-t))
            crop = image.crop((l,t,r,b))
            crop = crop.resize((round(crop.width*scale), round(crop.height*scale)), Image.Resampling.LANCZOS)
            left = x - crop.width
            contact.paste(crop,(left,y))
            draw.text((left,y-23),f"C{column_number:02}  {offset+1:02}-{offset+len(boxes):02}",fill="#14395b")
            for slot, (_,y0,_,y1) in enumerate(boxes,offset+1):
                draw.text((left-6,y+((y0+y1)/2-t)*scale),f"{slot:02}",fill="#205483",anchor="rm")
    suffix = f"-S{first_slot+1:02}" if max(len(b["cell_boxes"]) for b in group)>20 else ""
    contact.save(folder / f"C{start+1:02}-C{start+len(group):02}{suffix}.jpg",quality=94)

def save_ledger(path, ledger):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def vertical_blank_ink(page, work):
    """Locate strong ink in cells recorded as blank in vertical manuscript grids."""
    if page.get("orientation") != "vertical" or page.get("geometry") == "print-lines":
        return {}
    name = page.get("image")
    if not name or Path(name).name != name:
        return {}
    candidates = {}
    for column, band in enumerate(bands_for(page), 1):
        for slot, (token, box) in enumerate(zip(band.get("tokens", []), band.get("cell_boxes", [])), 1):
            if (isinstance(token, dict) and not token.get("text") and not token.get("blank_checked")
                    and token.get("state") in {"空白版面", "空白段末"}):
                candidates.setdefault(column, []).append((slot, box))
    if not candidates:
        return {}

    from PIL import Image

    with Image.open(work / name) as source:
        image = source.convert("L")
    found = {}
    for column, cells in candidates.items():
        for slot, (l, t, r, b) in cells:
            pad_x, pad_y = round((r-l)*0.16), round((b-t)*0.15)
            crop = image.crop((l+pad_x, t+pad_y, r-pad_x, b-pad_y))
            area = crop.width*crop.height
            if area and sum(crop.histogram()[:125]) >= max(6, 0.06*area):
                found.setdefault(column, []).append(slot)
    return found


def blank_ink_message(page, findings):
    locations = " ".join(f"C{column:02}:" + ",".join(f"{slot:02}" for slot in slots)
                         for column, slots in findings.items())
    return f"PDF 第 {page['page_number']} 页：空格中疑似有原稿笔迹 {locations}"


def reading_status(work, ledger):
    resume = None
    for page in ledger:
        bands = bands_for(page)
        prefix = "C" if page["orientation"] == "vertical" else "L"
        missing = [f"{prefix}{i:02}" for i, band in enumerate(bands, 1) if None in band["tokens"]]
        print(f"PDF {page['page_number']} | {page.get('geometry', 'manual')} | "
              f"{len(bands)} bands | {' '.join(missing) if missing else 'no incomplete bands'}")
        if not bands and not page.get('draft_complete'):
            print('  geometry or page status required')
            if resume is None:
                resume = f"PDF 第 {page['page_number']} 页，先核定版面"
        elif bands and any(b['mapping_status'] != 'checked' for b in bands):
            print('  overlay confirmation required')
            if resume is None:
                resume = f"PDF 第 {page['page_number']} 页，先核对叠框"
        if missing and resume is None:
            resume = f"PDF 第 {page['page_number']} 页 {missing[0]}"
        findings = vertical_blank_ink(page, work)
        if findings:
            print(blank_ink_message(page, findings))
    if resume is not None:
        print(f"续录位置：{resume}")


def build_print_table(bands, anchor, columns):
    """Map physical strips to Word cells using a verified single-line anchor lane."""
    if type(anchor) is not int or type(columns) is not int or not 1 <= anchor <= columns:
        raise ValueError("请指定有效的表格锚点栏与总列数")
    if any(not b.get("print_line") or type(b.get("region")) is not int or
           not 1 <= b["region"] <= columns for b in bands):
        raise ValueError("表格页须逐栏划区域，区域从左至右对应 Word 栏位")
    anchors = [b["box"] for b in bands if b["region"] == anchor]
    if len(anchors) < 2:
        raise ValueError("锚点栏须含表头和至少一条记录，每项各占一个物理行")
    heights = sorted(b-t for _,t,_,b in anchors)
    typical = heights[len(heights)//2]
    tops = [t for _,t,_,_ in anchors]
    if any(b-a < typical*1.35 for a,b in zip(tops,tops[1:])):
        raise ValueError("锚点栏疑似有折行，请改用单行锚点栏或手工填写表格行列")
    from bisect import bisect_right

    breaks = [top-typical*.52 for top in tops[1:]]
    rows = [[[] for _ in range(columns)] for _ in anchors]
    for i, band in enumerate(bands,1):
        row = bisect_right(breaks, band["box"][1])
        rows[row][band["region"]-1].append(i)
    widths = []
    for column in range(1,columns+1):
        boxes = [b["box"] for b in bands if b["region"] == column]
        widths.append(max(b[2] for b in boxes)-min(b[0] for b in boxes) if boxes else typical*2)
    return {"rows":rows,"widths":widths}


def validate_print_table(table, bands):
    from math import isfinite

    widths, rows = table["widths"], table["rows"]
    if not isinstance(widths,list) or not widths or any(type(w) not in (int,float) or not isfinite(w) or w <= 0 for w in widths):
        raise ValueError("印刷表格须提供有效栏宽")
    if not isinstance(rows,list) or not rows or any(not isinstance(row,list) or len(row) != len(widths) or
            any(not isinstance(cell,list) for cell in row) for row in rows):
        raise ValueError("印刷表格每行须包含全部栏位，空栏使用 []")
    ids = [i for row in rows for cell in row for i in cell]
    if (any(type(i) is not int for i in ids) or sorted(ids) != list(range(1,len(bands)+1)) or
            any(not band.get("print_line") for band in bands)):
        raise ValueError("每条印刷裁图须恰好归入一个表格单元格")


def compact_tokens(content, band):
    """Expand a confirmed span. Internal blanks and special cells stay explicit."""
    import re

    if not isinstance(content, dict) or "text" not in content:
        return content["tokens"] if isinstance(content, dict) else content
    if band.get("print_line") or "tokens" in content:
        raise ValueError("起止格写法仅用于方格手稿，每行使用一种录入格式")
    start, end, text = content["start"], content["end"], content["text"]
    count = len(band["cell_boxes"])
    if (type(start) is not int or type(end) is not int or not 1 <= start <= end <= count or
            not isinstance(text, str) or re.search(r"\s", text)):
        raise ValueError("起止格必须在原稿格内，文字不得夹带空白字符，内部空格用 _")
    if len(text) != end-start+1:
        raise ValueError(f"第 {start}–{end} 格需要 {end-start+1} 个字位，实际 {len(text)} 个")
    tokens = ["_"]*(start-1) + list(text) + ["~"]*(count-end)
    overrides = content.get("overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError("overrides 须以格号为键")
    for key, token in overrides.items():
        if not re.fullmatch(r"[1-9][0-9]*", key) or not start <= int(key) <= end:
            raise ValueError(f"覆写格号 {key} 超出起止格")
        tokens[int(key)-1] = token
    return tokens


def apply_reading(args, ledger, read_json):
    batch = read_json(args.batch)
    origin = batch.get("draft_origin", "fresh")
    if origin not in {"fresh", "reused"}:
        raise ValueError("draft_origin 须为 fresh 或 reused")
    page = next((p for p in ledger if p["page_number"] == batch["page"]), None)
    if page is None:
        raise ValueError("批次页号不在台账中")
    bands = bands_for(page)
    if not bands:
        raise ValueError("此页须先建立格框")
    if batch.get("geometry_checked") is True:
        for band in bands:
            band["mapping_status"] = "checked"
    if not isinstance(batch.get("bands"), dict):
        raise ValueError("bands 应是以行号为键的对象")
    if not batch["bands"] and batch.get("geometry_checked") is not True:
        raise ValueError("批次没有行数据或格框确认")
    for label, content in batch["bands"].items():
        prefix = "C" if page["orientation"] == "vertical" else "L"
        if not label.startswith(prefix) or not label[1:].isascii() or not label[1:].isdigit():
            raise ValueError(f"行列编号应使用 {prefix}01 等格式：{label}")
        index = int(label[1:]) - 1
        if not 0 <= index < len(bands):
            raise ValueError(f"行号超界：{label}")
        band = bands[index]
        try:
            tokens = compact_tokens(content, band)
        except (ValueError, KeyError) as error:
            raise ValueError(f"{label}：{error}") from error
        if isinstance(tokens, str) and band.get("print_line") and not band.get("print_glyphs"):
            tokens = [tokens]
        elif isinstance(tokens, str):
            tokens = tokens.split("|")
        if not isinstance(tokens, list) or len(tokens) != len(band["cell_boxes"]):
            raise ValueError(f"{label} 需要 {len(band['cell_boxes'])} 个格位")
        normalized = []
        for token in tokens:
            if token == "_" or token == "~":
                normalized.append({"text":"", "state":"空白段末" if token=="~" else "空白版面"})
            elif (isinstance(token,str) and token.strip() and token==token.strip() and
                  not any(c in token for c in "\t\r\n")):
                normalized.append(token)
            elif (isinstance(token,dict) and isinstance(token.get("text"),str) and
                  token["text"].strip() and not any(c in token["text"] for c in "\t\r\n")):
                normalized.append(token)
            else:
                raise ValueError(f"{label} 有未读或无效格；空白用 _ 或 ~，疑字用 ○")
        if isinstance(content, dict) and "verified_blank_slots" in content:
            blanks = content["verified_blank_slots"]
            if not isinstance(blanks, list) or any(type(slot) is not int or not 1 <= slot <= len(normalized)
                                                    or not isinstance(normalized[slot-1], dict)
                                                    or normalized[slot-1]["text"] for slot in blanks):
                raise ValueError(f"{label}：verified_blank_slots 只能填写看图确认的空格编号")
            for slot in blanks:
                normalized[slot-1]["blank_checked"] = True
        if any(token is not None for token in band["tokens"]) and normalized != band["tokens"] and not args.replace:
            raise ValueError(f"{label} 已有首录；复核修订时使用 --replace")
        band["tokens"] = normalized
        if origin == "reused":
            band["draft_origin"] = "reused"
        else:
            band.pop("draft_origin", None)
        if isinstance(content,dict):
            if content.get("paragraph_start") is True:
                band["paragraph_start"] = True
            if content.get("role") in {"body","title","display_title","note"}:
                band["role"] = content["role"]
            if "table_columns" in content:
                widths = content["table_columns"]
                if not isinstance(widths, list) or not widths or any(type(n) is not int or n < 1 for n in widths) or sum(widths) != len(tokens):
                    raise ValueError(f"{label}：表格各列占用格数之和须等于格框数")
                band["table_columns"] = widths
            if "table_start" in content:
                band["table_start"] = content["table_start"] is True
    for key in ("source_page_display", "handwritten_page"):
        if key in batch:
            page[key] = str(batch[key])
    for key, valid in (("source_page_side", {"left", "right"}),
                       ("handwritten_page_side", {"left", "right"}),
                       ("handwritten_page_position", {"top", "bottom"})):
        if key in batch:
            if batch[key] not in valid:
                raise ValueError(f"{key} 的有效值为 {', '.join(sorted(valid))}")
            page[key] = batch[key]
    if "print_table" in batch:
        table = batch["print_table"]
        if page["orientation"] != "horizontal" or page.get("geometry") != "print-lines":
            raise ValueError("印刷表格映射用于逐栏切分的横排印刷页")
        page["print_table"] = (build_print_table(bands, table["anchor_region"], table["columns"])
                               if "anchor_region" in table else table)
        validate_print_table(page["print_table"], bands)
    page["draft_complete"] = all(band["mapping_status"] == "checked" and None not in band["tokens"]
                                 for band in bands)
    save_ledger(args.ledger, ledger)
    reading_status(args.ledger.parent, [page])
