"""ستيكرز سند: بتترسم على السيرفر بـPillow، مفيش صور ولا مفاتيح ولا نت.

كل ستيكر ٥١٢×٥١٢ خلفية شفافة، دائرة ملوّنة، رمز أبيض، وكلمة واحدة قصيرة.
الملف بيتبعت لتيليجرام كـwebp ثابت، والـfile_id بيتحفظ في الداتابيز.
"""
from __future__ import annotations

import io
import json
import math
import subprocess
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except Exception:  # noqa: BLE001
    Image = None

SIZE = 512
FONT_CANDIDATES = ("Tajawal-Bold.ttf", "Tajawal-Regular.ttf")

# key, الكلمة اللي على الستيكر, الرمز, لون فوق, لون تحت
KINDS = (
    ("welcome",  "أهلاً",    "spark",    (20, 184, 166), (13, 148, 136)),
    ("ok",       "تمام",     "check",   (34, 197, 94),  (21, 128, 61)),
    ("thinking", "بفكر",     "dots",    (245, 158, 11), (217, 119, 6)),
    ("success",  "نجاح",     "ring",    (22, 163, 74),  (15, 118, 110)),
    ("empathy",  "معاك",     "heart",   (96, 165, 250), (59, 130, 246)),
    ("joke",     "هزار",     "laugh",   (168, 85, 247), (126, 34, 206)),
    ("bye",      "سلام",     "arrow",    (100, 116, 139), (71, 85, 105)),
    ("question", "سؤال",     "ask",     (59, 130, 246), (37, 99, 235)),
    ("warning",  "تحذير",    "bang",    (249, 115, 22), (194, 65, 12)),
    ("thanks",   "شكرًا",    "heartspark",   (236, 72, 153), (219, 39, 119)),
    ("clap",     "كفو",      "spark",   (234, 179, 8),  (202, 138, 4)),
    ("wait",     "لحظة",     "clock",   (99, 102, 241), (79, 70, 229)),
    ("idea",     "فكرة",     "bulb",    (250, 204, 21), (234, 88, 12)),
    ("study",    "مذاكرة",   "book",    (139, 92, 246), (109, 40, 217)),
    ("party",    "مبروك",    "confetti",   (244, 63, 94),  (190, 18, 60)),
    ("love",     "حب",       "heart",   (239, 68, 68),  (185, 28, 28)),
)

KEYS = tuple(k[0] for k in KINDS)
CAPTIONS = {k[0]: k[1] for k in KINDS}


def available() -> bool:
    return Image is not None


def _font(size: int):
    for name in FONT_CANDIDATES:
        path = Path(__file__).with_name(name)
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except Exception:  # noqa: BLE001
                continue
    try:
        return ImageFont.load_default(size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


def _gradient(size: int, top, bottom):
    """تدرّج رأسي ناعم بين لونين."""
    img = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(1, size - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (size, y)], fill=color + (255,))
    return img


def _disc_mask(size: int, pad: int = 18):
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse([pad, pad, size - pad, size - pad], fill=255)
    return mask


def _check(draw, cx, cy, s, w, fill=(255, 255, 255, 255)):
    draw.line([(cx - s * 0.55, cy + s * 0.02), (cx - s * 0.12, cy + s * 0.46)], fill=fill, width=w)
    draw.line([(cx - s * 0.12, cy + s * 0.46), (cx + s * 0.60, cy - s * 0.42)], fill=fill, width=w)


def _star(draw, cx, cy, r, fill=(255, 255, 255, 255)):
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.36
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def _heart(draw, cx, cy, r, fill=(255, 255, 255, 255)):
    left = (cx - r * 0.5, cy - r * 0.28)
    right = (cx + r * 0.5, cy - r * 0.28)
    draw.ellipse([left[0] - r * 0.42, left[1] - r * 0.42, left[0] + r * 0.42, left[1] + r * 0.42], fill=fill)
    draw.ellipse([right[0] - r * 0.42, right[1] - r * 0.42, right[0] + r * 0.42, right[1] + r * 0.42], fill=fill)
    draw.polygon([(cx - r * 0.92, cy - r * 0.05), (cx + r * 0.92, cy - r * 0.05), (cx, cy + r * 1.0)], fill=fill)


