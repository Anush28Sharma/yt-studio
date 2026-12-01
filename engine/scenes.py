"""Scene renderer: turns a scene spec from visuals.json into animated frames.

Each scene is a background plus a list of elements. Every element is pre-drawn once on a
transparent layer and revealed at its own time with a short ease-in animation. Frames are
only rendered while something is animating; the rest of the scene is a held still, which
keeps a 10-minute render fast on a small machine.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FPS = 30
ANIM = 0.45  # seconds per reveal

# Brand palette
BG_TOP = (10, 14, 28)
BG_BOT = (20, 27, 54)
CARD = (27, 35, 66)
CARD_LINE = (55, 68, 118)
TEXT = (242, 245, 255)
MUTED = (150, 161, 194)
ACCENT = (198, 244, 50)      # lime: the "good" outcome
ACCENT2 = (96, 205, 255)     # cyan: neutral highlight
WARN = (255, 110, 110)       # coral: the problem
DARK = (10, 14, 28)

FONT_DIR = "/usr/share/fonts/opentype/inter/"
_WEIGHTS = {"black": "Inter-Black.otf", "xbold": "Inter-ExtraBold.otf", "bold": "Inter-Bold.otf",
            "semi": "Inter-SemiBold.otf", "med": "Inter-Medium.otf", "reg": "Inter-Regular.otf"}
_font_cache: dict = {}


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    key = (weight, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(FONT_DIR + _WEIGHTS[weight], size)
    return _font_cache[key]


TONES = {"accent": ACCENT, "warn": WARN, "info": ACCENT2, "muted": MUTED, None: TEXT}


# ---------------------------------------------------------------- text helpers

def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: float, balance: bool = True) -> list[str]:
    """Greedy wrap, then narrow the width as far as possible without adding a line,
    so multi-line headlines come out even instead of leaving one word alone."""
    lines = _greedy(text, f, max_w)
    if balance and len(lines) > 1:
        lo, hi = max_w * 0.45, max_w
        for _ in range(12):
            mid = (lo + hi) / 2
            trial = _greedy(text, f, mid)
            if len(trial) <= len(lines):
                lines, hi = trial, mid
            else:
                lo = mid
    return lines


def _greedy(text: str, f: ImageFont.FreeTypeFont, max_w: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if f.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def text_block(lines: list[str], f, line_gap: float = 1.18) -> tuple[int, int]:
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * line_gap)
    width = max((int(f.getlength(l)) for l in lines), default=0)
    return width, lh * len(lines)


def draw_lines(d: ImageDraw.ImageDraw, lines, f, x, y, fill, align="left", box_w=None, line_gap=1.18):
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * line_gap)
    for i, line in enumerate(lines):
        lx = x
        if align == "center":
            lx = x + (box_w - f.getlength(line)) / 2
        d.text((lx, y + i * lh), line, font=f, fill=fill)
    return y + lh * len(lines)


def fit_font(text: str, weight: str, start: int, min_size: int, max_w: int, max_lines: int):
    size = start
    while size > min_size:
        f = font(weight, size)
        if len(wrap(text, f, max_w)) <= max_lines:
            return f
        size -= 4
    return font(weight, min_size)


# ---------------------------------------------------------------- elements

@dataclass
class Element:
    layer: Image.Image          # RGBA, cropped to content
    x: int
    y: int
    t: float = 0.0              # reveal time, seconds from scene start
    anim: str = "rise"          # rise | fade | pop | wipe


def layer_from_draw(w: int, h: int, fn) -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fn(ImageDraw.Draw(img), img)
    return img


def crop_el(img: Image.Image, x0: int = 0, y0: int = 0, t: float = 0, anim="rise") -> Element:
    bbox = img.getbbox() or (0, 0, 1, 1)
    return Element(img.crop(bbox), x0 + bbox[0], y0 + bbox[1], t, anim)


def card_layer(w, h, fill=CARD, outline=CARD_LINE, radius=26, width=3):
    return layer_from_draw(w, h, lambda d, _: d.rounded_rectangle(
        (0, 0, w - 1, h - 1), radius=radius, fill=fill, outline=outline, width=width))


def arrow_layer(x0, y0, x1, y1, color=MUTED, width=6, head=22):
    """Full-frame layer with an arrow from (x0,y0) to (x1,y1)."""
    def fn(d, _):
        ang = math.atan2(y1 - y0, x1 - x0)
        bx, by = x1 - head * math.cos(ang), y1 - head * math.sin(ang)
        d.line((x0, y0, bx, by), fill=color, width=width)
        left = (x1 - head * math.cos(ang - 0.45), y1 - head * math.sin(ang - 0.45))
        right = (x1 - head * math.cos(ang + 0.45), y1 - head * math.sin(ang + 0.45))
        d.polygon([(x1, y1), left, right], fill=color)
    return layer_from_draw(W, H, fn)


# ---------------------------------------------------------------- background

_bg_cache = None


def background() -> Image.Image:
    global _bg_cache
    if _bg_cache is None:
        img = Image.new("RGBA", (W, H))
        px = img.load()
        for y in range(H):
            k = y / (H - 1)
            c = tuple(int(BG_TOP[i] * (1 - k) + BG_BOT[i] * k) for i in range(3)) + (255,)
            for x in range(W):
                px[x, y] = c
        d = ImageDraw.Draw(img)
        for gy in range(30, H, 60):          # faint dot grid
            for gx in range(30, W, 60):
                d.ellipse((gx - 1.5, gy - 1.5, gx + 1.5, gy + 1.5), fill=(255, 255, 255, 14))
        _bg_cache = img
    return _bg_cache.copy()


def heading(text: str, y: int = 120, t: float = 0.0) -> Element:
    f = font("semi", 46)
    lines = wrap(text, f, 1500)
    img = layer_from_draw(W, 260, lambda d, _: draw_lines(d, lines, f, 0, 0, MUTED, "center", W))
    return crop_el(img, 0, y, t, "fade")


# ---------------------------------------------------------------- scene builders
# Every builder returns a list of Elements. "at" lists hold reveal times already
# resolved to seconds (render.py turns anchor phrases into times).

def scene_title(s, times):
    els = []
    kicker = s.get("kicker")
    title_f = fit_font(s["title"], "black", 104, 64, 1500, 2)
    title_lines = wrap(s["title"], title_f, 1500)
    _, th = text_block(title_lines, title_f)
    top = 540 - th // 2 + (40 if kicker else 0)
    if kicker:
        kf = font("black", 56)
        kw = int(kf.getlength(kicker)) + 64
        def kfn(d, _):
            d.rounded_rectangle((0, 0, kw, 92), radius=46, fill=ACCENT)
            d.text((32, 12), kicker, font=kf, fill=DARK)
        els.append(Element(layer_from_draw(kw + 1, 93, kfn), (W - kw) // 2, top - 140, 0.0, "pop"))
    img = layer_from_draw(W, th + 40, lambda d, _: draw_lines(d, title_lines, title_f, 0, 0, TEXT, "center", W))
    els.append(crop_el(img, 0, top, 0.15))
    if s.get("sub"):
        sf = font("med", 44)
        sl = wrap(s["sub"], sf, 1400)
        img = layer_from_draw(W, 200, lambda d, _: draw_lines(d, sl, sf, 0, 0, MUTED, "center", W))
        els.append(crop_el(img, 0, top + th + 40, times[0] if times else 0.5, "fade"))
    return els


def scene_statement(s, times):
    els = []
    color = TONES.get(s.get("tone"), TEXT)
    f = fit_font(s["text"], "black", 92, 56, 1560, 3)
    lines = wrap(s["text"], f, 1560)
    _, th = text_block(lines, f)
    sub_h = 0
    if s.get("sub"):
        sf = font("med", 46)
        sl = wrap(s["sub"], sf, 1400)
        sub_h = text_block(sl, sf)[1] + 40
    top = 520 - (th + sub_h) // 2
    img = layer_from_draw(W, th + 40, lambda d, _: draw_lines(d, lines, f, 0, 0, color, "center", W))
    els.append(crop_el(img, 0, top, 0.0))
    if s.get("sub"):
        img = layer_from_draw(W, sub_h + 40, lambda d, _: draw_lines(d, sl, sf, 0, 0, MUTED, "center", W))
        els.append(crop_el(img, 0, top + th + 40, times[0] if times else 0.7, "fade"))
    return els


def scene_cards(s, times):
    items = s["items"]
    els = [heading(s["title"])] if s.get("title") else []
    n = len(items)
    cols = n if n <= 4 else 3
    rows = math.ceil(n / cols)
    margin, gap = 150, 50
    cw = (W - 2 * margin - (cols - 1) * gap) // cols
    ch = 300 if rows == 1 else 250
    total_h = rows * ch + (rows - 1) * gap
    top = 560 - total_h // 2 + (30 if s.get("title") else 0)
    for i, it in enumerate(items):
        r, c = divmod(i, cols)
        x = margin + c * (cw + gap)
        y = top + r * (ch + gap)
        t = times[i] if i < len(times) else 0.3 + i * 0.6
        if it.get("style") == "stamp":
            els.append(stamp_element(it["text"], x + cw // 2, y + ch // 2, t))
            continue
        tone = TONES.get(it.get("tone"), ACCENT2)
        outline = WARN if it.get("tone") == "warn" else (ACCENT if it.get("tone") == "accent" else CARD_LINE)
        tf = fit_font(it["text"], "bold", 48, 32, cw - 70, 3)
        tl = wrap(it["text"], tf, cw - 70)
        def fn(d, img, it=it, tl=tl, tf=tf, tone=tone, outline=outline):
            d.rounded_rectangle((0, 0, cw - 1, ch - 1), radius=26, fill=CARD, outline=outline, width=3)
            yy = 38
            if it.get("tag"):
                d.text((36, yy), it["tag"].upper(), font=font("bold", 26), fill=tone)
                yy += 56
            draw_lines(d, tl, tf, 36, yy, TEXT)
        els.append(Element(layer_from_draw(cw, ch, fn), x, y, t, "rise"))
    if s.get("footer"):
        els.append(footer_element(s["footer"], s.get("footer_tone", "warn"), times[n] if len(times) > n else None))
    return els


def stamp_element(text, cx, cy, t):
    f = font("black", 64)
    tw = int(f.getlength(text))
    w, h = tw + 80, 130
    img = layer_from_draw(w, h, lambda d, _: (
        d.rounded_rectangle((4, 4, w - 5, h - 5), radius=14, outline=WARN, width=9),
        d.text((40, 24), text, font=f, fill=WARN)))
    img = img.rotate(9, expand=True, resample=Image.BICUBIC)
    return Element(img, cx - img.width // 2, cy - img.height // 2, t, "pop")


def footer_element(text, tone, t):
    f = font("bold", 50)
    color = TONES.get(tone, ACCENT)
    img = layer_from_draw(W, 120, lambda d, _: draw_lines(d, [text], f, 0, 0, color, "center", W))
    return crop_el(img, 0, 860, t if t is not None else 1.5, "fade")


def scene_flow(s, times):
    """Boxes left to right with arrows. A step may be a list = parallel outputs."""
    steps = s["steps"]
    els = [heading(s["title"])] if s.get("title") else []
    n = len(steps)
    margin = 110
    arrow_gap = 100 if n <= 4 else 80
    cw = (W - 2 * margin - (n - 1) * arrow_gap) // n
    fsize = 44 if n <= 3 else (38 if n == 4 else 32)
    cy = 540 if s.get("title") else 520
    prev_anchors: list[tuple[int, int]] = []
    ti = 0
    for i, step in enumerate(steps):
        group = step if isinstance(step, list) else [step]
        x = margin + i * (cw + arrow_gap)
        k = len(group)
        bh = 200 if k == 1 else (150 if k == 2 else 112)
        vgap = 40 if k <= 2 else 26
        gh = k * bh + (k - 1) * vgap
        y0 = cy - gh // 2
        anchors_here = []
        for j, item in enumerate(group):
            label = item["label"] if isinstance(item, dict) else item
            tag = item.get("tag") if isinstance(item, dict) else None
            if i == 0 and tag is None and s.get("trigger_tag", True):
                tag = "Trigger"
            hi = (i == n - 1)
            t = times[ti] if ti < len(times) else 0.4 + ti * 0.9
            ti += 1
            y = y0 + j * (bh + vgap)
            f = fit_font(label, "bold", fsize, 26, cw - 50, 3 if k == 1 else 2)
            lines = wrap(label, f, cw - 50)
            def fn(d, img, lines=lines, f=f, tag=tag, hi=hi, bh=bh):
                d.rounded_rectangle((0, 0, cw - 1, bh - 1), radius=24, fill=CARD,
                                    outline=ACCENT if hi else CARD_LINE, width=4 if hi else 3)
                tw, th = text_block(lines, f)
                ty = (bh - th) // 2 + (12 if tag else 0)
                if tag:
                    tf = font("bold", 22)
                    d.text(((cw - tf.getlength(tag.upper())) / 2, ty - 40), tag.upper(), font=tf, fill=ACCENT2)
                draw_lines(d, lines, f, 0, ty, TEXT, "center", cw)
            for (ax, ay) in prev_anchors:
                els.append(crop_el(arrow_layer(ax + 14, ay, x - 16, y + bh // 2), 0, 0, max(0, t - 0.15), "fade"))
            els.append(Element(layer_from_draw(cw, bh, fn), x, y, t, "rise"))
            anchors_here.append((x + cw, y + bh // 2))
        prev_anchors = anchors_here
    if s.get("badge"):
        bf = font("black", 46)
        bw = int(bf.getlength(s["badge"])) + 70
        bt = times[ti] if ti < len(times) else (els[-1].t + 0.5)
        def bfn(d, _):
            d.rounded_rectangle((0, 0, bw, 84), radius=42, fill=ACCENT)
            d.text((35, 12), s["badge"], font=bf, fill=DARK)
        els.append(Element(layer_from_draw(bw + 1, 85, bfn), W - margin - bw, 820, bt, "pop"))
    if s.get("footer"):
        els.append(footer_element(s["footer"], s.get("footer_tone", "warn"), times[ti] if ti < len(times) else None))
    return els


def scene_timeline(s, times):
    pts = s["points"]
    els = [heading(s["title"])] if s.get("title") else []
    n = len(pts)
    x0, x1, ly = 200, W - 200, 560
    base = layer_from_draw(W, H, lambda d, _: d.line((x0, ly, x1, ly), fill=CARD_LINE, width=6))
    els.append(crop_el(base, 0, 0, 0.0, "fade"))
    span = (x1 - x0) / (n - 1) if n > 1 else 0
    lw = int(min(2 * span - 40, 520)) if n > 1 else 600
    for i, p in enumerate(pts):
        px = int(x0 + i * span) if n > 1 else W // 2
        above = (i % 2 == 0)
        label = p["label"] if isinstance(p, dict) else p
        sub = p.get("sub") if isinstance(p, dict) else None
        tone = TONES.get(p.get("tone"), ACCENT) if isinstance(p, dict) and p.get("tone") else ACCENT
        lf = fit_font(label, "bold", 40, 28, lw, 2)
        ll = wrap(label, lf, lw)
        sf = font("med", 30)
        sl = wrap(sub, sf, lw) if sub else []
        def fn(d, img, px=px, above=above, ll=ll, lf=lf, sl=sl, sf=sf, tone=tone):
            d.ellipse((px - 22, ly - 22, px + 22, ly + 22), fill=tone)
            d.ellipse((px - 9, ly - 9, px + 9, ly + 9), fill=DARK)
            _, lh = text_block(ll, lf)
            _, sh = text_block(sl, sf) if sl else (0, 0)
            block = lh + (sh + 8 if sl else 0)
            ty = ly - 50 - block if above else ly + 50
            d.line((px, ly - 22 if above else ly + 22, px, ty + block + 4 if above else ty - 4), fill=CARD_LINE, width=3)
            y = draw_lines(d, ll, lf, px - lw // 2, ty, TEXT, "center", lw)
            if sl:
                draw_lines(d, sl, sf, px - lw // 2, y + 8, MUTED, "center", lw)
        t = times[i] if i < len(times) else 0.4 + i * 0.9
        els.append(crop_el(layer_from_draw(W, H, fn), 0, 0, t, "pop"))
    return els


def scene_chat(s, times):
    msgs = s["messages"]
    els = [heading(s["title"])] if s.get("title") else []
    f = font("semi", 42)
    y = 230 if s.get("title") else 170
    for i, m in enumerate(msgs):
        mine = m.get("from") == "me"
        lines = wrap(m["text"], f, 820)
        tw, th = text_block(lines, f)
        bw, bh = tw + 70, th + 46
        fill = (38, 78, 112) if mine else CARD
        def fn(d, img, lines=lines, bw=bw, bh=bh, fill=fill):
            d.rounded_rectangle((0, 0, bw - 1, bh - 1), radius=30, fill=fill, outline=CARD_LINE, width=2)
            draw_lines(d, lines, f, 35, 20, TEXT)
        x = W - 260 - bw if mine else 260
        t = times[i] if i < len(times) else 0.3 + i * 0.8
        els.append(Element(layer_from_draw(bw, bh, fn), x, y, t, "rise"))
        y += bh + 34
    if s.get("footer"):
        els.append(footer_element(s["footer"], s.get("footer_tone", "warn"), times[len(msgs)] if len(times) > len(msgs) else None))
    return els


def scene_split(s, times):
    parts = s["parts"]
    els = [heading(s["title"])] if s.get("title") else []
    bx, bw, by, bh = 260, W - 520, 470, 130
    x = bx
    total = sum(p["value"] for p in parts)
    for i, p in enumerate(parts):
        w = int(bw * p["value"] / total)
        color = ACCENT if p.get("accent") else ACCENT2
        lf, vf = font("bold", 40), font("black", 72)
        def fn(d, img, w=w, color=color, p=p, lf=lf, vf=vf):
            d.rounded_rectangle((0, 0, w - 8, bh), radius=20, fill=color)
            v = f"{p['value']}%"
            d.text(((w - 8 - vf.getlength(v)) / 2, 22), v, font=vf, fill=DARK)
            lines = wrap(p["label"], lf, max(w - 20, 200))
            draw_lines(d, lines, lf, 0, bh + 34, TEXT, "center", w - 8)
        t = times[i] if i < len(times) else 0.3 + i * 1.2
        els.append(Element(layer_from_draw(max(w, 220), bh + 200, fn), x, by, t, "wipe"))
        x += w
    return els


def scene_checklist(s, times):
    items = s["items"]
    checks = s.get("checks", True)
    els = [heading(s["title"])] if s.get("title") else []
    f = fit_font(max(items, key=len), "bold", 54, 36, 1200, 1)
    row = 108 if len(items) <= 5 else 88
    top = 560 - (len(items) * row) // 2 + (30 if s.get("title") else 0)
    left = 480
    for i, it in enumerate(items):
        y = top + i * row
        def fn(d, img, it=it):
            if checks:
                d.rounded_rectangle((0, 8, 64, 72), radius=14, fill=ACCENT)
                d.line((14, 42, 28, 56, 52, 24), fill=DARK, width=9, joint="curve")
            else:
                d.rounded_rectangle((0, 8, 64, 72), radius=14, outline=WARN, width=5)
            d.text((100, 6), it, font=f, fill=TEXT if checks else MUTED)
        t = times[i] if i < len(times) else 0.3 + i * 0.8
        els.append(Element(layer_from_draw(1400, 90, fn), left, y, t, "rise"))
    return els


BUILDERS = {"title": scene_title, "statement": scene_statement, "cards": scene_cards,
            "flow": scene_flow, "timeline": scene_timeline, "chat": scene_chat,
            "split": scene_split, "checklist": scene_checklist}


# ---------------------------------------------------------------- animation

def ease(p: float) -> float:
    return 1 - (1 - p) ** 3


def compose(elements: list[Element], now: float) -> Image.Image:
    frame = background()
    for el in elements:
        if now < el.t:
            continue
        p = min(1.0, (now - el.t) / ANIM)
        e = ease(p)
        if p >= 1.0:
            frame.alpha_composite(el.layer, (el.x, el.y))
            continue
        layer, x, y = el.layer, el.x, el.y
        if el.anim == "pop":
            sc = 0.8 + 0.2 * e
            nw, nh = max(1, int(layer.width * sc)), max(1, int(layer.height * sc))
            layer = layer.resize((nw, nh), Image.BICUBIC)
            x += (el.layer.width - nw) // 2
            y += (el.layer.height - nh) // 2
        elif el.anim == "rise":
            y += int((1 - e) * 36)
        elif el.anim == "wipe":
            cw = max(1, int(layer.width * e))
            layer = layer.crop((0, 0, cw, layer.height))
        a = layer.getchannel("A").point(lambda v, e=e: int(v * e))
        layer = layer.copy()
        layer.putalpha(a)
        frame.alpha_composite(layer, (x, max(0, y)))
    return frame


def render_scene(spec: dict, times: list[float], duration: float, out_dir: str, prefix: str):
    """Write frames for one scene; return [(png_path, seconds), ...] covering `duration`."""
    elements = BUILDERS[spec["type"]](spec, times)
    for el in elements:  # never reveal after the scene ends
        el.t = min(max(0.0, el.t), max(0.0, duration - ANIM - 0.1))
    windows = sorted((el.t, el.t + ANIM) for el in elements)
    merged: list[list[float]] = []
    for a, b in windows:
        if merged and a <= merged[-1][1] + 1 / FPS:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    entries, idx, now = [], 0, 0.0

    def save(img_t):
        nonlocal idx
        path = f"{out_dir}/{prefix}_{idx:04d}.png"
        compose(elements, img_t).convert("RGB").save(path, compress_level=1)
        idx += 1
        return path

    for a, b in merged:
        if a > now:  # hold the current state until this window starts
            entries.append((save(now), a - now))
            now = a
        steps = max(1, int(round((b - now) * FPS)))
        for _ in range(steps):
            entries.append((save(now), 1 / FPS))
            now += 1 / FPS
    if duration > now:
        entries.append((save(max(now, duration - 0.01)), duration - now))
    return entries


# ---------------------------------------------------------------- thumbnail

def thumbnail(spec: dict, path: str):
    """1280x720: grey chores on the left, ticked by the robot on the right, big text."""
    tw, th = 1280, 720
    img = background().resize((tw, th)).convert("RGBA")
    d = ImageDraw.Draw(img)
    big = font("black", 120)
    text = spec.get("text", "")
    lines = wrap(text, big, 1180)
    y = 40
    for line in lines:
        x = (tw - big.getlength(line)) / 2
        for ox, oy in ((-4, 0), (4, 0), (0, -4), (0, 4), (6, 6)):
            d.text((x + ox, y + oy), line, font=big, fill=DARK)
        d.text((x, y), line, font=big, fill=ACCENT)
        y += 130
    items = spec.get("items", [])
    f = font("bold", 40)
    top = max(y + 30, 330)
    # left: manual chores (dull)
    d.rounded_rectangle((50, top - 20, 600, th - 40), radius=24, fill=(40, 44, 58), outline=(80, 86, 104), width=3)
    for i, it in enumerate(items):
        yy = top + 10 + i * 78
        d.rounded_rectangle((80, yy, 124, yy + 44), radius=8, outline=(120, 126, 146), width=4)
        d.text((145, yy - 2), it, font=f, fill=(140, 146, 164))
    # arrow
    d.polygon([(620, (top + th) // 2 - 50), (680, (top + th) // 2), (620, (top + th) // 2 + 50)], fill=ACCENT)
    # right: automated (bright)
    d.rounded_rectangle((700, top - 20, 1230, th - 40), radius=24, fill=CARD, outline=ACCENT, width=5)
    for i, it in enumerate(items):
        yy = top + 10 + i * 78
        d.rounded_rectangle((730, yy, 774, yy + 44), radius=8, fill=ACCENT)
        d.line((740, yy + 22, 750, yy + 33, 766, yy + 11), fill=DARK, width=6)
        d.text((795, yy - 2), it, font=f, fill=TEXT)
    img.convert("RGB").save(path)
