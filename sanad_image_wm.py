"""استوديو الصور المحلي: تعديل حقيقي بـPillow على السيرفر، بدون أي مفتاح.

التعديلات: تكبير Lanczos، شحذ، تقليل نويز، سطوع/تباين/تشبع، قص، تدوير،
أبيض وأسود، فلاتر، كتابة نص/واترمارك، تغيير المقاس والصيغة.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

try:
    from PIL import Image, ImageEnhance, ImageFilter, ImageDraw, ImageFont
except Exception:  # noqa: BLE001
    Image = None

NO_LIB = "استوديو الصور محتاج مكتبة Pillow مش متثبتة على النسخة دي."

MAX_SIDE = 4000          # أقصى ضلع بعد التعديل — أمان للذاكرة والوقت
MAX_PIXELS = 24_000_000
FONT_CANDIDATES = ("Tajawal-Bold.ttf", "Tajawal-Regular.ttf")


def available() -> bool:
    return Image is not None


def _open(data: bytes):
    if Image is None:
        raise RuntimeError(NO_LIB)
    img = Image.open(io.BytesIO(data))
    img.load()
    if img.width * img.height > 90_000_000:
        raise ValueError("الصورة كبيرة أوي (أكتر من ٩٠ ميجابكسل).")
    return img


def _rgb(img):
    if img.mode in ("RGBA", "LA", "P"):
        base = img.convert("RGBA")
        flat = Image.new("RGB", base.size, (255, 255, 255))
        flat.paste(base, mask=base.split()[-1])
        return flat
    return img.convert("RGB")


# ------------------------------------------------------------------ العمليات

def upscale(img, factor: float):
    factor = max(1.0, min(4.0, factor))
    width = min(MAX_SIDE, int(img.width * factor))
    height = min(MAX_SIDE, int(img.height * factor))
    if width * height > MAX_PIXELS:
        scale = (MAX_PIXELS / (width * height)) ** 0.5
        width, height = int(width * scale), int(height * scale)
    return img.resize((max(1, width), max(1, height)), Image.LANCZOS)


def sharpen(img, amount: float = 1.6):
    return img.filter(ImageFilter.UnsharpMask(radius=2, percent=int(80 * amount), threshold=3))


def denoise(img):
    return img.filter(ImageFilter.MedianFilter(size=3))


def brightness(img, factor: float):
    return ImageEnhance.Brightness(img).enhance(factor)


def contrast(img, factor: float):
    return ImageEnhance.Contrast(img).enhance(factor)


def saturation(img, factor: float):
    return ImageEnhance.Color(img).enhance(factor)


def grayscale(img):
    return img.convert("L").convert("RGB")


def filter_named(img, name: str):
    table = {
        "blur": ImageFilter.GaussianBlur(1.2),
        "soft": ImageFilter.SMOOTH_MORE,
        "edge": ImageFilter.EDGE_ENHANCE_MORE,
        "emboss": ImageFilter.EMBOSS,
        "detail": ImageFilter.DETAIL,
    }
    chosen = table.get(name)
    return img.filter(chosen) if chosen else img


def crop_center(img, ratio: float = 0.8):
    ratio = max(0.2, min(1.0, ratio))
    width, height = img.size
    new_w, new_h = int(width * ratio), int(height * ratio)
    left, top = (width - new_w) // 2, (height - new_h) // 2
    return img.crop((left, top, left + new_w, top + new_h))


def rotate(img, degrees: int):
    return img.rotate(-degrees % 360, expand=True)


def resize_width(img, width: int):
    width = max(64, min(MAX_SIDE, int(width)))
    height = int(img.height * width / img.width)
    return img.resize((width, height), Image.LANCZOS)


def _font(size: int):
    for name in FONT_CANDIDATES:
        path = Path(name)
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except Exception:  # noqa: BLE001
                continue
    try:
        return ImageFont.load_default(size)
    except Exception:  # noqa: BLE001
        return ImageFont.load_default()


BRAND_TEXT = "@sanad1_ai"


def brand(data: bytes, text: str = BRAND_TEXT) -> bytes:
    """علامة سند مكان علامة المزوّد: بتموّه المكان القديم وتكتب نص شفاف صغير، من غير أي شريط."""
    if Image is None:
        raise RuntimeError(NO_LIB)
    img = _open(data).convert("RGB")
    width, height = img.size
    font_size = max(12, int(width * 0.028))
    font = _font(font_size)
    label = (text or BRAND_TEXT)[:32]
    measure = ImageDraw.Draw(img)
    bbox = measure.textbbox((0, 0), label, font=font)
    text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    margin = max(6, int(width * 0.012))
    x = width - text_w - margin
    y = height - text_h - margin - bbox[1]

    # ١) تمويه مكان العلامة القديمة عشان تختفي من غير أي خلفية ظاهرة
    pad = max(6, font_size // 2)
    region = (max(0, x - pad), max(0, y - pad),
              min(width, x + text_w + pad), min(height, y + text_h + pad + pad))
    if region[2] > region[0] and region[3] > region[1]:
        patch = img.crop(region).filter(ImageFilter.GaussianBlur(radius=max(4, font_size // 2)))
        img.paste(patch, region)

    # ٢) علامتنا: أبيض شبه شفاف + ظل خفيف عشان تبان على الفاتح والغامق
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.text((x + 1, y + 1), label, font=font, fill=(0, 0, 0, 110))
    draw.text((x, y), label, font=font, fill=(255, 255, 255, 200))
    merged = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    buffer = io.BytesIO()
    merged.save(buffer, format="JPEG", quality=92, optimize=True)
    return buffer.getvalue()


def watermark(img, text: str):
    text = " ".join((text or "").split())[:60]
    if not text:
        return img
    layer = img.convert("RGBA")
    draw = ImageDraw.Draw(layer)
    size = max(18, int(img.width / 28))
    font = _font(size)
    margin = int(size * 0.6)
    box = draw.textbbox((0, 0), text, font=font)
    x = layer.width - (box[2] - box[0]) - margin
    y = layer.height - (box[3] - box[1]) - margin
    draw.text((x + 2, y + 2), text, font=font, fill=(0, 0, 0, 150))
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 235))
    return layer.convert("RGB")


# --------------------------------------------------------------- قراءة الطلب

UPSCALE_HINTS = ("كبر", "تكبير", "اوضح", "أوضح", "وضوح", "جوده", "جودة", "hd", "8k", "4k", "2k",
                 "زود الدقة", "دقة")
DENOISE_HINTS = ("نضف", "نضّف", "نويز", "تشويش", "مشوش")
SHARPEN_HINTS = ("شحط", "حدد", "شحذ", "حاد", "سنون")
BRIGHT_HINTS = ("سطوع", "منور", "نور", "اضاءه", "إضاءة")
CONTRAST_HINTS = ("تباين", "وضوح اكتر", "كونتراست")
COLOR_HINTS = ("تشبع", "الوان", "ألوان", "زود اللون")
GRAY_HINTS = ("ابيض واسود", "أبيض وأسود", "بلاك اند وايت", "grayscale", "bw")
ROTATE_HINTS = ("لف", "تدوير", "دور الصوره", "اعكس")
CROP_HINTS = ("قص", "اقص", "قصه", "كروب")
FILTER_HINTS = ("فلتر", "فلاتر", "فيلتر")
WATERMARK_HINTS = ("واترمارك", "اكتب", "كتبلي", "نص على الصورة", "علامه مائيه")

IMAGE_EDIT_HINTS = (UPSCALE_HINTS + DENOISE_HINTS + SHARPEN_HINTS + BRIGHT_HINTS
                    + CONTRAST_HINTS + COLOR_HINTS + GRAY_HINTS + ROTATE_HINTS
                    + CROP_HINTS + FILTER_HINTS + WATERMARK_HINTS
                    + ("ايدت", "إيديت", "عدل", "عدّل", "تعديل", "edit", "enhance", "حسن",
                       "حسّن", "ظبط", "اضبط", "رجعها"))

HONEST_8K = ("مقدرش أطلعلك 8K حقيقي على السيرفر ده — ده محتاج موديل تكبير تقيل. "
             "بس عملتلك أحسن نسخة ممكنة: أكبر، وأنضف، والألوان والإضاءة مظبوطة.")


PHOTO_WORDS = ("صورة", "صوره", "الصورة", "الصوره", "فوتو", "photo", "picture")


def wants_edit_text(text: str) -> bool:
    """طلب تعديل صورة في رسالة نصية: لازم يتكلم عن صورة، عشان ما يخطفش طلبات تانية."""
    low = (text or "").casefold()
    if not any(w in low for w in PHOTO_WORDS):
        return False
    return wants_edit(text)


def wants_edit(caption: str) -> bool:
    low = (caption or "").casefold()
    return any(h.casefold() in low for h in IMAGE_EDIT_HINTS)


def parse(caption: str) -> dict:
    """يقرأ طلب التعديل من الكابشن ويرجّع خطة تنفيذ."""
    low = (caption or "").casefold()
    plan: dict = {"ops": [], "factor": 0.0, "width": 0, "text": "", "filter": "",
                  "rotate": 0, "crop": 0.0, "format": "", "asked_8k": False}
    if any(h in low for h in ("8k", "8 k")):
        plan["asked_8k"] = True
        plan["factor"] = max(plan["factor"], 2.0)
    if any(h in low for h in ("4k", "4 k")):
        plan["factor"] = max(plan["factor"], 2.0)
    if any(h.casefold() in low for h in UPSCALE_HINTS) and plan["factor"] < 1.5:
        plan["factor"] = 2.0
    if any(h in low for h in DENOISE_HINTS):
        plan["ops"].append("denoise")
    if any(h in low for h in SHARPEN_HINTS) or plan["factor"] >= 1.5:
        plan["ops"].append("sharpen")
    if any(h in low for h in BRIGHT_HINTS):
        plan["ops"].append("brightness")
    if any(h in low for h in CONTRAST_HINTS):
        plan["ops"].append("contrast")
    if any(h in low for h in COLOR_HINTS):
        plan["ops"].append("saturation")
    if any(h in low for h in GRAY_HINTS):
        plan["ops"].append("gray")
    if any(h in low for h in ROTATE_HINTS):
        plan["rotate"] = 90
    if any(h in low for h in CROP_HINTS):
        plan["crop"] = 0.8
    if any(h in low for h in FILTER_HINTS):
        plan["filter"] = "soft"
    if any(h in low for h in WATERMARK_HINTS):
        plan["text"] = _watermark_text(caption)
    size = (re.search(r"(?:عرض|مقاس|width)\s*(\d{3,4})", low)
            or re.search(r"(\d{3,4})\s*(?:px|بكسل)", low))
    if size:
        plan["width"] = int(size.group(1))
    if "png" in low:
        plan["format"] = "png"
    elif "jpg" in low or "jpeg" in low:
        plan["format"] = "jpeg"
    return plan


def _watermark_text(caption: str) -> str:
    raw = re.sub(r"^.*?(?:واترمارك|اكتب|كتبلي|نص على الصورة|علامه مائيه)\s*[:：]?\s*", "",
                 caption or "", flags=re.S)
    raw = re.sub(r"(?:على الصورة|ع الصورة).*$", "", raw)
    return " ".join(raw.split())[:60]


def is_empty(plan: dict) -> bool:
    return not (plan["ops"] or plan["factor"] > 0 or plan["width"] or plan["text"]
                or plan["filter"] or plan["rotate"] or plan["crop"])


# ------------------------------------------------------------------ التنفيذ

def apply_plan(data: bytes, plan: dict) -> tuple[bytes, dict]:
    """بيرجّع (bytes الصورة الجديدة, معلومات قبل/بعد)."""
    img = _rgb(_open(data))
    before = (img.width, img.height)
    if plan.get("width"):
        img = resize_width(img, plan["width"])
    elif plan.get("factor", 0) > 0:
        img = upscale(img, plan["factor"])
    if plan.get("crop"):
        img = crop_center(img, plan["crop"])
    if plan.get("rotate"):
        img = rotate(img, plan["rotate"])
    if "denoise" in plan["ops"]:
        img = denoise(img)
    if "brightness" in plan["ops"]:
        img = brightness(img, 1.15)
    if "contrast" in plan["ops"]:
        img = contrast(img, 1.15)
    if "saturation" in plan["ops"]:
        img = saturation(img, 1.25)
    if plan.get("filter"):
        img = filter_named(img, plan["filter"])
    if "gray" in plan["ops"]:
        img = grayscale(img)
    if "sharpen" in plan["ops"]:
        img = sharpen(img)
    if plan.get("text"):
        img = watermark(img, plan["text"])
    fmt = "PNG" if plan.get("format") == "png" else "JPEG"
    buffer = io.BytesIO()
    if fmt == "JPEG":
        img.save(buffer, format="JPEG", quality=92, optimize=True, progressive=True)
    else:
        img.save(buffer, format="PNG", optimize=True)
    out = buffer.getvalue()
    info = {"before": before, "after": (img.width, img.height), "bytes_before": len(data),
            "bytes_after": len(out), "format": fmt.lower(),
            "megapixels": round(img.width * img.height / 1_000_000, 2)}
    return out, info


def edit(data: bytes, caption: str) -> tuple[bytes, dict, dict]:
    """واجهة واحدة: يقرأ الطلب من الكابشن وينفّذ. يرجّع (bytes, info, plan)."""
    plan = parse(caption)
    if is_empty(plan):
        plan["ops"].append("sharpen")
        plan["factor"] = 2.0
    out, info = apply_plan(data, plan)
    return out, info, plan


def caption_line(info: dict, plan: dict) -> str:
    before_w, before_h = info["before"]
    after_w, after_h = info["after"]
    parts = [f"قبل: {before_w}×{before_h} · بعد: {after_w}×{after_h}"]
    if plan.get("asked_8k"):
        parts.append(HONEST_8K)
    return "\n".join(parts)


def safe_name(stem: str = "صورة", ext: str = "jpg") -> str:
    base = " ".join((stem or "").split())[:40] or "صورة"
    base = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", base).strip()
    return f"{base}-معدلة.{ext}"