def _clock(draw, cx, cy, r, w, fill=(255, 255, 255, 255)):
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=fill, width=w)
    draw.line([(cx, cy), (cx, cy - r * 0.55)], fill=fill, width=w)
    draw.line([(cx, cy), (cx + r * 0.42, cy + r * 0.12)], fill=fill, width=w)


def _bulb(draw, cx, cy, r, fill=(255, 255, 255, 255)):
    draw.ellipse([cx - r * 0.62, cy - r * 0.95, cx + r * 0.62, cy + r * 0.25], fill=fill)
    draw.rounded_rectangle([cx - r * 0.26, cy + r * 0.18, cx + r * 0.26, cy + r * 0.62],
                           radius=int(r * 0.12), fill=fill)
    draw.line([(cx - r * 0.30, cy + r * 0.78), (cx + r * 0.30, cy + r * 0.78)], fill=fill, width=int(r * 0.14))


def _book(draw, cx, cy, r, fill=(255, 255, 255, 255)):
    """كتاب مفتوح: صفحتين مايلين من النص."""
    draw.polygon([(cx - r * 0.92, cy - r * 0.42), (cx - r * 0.06, cy - r * 0.20),
                  (cx - r * 0.06, cy + r * 0.66), (cx - r * 0.92, cy + r * 0.42)], fill=fill)
    draw.polygon([(cx + r * 0.92, cy - r * 0.42), (cx + r * 0.06, cy - r * 0.20),
                  (cx + r * 0.06, cy + r * 0.66), (cx + r * 0.92, cy + r * 0.42)], fill=fill)


def _arrow(draw, cx, cy, r, w, fill=(255, 255, 255, 255)):
    draw.line([(cx - r * 0.80, cy), (cx + r * 0.62, cy)], fill=fill, width=w)
    draw.line([(cx + r * 0.62, cy), (cx + r * 0.12, cy - r * 0.50)], fill=fill, width=w)
    draw.line([(cx + r * 0.62, cy), (cx + r * 0.12, cy + r * 0.50)], fill=fill, width=w)


def _ring(draw, cx, cy, r, w, fill=(255, 255, 255, 255)):
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=fill, width=max(6, int(w * 0.55)))


def _confetti(draw, cx, cy, r, w, fill=(255, 255, 255, 255)):
    spots = ((-0.72, -0.58), (0.62, -0.62), (-0.55, 0.55), (0.70, 0.44), (0.0, -0.85),
             (-0.15, 0.78), (0.95, -0.05), (-0.95, 0.02))
    for i, (dx, dy) in enumerate(spots):
        x, y = cx + r * dx, cy + r * dy
        size = r * (0.22 if i % 2 == 0 else 0.16)
        if i % 3 == 0:
            draw.ellipse([x - size, y - size, x + size, y + size], fill=fill)
        else:
            draw.rounded_rectangle([x - size, y - size * 0.45, x + size, y + size * 0.45],
                                   radius=int(size * 0.5), fill=fill)


def _wave(draw, cx, cy, r, w, fill=(255, 255, 255, 255)):
    draw.arc([cx - r * 0.9, cy - r * 0.9, cx + r * 0.9, cy + r * 0.55], start=200, end=340,
             fill=fill, width=w)
    for i, dx in enumerate((-0.55, 0.0, 0.55)):
        draw.line([(cx + r * dx, cy - r * 0.55), (cx + r * dx, cy - r * 0.95)], fill=fill, width=w)


