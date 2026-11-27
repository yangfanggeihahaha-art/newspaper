"""Locate physical print lines inside reading regions."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def ink_mask(image):
    gray = np.asarray(image.convert("L"))
    return gray < min(195, np.percentile(gray, 85) - 36)


def runs(active):
    edges = np.flatnonzero(np.diff(np.r_[False, active, False]))
    return zip(edges[::2], edges[1::2])


def deskew(image):
    sample = image.copy()
    sample.thumbnail((1200, 1200))
    def score(angle):
        rotated = sample.rotate(angle, resample=Image.Resampling.BILINEAR, fillcolor="white")
        mask = ink_mask(rotated)
        profiles = [part.sum(axis=1) for part in np.array_split(mask, 4, axis=1)]
        return sum(float((p*p).sum()) for p in profiles)

    baseline = score(0)
    angle = max(np.arange(-2, 2.01, .25), key=score)
    if abs(angle) < .25 or score(angle) < baseline * 1.035:
        return image, 0
    return image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor="white"), float(angle)


def row_intervals(mask):
    # Require several ink pixels and reject isolated specks. A valley between
    # two comparable peaks can split touching lines without a white scanline.
    profile = mask.sum(axis=1)
    smoothed = np.convolve(profile, [.2, .6, .2], mode="same")[:len(profile)]
    active = smoothed >= max(2, min(5, mask.shape[1] * .006))
    groups = [(a, b) for a, b in runs(active) if b-a >= 4 and profile[a:b].sum() >= 13]
    heights = [b-a for a,b in groups]
    typical = float(np.median(heights)) if heights else 0
    for top, bottom in groups:
        if typical and bottom-top >= 1.6*typical:
            margin = max(4, round(typical*.55))
            if bottom-top > margin*2:
                cut = top + margin + int(np.argmin(smoothed[top+margin:bottom-margin]))
                peak = min(smoothed[top:cut].max(), smoothed[cut:bottom].max())
                if peak and smoothed[cut] < peak*.45:
                    yield top, cut
                    yield cut, bottom
                    continue
        yield top, bottom


def auto_regions(mask, area):
    left, top, right, bottom = area
    block = mask[top:bottom, left:right]
    if not block.any():
        return [area]
    # Only consider a broad, persistent gutter with substantial text on both
    # sides. Table lanes and irregular page blocks can be specified explicitly.
    width = right-left
    candidates = []
    for a,b in runs(block.mean(axis=0) < .009):
        if b-a < max(16,width*.022) or a < width*.20 or b > width*.80:
            continue
        before, after = block[:, :a], block[:, b:]
        if min(before.sum(),after.sum()) < block.sum()*.22:
            continue
        cross = block[:, max(0,a-12):min(width,b+12)].any(axis=1).mean()
        if cross < .35 and len(list(row_intervals(before))) >= 3 and len(list(row_intervals(after))) >= 3:
            candidates.append((b-a,a,b))
    if not candidates:
        return [area]
    _,a,b = max(candidates)
    mid = left + int((a+b)//2)
    return [(left,top,mid,bottom),(mid,top,right,bottom)]


def locate_print_lines(path, area, regions=None, vertical=False, rectify=True, skip_rules=False):
    with Image.open(path) as source:
        image = source.convert("RGB")
    if rectify:
        image, angle = deskew(image)
        if angle:
            image.save(path, format="PNG")
    mask = ink_mask(image.filter(ImageFilter.MedianFilter(3)))
    if regions is None:
        regions = [area] if vertical else auto_regions(mask, area)
    bands = []
    for region, (l,t,r,b) in enumerate(regions, 1):
        local = mask[t:b,l:r]
        intervals = list(row_intervals(local.T if vertical else local))
        for a,z in reversed(intervals) if vertical else intervals:
            ink = local[:,a:z].any(axis=1) if vertical else local[a:z].any(axis=0)
            span = np.flatnonzero(ink)
            if not len(span):
                continue
            low,high = int(span[0]),int(span[-1])+1
            if skip_rules and not vertical and high-low > (r-l)*.3 and z-a <= (high-low)*.015:
                if (local[a:z,low:high].mean(axis=1) > .75).any():
                    continue
            box = [l+int(a), max(t,t+low-2), l+int(z), min(b,t+high+2)] if vertical else [
                max(l,l+low-2),t+int(a),min(r,l+high+2),t+int(z)]
            bands.append(dict(box=box, cell_boxes=[box.copy()], tokens=[None],
                              mapping_status="template", print_line=True, region=region))
    return bands


def align_pdf_glyphs(page, bands, size, regions=None, *, audit=False, take_page_number=False):
    """Refine image strips with an unambiguous horizontal text-layer match."""
    from math import ceil, floor
    import pymupdf

    import re

    if page.rotation:
        return None, [{"text":"","box":[0,0,*size]}] if audit else []
    sx, sy = size[0] / page.rect.width, size[1] / page.rect.height
    candidates = [[] for _ in bands]
    unmatched = []
    footer = []
    for block in page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
        for line in block.get("lines", []):
            if (line["dir"][0] < .999 or abs(line["dir"][1]) > .025) and not audit:
                continue
            chars = [char for span in line["spans"] for char in span["chars"]]
            chars = [c for c in chars if c["bbox"][2] > c["bbox"][0]]
            content = "".join(c["c"] for c in chars).strip()
            if not content:
                continue
            x0,y0,x1,y1 = line["bbox"]
            cy = (y0+y1)*sy/2
            if line["dir"][0] < .999 or abs(line["dir"][1]) > .025:
                if regions is None or any(t <= cy <= b and l < x1*sx and r > x0*sx for l,t,r,b in regions):
                    unmatched.append(dict(text=content,box=[max(0,floor(x0*sx)),max(0,floor(y0*sy)),
                                     min(size[0],ceil(x1*sx)),min(size[1],ceil(y1*sy))]))
                continue
            if (take_page_number and y0 > page.rect.height*.90 and
                    re.fullmatch(r"[· .—–-]*[0-9]{1,5}[· .—–-]*", content)):
                footer.append((list(line["bbox"]), content))
                continue
            covered = set()
            for band, matches in zip(bands, candidates):
                left, top, right, bottom = band["box"]
                if not top <= (line["bbox"][1]+line["bbox"][3])*sy/2 <= bottom:
                    continue
                indices = [i for i,c in enumerate(chars) if c["bbox"][2]*sx > left and c["bbox"][0]*sx < right]
                portion = [chars[i] for i in indices]
                if any(c["c"].strip() for c in portion):
                    matches.append(portion)
                    covered.update(indices)
            if audit:
                missing = [c for i,c in enumerate(chars) if i not in covered and c["c"].strip() and
                           (regions is None or any(t <= cy <= b and l < c["bbox"][2]*sx and r > c["bbox"][0]*sx
                                                   for l,t,r,b in regions))]
                if missing:
                    # Report the full PDF line so a boundary error can be corrected in context.
                    unmatched.append(dict(text=content, box=[max(0,floor(x0*sx)),max(0,floor(y0*sy)),
                          min(size[0],ceil(x1*sx)),min(size[1],ceil(y1*sy))]))

    for band, matches in zip(bands, candidates):
        if len(matches) != 1:
            continue
        tokens, boxes, spaces = [], [], []
        l,t,r,b = band["box"]
        letters = [c for c in matches[0] if c["c"].strip()]
        l = max(0, min(l, floor(min(c["bbox"][0] for c in letters)*sx)))
        r = min(size[0], max(r, ceil(max(c["bbox"][2] for c in letters)*sx)))
        for char in matches[0]:
            value = char["c"]
            if value.isspace():
                if tokens:
                    spaces.append(len(tokens))
                continue
            if len(value) != 1 or value in {"\ufffd", "\x00"}:
                break
            x0, _, x1, _ = char["bbox"]
            left, right = max(l, floor(x0*sx)), min(r, ceil(x1*sx))
            if left >= right or boxes and left+right <= boxes[-1][0]+boxes[-1][2]:
                break
            if boxes and left < boxes[-1][2]:
                split = (left+boxes[-1][2])//2
                if split <= boxes[-1][0] or split >= right:
                    break
                boxes[-1][2] = left = split
            boxes.append([left,t,right,b])
            tokens.append(value)
        else:
            if tokens and len(tokens) <= 300:
                band.update(box=[l,t,r,b], cell_boxes=boxes, tokens=tokens, print_glyphs=True,
                            space_after=[i for i in spaces if i < len(tokens)])
    return footer[0] if len(footer) == 1 else None, unmatched


def make_print_aids(folder, image, bands, vertical=False):
    font_color = "#154879"
    for start in range(0,len(bands),12):
        prefix = "C" if vertical else "L"
        group = bands[start:start+12]
        crops = []
        for band in group:
            crop = image.crop(band["box"])
            crop.thumbnail((1300,900))
            crops.append(crop)
        sheet = Image.new("RGB",(max(c.width for c in crops)+64,
                                 sum(c.height+13 for c in crops)+10),"white")
        draw = ImageDraw.Draw(sheet)
        y = 5
        for i,crop in enumerate(crops,start+1):
            draw.text((7,y+3),f"{prefix}{i:02}",fill=font_color)
            sheet.paste(crop,(58,y))
            y += crop.height+13
        sheet.save(folder/f"{prefix}{start+1:02}-{prefix}{start+len(group):02}.jpg",quality=95)