def _laugh(draw, cx, cy, r, w, fill=(255, 255, 255, 255)):
    draw.arc([cx - r * 0.95, cy - r * 0.75, cx + r * 0.95, cy + r * 0.75], start=20, end=160,
             fill=fill, width=w)
    for dx in (-0.42, 0.42):
        draw.ellipse([cx + r * dx - w * 0.7, cy - r * 0.35 - w * 0.7,
                      cx + r * dx + w * 0.7, cy - r * 0.35 + w * 0.7], fill=fill)


def _dots(draw, cx, cy, r, w, fill=(255, 255, 255, 255)):
    for dx in (-0.55, 0.0, 0.55):
        draw.ellipse([cx + r * dx - w * 0.9, cy - w * 0.9, cx + r * dx + w * 0.9, cy + w * 0.9], fill=fill)


def _render_glyph(img, kind, color_top, size: int = SIZE):
    draw = ImageDraw.Draw(img)
    cx, cy = size / 2, size * (0.5 if size < 200 else 0.385)
    r = size * (0.30 if size < 200 else 0.225)
    w = max(4, int(size * (0.075 if size < 200 else 0.055)))
    white = (255, 255, 255, 255)
    if kind == "check":
        _check(draw, cx, cy, r, w)
    elif kind == "star":
        _star(draw, cx, cy, r * 1.05)
    elif kind == "ring":
        _ring(draw, cx, cy, r * 0.95, w)
        _check(draw, cx, cy, r * 0.62, max(8, int(w * 0.8)))
    elif kind == "arrow":
        _arrow(draw, cx, cy, r * 1.05, w)
    elif kind == "confetti":
        _star(draw, cx, cy, r * 0.75)
        _confetti(draw, cx, cy, r * 1.05, w)
    elif kind == "heartspark":
        _heart(draw, cx, cy, r * 0.95)
        _star(draw, cx + r * 0.95, cy - r * 0.85, r * 0.42)
    elif kind == "spark":
        _star(draw, cx, cy, r * 1.05)
        _star(draw, cx - r * 1.15, cy - r * 0.75, r * 0.42)
        _star(draw, cx + r * 1.15, cy - r * 0.55, r * 0.34)
    elif kind == "heart":
        _heart(draw, cx, cy, r * 1.05)
    elif kind == "clock":
        _clock(draw, cx, cy, r * 0.95, w)
    elif kind == "bulb":
        _bulb(draw, cx, cy, r * 1.15)
    elif kind == "book":
        _book(draw, cx, cy, r * 1.1)
    elif kind == "wave":
        _wave(draw, cx, cy, r * 1.1, w)
    elif kind == "laugh":
        _laugh(draw, cx, cy, r * 1.0, w)
    elif kind == "dots":
        _dots(draw, cx, cy, r * 0.8, w)
    elif kind in ("ask", "bang"):
        glyph = "؟" if kind == "ask" else "!"
        font = _font(int(size * 0.52))
        box = draw.textbbox((0, 0), glyph, font=font)
        draw.text((cx - (box[2] - box[0]) / 2 - box[0], cy - (box[3] - box[1]) / 2 - box[1]),
                  glyph, font=font, fill=white)


def render(key: str, size: int = SIZE, caption: bool = True) -> bytes:
    """يرجّع الستيكر كـPNG (RGBA) بمقاس ٥١٢×٥١٢ وخلفية شفافة."""
    if Image is None:
        raise RuntimeError("Pillow مش متثبتة")
    meta = next((k for k in KINDS if k[0] == key), None)
    if meta is None:
        raise KeyError(key)
    _, label, glyph, top, bottom = meta
    pad = max(2, int(size * 0.035))
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    disc = _gradient(size, top, bottom)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([pad, pad, size - pad, size - pad], fill=255)
    canvas.paste(disc, (0, 0), mask)
    # حافة أفتح شوية تعطي إحساس إن الستيكر ليه سماكة
    edge = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(edge).ellipse([pad, pad, size - pad, size - pad],
                                 outline=(255, 255, 255, 60), width=max(2, size // 90))
    canvas.alpha_composite(edge)
    _render_glyph(canvas, glyph, top, size)
    if caption and label:
        font = _font(int(size * 0.145))
        draw = ImageDraw.Draw(canvas)
        box = draw.textbbox((0, 0), label, font=font)
        tx = (size - (box[2] - box[0])) / 2 - box[0]
        ty = size * 0.765 - (box[3] - box[1]) / 2 - box[1]
        draw.text((tx, ty), label, font=font, fill=(255, 255, 255, 255))
    return _to_bytes(canvas, "PNG")


def _to_bytes(img, fmt: str, **kwargs) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def webp(key: str) -> bytes:
    """نفس الستيكر بصيغة webp اللي تيليجرام بيقبلها للستيكرز الثابتة."""
    if Image is None:
        raise RuntimeError("Pillow مش متثبتة")
    img = Image.open(io.BytesIO(render(key))).convert("RGBA")
    return _to_bytes(img, "WEBP", quality=92, method=6)


# ------------------------------------------------------------ تيليجرام

API = "https://api.telegram.org/bot%s/%s"

EMOJI = {
    "welcome": "👋", "ok": "👌", "thinking": "🤔", "success": "✅",
    "empathy": "🤍", "joke": "😄", "bye": "✌️", "question": "❓",
    "warning": "⚠️", "thanks": "🙏", "clap": "👏", "wait": "⏳",
    "idea": "💡", "study": "📚", "party": "🎉", "love": "❤️",
}


def _multipart(fields: dict, files: dict):
    boundary = "----sanad" + uuid.uuid4().hex
    body = bytearray()
    for key, value in fields.items():
        body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                 % (boundary, key, value)).encode("utf-8")
    for key, (filename, data) in files.items():
        ctype = "video/webm" if filename.lower().endswith(".webm") else "image/webp"
        body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
                 "Content-Type: %s\r\n\r\n" % (boundary, key, filename, ctype)).encode("utf-8")
        body += data + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode("utf-8")
    return bytes(body), "multipart/form-data; boundary=%s" % boundary


def _post(token: str, method: str, fields: dict, files: dict | None = None) -> dict:
    """نداء Bot API واحد. بيرجّع {"ok": bool, "result": ..., "description": ...}."""
    if files:
        payload, ctype = _multipart(fields, files)
    else:
        payload = urllib.parse.urlencode(fields).encode("utf-8")
        ctype = "application/x-www-form-urlencoded"
    req = urllib.request.Request(API % (token, method), data=payload, method="POST",
                                 headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8", "ignore"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        try:
            return json.loads(raw)
        except Exception:  # noqa: BLE001
            return {"ok": False, "description": "http %s %s" % (exc.code, raw[:200])}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "description": type(exc).__name__}


def bot_username(token: str) -> str:
    data = _post(token, "getMe", {})
    return ((data.get("result") or {}).get("username") or "").strip()


def bot_id(token: str) -> int:
    """آي دي البوت نفسه — صاحب أي set بيعمله."""
    data = _post(token, "getMe", {})
    try:
        return int((data.get("result") or {}).get("id") or 0)
    except (TypeError, ValueError):
        return 0


def create_pack(token: str, user_id: int, name: str, title: str, kinds=None,
                animated: bool = True) -> dict:
    """ينشئ باك ستيكرز. الافتراضي متحرك (webm VP9 بشفافية) ولو الترميز وقع يبقى ثابت."""
    kinds = list(kinds or KEYS)
    if animated:
        blobs = [(kind, sticker_bytes(kind)) for kind in kinds]
        fmt = "video" if all(pair[1][0] == "video" for pair in blobs) else "static"
        blobs = [(kind, data if data[0] == fmt else ("static", webp(kind)))
                 for kind, data in blobs]
    else:
        blobs = [(kind, ("static", webp(kind))) for kind in kinds]
        fmt = "static"
    fields = {"user_id": str(int(user_id)), "name": name, "title": title,
              "sticker_format": fmt}
    stickers, files = [], {}
    for i, (kind, data) in enumerate(blobs):
        field = "s%d" % i
        ext = "webm" if fmt == "video" else "webp"
        files[field] = ("%s.%s" % (kind, ext), data)
        stickers.append({"sticker": "attach://%s" % field, "format": fmt,
                         "emoji_list": [EMOJI.get(kind, "🙂")]})
    fields["stickers"] = json.dumps(stickers, ensure_ascii=False)
    data = _post(token, "createNewStickerSet", fields, files)
    data["name"] = name
    data["format"] = fmt
    return data


def add_to_pack(token: str, user_id: int, name: str, kinds, animated: bool = True) -> dict:
    """يضيف ستيكرات ناقصة لباك موجود، واحد واحد."""
    results = []
    for kind in kinds:
        fmt, ext = ("video", "webm") if animated else ("static", "webp")
        try:
            data_bytes = webm(kind) if animated else webp(kind)
        except Exception:  # noqa: BLE001
            fmt, ext, data_bytes = "static", "webp", webp(kind)
        fields = {"user_id": str(int(user_id)), "name": name,
                  "sticker": json.dumps({"sticker": "attach://s0", "format": fmt,
                                         "emoji_list": [EMOJI.get(kind, "🙂")]},
                                        ensure_ascii=False)}
        data = _post(token, "addStickerToSet", fields,
                     {"s0": ("%s.%s" % (kind, ext), data_bytes)})
        results.append((kind, bool(data.get("ok")), str(data.get("description") or "")[:80]))
    return {"ok": all(r[1] for r in results), "added": results}


def fetch_ids(token: str, name: str) -> list:
    """يرجّع [(file_id, emoji)] بالترتيب من الباك اللي على تيليجرام."""
    data = _post(token, "getStickerSet", {"name": name})
    out = []
    for item in (data.get("result") or {}).get("stickers") or []:
        out.append((item.get("file_id", ""), item.get("emoji", "")))
    return out


def pack_link(name: str) -> str:
    return "https://t.me/addstickers/%s" % name


# --------------------------------------------------- إيموجي جوه الكلام

EMOJI_SIZE = 100


def emoji_png(key: str) -> bytes:
    """صورة الإيموجي المميزة: ١٠٠×١٠٠، من غير كلمة، خلفية شفافة."""
    return render(key, size=EMOJI_SIZE, caption=False)


def emoji_webm(key: str) -> bytes:
    """نسخة متحركة ١٠٠×١٠٠ — نفس الحركة على مقاس الإيموجي."""
    return webm(key, size=EMOJI_SIZE)


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def annotate(text: str, ids: dict, limit: int = 2) -> tuple:
    """يحوّل أول إيموجي عادية في الرد لإيموجي مميزة.

    بيرجّع (النص زي ما هو، entities). الإيموجي العادية بتفضل موجودة كنص،
    فاللي مش بريميوم بيشوف الإيموجي العادية عادي — مش مربع فاضي.
    """
    if not text or not ids:
        return text, []
    pairs = sorted(((v, k) for k, v in EMOJI.items() if k in ids), key=lambda x: -len(x[0]))
    entities, i, used = [], 0, 0
    while i < len(text) and used < limit:
        hit = next((seq for seq, _kind in pairs if text.startswith(seq, i)), None)
        if hit is None:
            i += 1
            continue
        kind = next(k for seq, k in pairs if seq == hit)
        before = text[:i]
        start = _utf16_len(before)
        length = _utf16_len(hit)
        entities.append({"type": "custom_emoji", "offset": start, "length": length,
                         "custom_emoji_id": str(ids[kind])})
        used += 1
        i += len(hit)
    return text, entities


# ------------------------------------------------------- الستيكر المتحرك

FPS = 30
SECONDS = 2.5
MAX_VIDEO_BYTES = 256 * 1024

# حركة كل ستيكر: بسيطة وواضحة، مش رقصة
MOTION = {
    "welcome": "pop", "ok": "pulse", "thinking": "tilt", "success": "pop",
    "empathy": "beat", "joke": "shake", "bye": "slide", "question": "tilt",
    "warning": "shake", "thanks": "fade", "clap": "pop", "wait": "pulse",
    "idea": "pop", "study": "tilt", "party": "shake", "love": "beat",
}


def _motion(name: str, t: float):
    """(تكبير، دوران، إزاحة أفقية، إزاحة رأسية، شفافية) في اللحظة t."""
    wave = math.sin(t * math.pi)
    if name == "pulse":
        return 1.0 + 0.07 * wave, 0.0, 0.0, 0.0, 1.0
    if name == "pop":
        return 0.86 + 0.14 * min(1.0, t * 3.2), 0.0, 0.0, 0.0, min(1.0, t * 4.0)
    if name == "tilt":
        return 0.96, 5.0 * math.sin(t * 2 * math.pi), 0.0, 0.0, 1.0
    if name == "shake":
        return 1.0, 3.0 * math.sin(t * 4 * math.pi), 7.0 * math.sin(t * 6 * math.pi), 0.0, 1.0
    if name == "slide":
        return 1.0, 0.0, 40.0 * t, 0.0, 1.0 - 0.75 * max(0.0, (t - 0.6) / 0.4)
    if name == "fade":
        return 1.0 + 0.04 * wave, 0.0, 0.0, -6.0 * (1 - t), min(1.0, t * 3.0)
    if name == "beat":
        return 1.0 + 0.09 * abs(math.sin(t * 3 * math.pi)), 0.0, 0.0, 0.0, 1.0
    return 1.0, 0.0, 0.0, 0.0, 1.0


def _transform(base, scale: float, angle: float, dx: float, dy: float, alpha: float,
               size: int = SIZE):
    frame = base
    if abs(scale - 1.0) > 0.001:
        inner = max(1, int(size * scale))
        small = frame.resize((inner, inner), Image.LANCZOS)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.paste(small, ((size - inner) // 2, (size - inner) // 2), small)
        frame = canvas
    if abs(angle) > 0.01:
        frame = frame.rotate(angle, resample=Image.BICUBIC, expand=False)
    if abs(dx) > 0.01 or abs(dy) > 0.01:
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.paste(frame, (int(dx), int(dy)), frame)
        frame = canvas
    if alpha < 0.999:
        chan = frame.getchannel("A").point(lambda v: int(v * alpha))
        frame = frame.copy()
        frame.putalpha(chan)
    return frame


def ffmpeg_exe() -> str:
    """مسار ffmpeg: المرفق مع imageio لو موجود، وإلا اللي في النظام."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"


def has_vp9(exe: str | None = None) -> bool:
    """هل ffmpeg ده يقدر يعمل VP9 بشفافية؟ من غيره مفيش ستيكر متحرك."""
    try:
        out = subprocess.run([exe or ffmpeg_exe(), "-hide_banner", "-encoders"],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:  # noqa: BLE001
        return False
    return "libvpx-vp9" in out


def webm(key: str, crf: int = 44, size: int = SIZE) -> bytes:
    """ستيكر متحرك webm (VP9 + شفافية) من نفس صورة الستيكر الثابت.

    الإطارات بتتكتب لـffmpeg إطار بإطار، والقراءة في ثريد تاني، عشان الذاكرة
    تفضل صغيرة. النسخة القديمة كانت بتجمع الإطارات كلها مرة واحدة (~٧٥ ميجا)
    وده وقّع الخدمة على الخطة المجانية.
    """
    if Image is None:
        raise RuntimeError("Pillow مش متثبتة")
    base = Image.open(io.BytesIO(render(key, size=size, caption=size >= 200))).convert("RGBA")
    total = int(FPS * SECONDS)
    motion = MOTION.get(key, "pulse")
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", "%dx%d" % (size, size),
           "-r", str(FPS), "-i", "-",
           "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0",
           "-crf", str(crf), "-row-mt", "1", "-auto-alt-ref", "0",
           "-metadata:s:v:0", "alpha_mode=1", "-an", "-f", "webm", "-"]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    box: dict = {}
    error: list = []

    def _pump() -> None:
        try:
            for i in range(total):
                frame = _transform(base, *_motion(motion, i / max(1, total - 1)), size=size)
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
        except Exception as exc:  # noqa: BLE001
            error.append(type(exc).__name__)

    def _read() -> None:
        try:
            box["out"] = proc.stdout.read()
        except Exception as exc:  # noqa: BLE001
            error.append(type(exc).__name__)

    threads = [threading.Thread(target=_pump, daemon=True),
               threading.Thread(target=_read, daemon=True)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=180)
    try:
        proc.wait(timeout=30)
    except Exception:  # noqa: BLE001
        proc.kill()
    data = box.get("out") or b""
    if error or not data:
        raise RuntimeError("ffmpeg rc=%s %s" % (proc.returncode, ",".join(str(e) for e in error)))
    return data


ASSET_DIR = Path(__file__).parent


def prebuilt(key: str, ext: str = "webm") -> bytes | None:
    """الملف الجاهز من مجلد stickers (اتعمل بره السيرفر عشان المعالج هنا ضعيف)."""
    path = ASSET_DIR / ("sticker_%s.%s" % (key, ext))
    try:
        return path.read_bytes() if path.exists() else None
    except OSError:
        return None


def sticker_bytes(key: str) -> tuple:
    """(الصيغة، البايتس): الملف الجاهز الأول، وبعده الترميز، وبعده الصورة الثابتة."""
    data = prebuilt(key, "webm")
    if data and 0 < len(data) <= MAX_VIDEO_BYTES:
        return "video", data
    try:
        data = webm(key)
        if 0 < len(data) <= MAX_VIDEO_BYTES:
            return "video", data
    except Exception:  # noqa: BLE001
        pass
    return "static", webp(key)


def create_emoji_set(token: str, user_id: int, name: str, title: str,
                     animated: bool = True, kinds=None) -> dict:
    """ينشئ set إيموجي مميزة (custom_emoji). بيرجّع نتيجة تيليجرام."""
    kinds = list(kinds or KEYS)
    fields = {"user_id": str(int(user_id)), "name": name, "title": title,
              "sticker_type": "custom_emoji",
              "sticker_format": "video" if animated else "static"}
    stickers, files = [], {}
    for i, kind in enumerate(kinds):
        field = "s%d" % i
        if animated:
            files[field] = ("%s.webm" % kind, emoji_webm(kind))
        else:
            files[field] = ("%s.webp" % kind, emoji_png(kind))
        stickers.append({"sticker": "attach://%s" % field,
                         "format": "video" if animated else "static",
                         "emoji_list": [EMOJI.get(kind, "🙂")]})
    fields["stickers"] = json.dumps(stickers, ensure_ascii=False)
    data = _post(token, "createNewStickerSet", fields, files)
    data["name"] = name
    return data


def fetch_emoji_ids(token: str, name: str) -> list:
    """[(emoji, custom_emoji_id)] بالترتيب من الباك."""
    data = _post(token, "getStickerSet", {"name": name})
    out = []
    for item in (data.get("result") or {}).get("stickers") or []:
        out.append((item.get("emoji", ""), item.get("custom_emoji_id", "")))
    return out


def kind_for_emoji(emoji: str) -> str:
    """يرجّع نوع الستيكر من الإيموجي المسجّل في الباك."""
    for kind, value in EMOJI.items():
        if value == emoji:
            return kind
    return ""
