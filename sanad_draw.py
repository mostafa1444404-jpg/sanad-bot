"""توليد صور مجاني بدون أي مفتاح عبر Pollinations.ai.

الخدمة: https://image.pollinations.ai/prompt/<prompt>?width=&height=&nologo=true&model=flux
ملاحظة حقيقية: النسخة المجانية بتسمح بصورة واحدة كل ٤٥ ثانية لكل شبكة (IP)، وبترجّع
402 مع JSON فيه FREE_LIMIT. الموديول ده بيحوّل ده لسطر عربي واضح بدل ما يقع.
"""
from __future__ import annotations

import re
import urllib.parse

BASE = "https://image.pollinations.ai/prompt/"
FREE_COOLDOWN_SECONDS = 45
DEFAULT_WIDTH = 1024
DEFAULT_HEIGHT = 1024
MAX_SIDE = 1536

DRAW_HINTS = ("ارسملي", "ارسم ليّ", "ارسم لي", "ارسم", "صمملي صورة", "صمم لي صورة",
              "ولّد صورة", "ولد صورة", "اعملي صورة", "صورة لـ", "ارسملى", "draw me",
              "generate an image", "make an image")

LIMIT_LINE = ("الرسم المجاني مسموح بصورة واحدة كل ٤٥ ثانية على السيرفر كله، "
              "وواحد سبقك دلوقتي. جرّب بعد {seconds} ثانية وأنا أرسملّك على طول.")
FAIL_LINE = "مش قادر أوصل لخدمة الرسم دلوقتي. جرّب تاني بعد شوية."


def wants_draw(text: str) -> str | None:
    """لو الرسالة طلب رسم، يرجّع الوصف. None يعني مش طلب رسم."""
    raw = " ".join((text or "").split())
    low = raw.casefold()
    if not any(h.casefold() in low for h in DRAW_HINTS):
        return None
    prompt = raw
    for hint in sorted(DRAW_HINTS, key=len, reverse=True):
        prompt = re.sub(re.escape(hint), " ", prompt, flags=re.I)
    prompt = re.sub(r"^(?:يا سند|سند|لو سمحت|من فضلك)\s*", "", prompt.strip(), flags=re.I)
    prompt = re.sub(r"^(?:صورة|صوره|رسمة|رسمه)\s+(?:عن|لـ|ل)\s*", "", prompt, flags=re.I)
    prompt = re.sub(r"(?:بمقاس|مقاس|بحجم|حجم)\s*\d{3,4}\s*[x×]\s*\d{3,4}", " ", prompt, flags=re.I)
    prompt = re.sub(r"\b\d{3,4}\s*[x×]\s*\d{3,4}\b", " ", prompt)
    prompt = " ".join(prompt.split()).strip(" :،.-")
    return prompt or None


def size_from(text: str) -> tuple[int, int]:
    """بيقرأ المقاس من الكلام: «٩٠٠×٦٠٠» أو «عريضة» أو «طولية»."""
    low = (text or "").casefold()
    m = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", low)
    if m:
        width, height = int(m.group(1)), int(m.group(2))
    elif any(h in low for h in ("طولية", "طوليه", "بورتريه", "portrait")):
        width, height = 768, 1024
    elif any(h in low for h in ("عريضة", "عريضه", "لاندسكيب", "landscape")):
        width, height = 1024, 768
    else:
        width, height = DEFAULT_WIDTH, DEFAULT_HEIGHT
    width = max(256, min(MAX_SIDE, width))
    height = max(256, min(MAX_SIDE, height))
    return width, height


def build_url(prompt: str, width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT,
              model: str = "flux") -> str:
    clean = " ".join((prompt or "").split())[:400] or "a nice picture"
    query = urllib.parse.urlencode({
        "width": width, "height": height, "nologo": "true", "model": model,
    })
    return BASE + urllib.parse.quote(clean) + "?" + query


def retry_after(body: bytes | str) -> int:
    """بيقرأ عدد الثواني من رسالة FREE_LIMIT. افتراضيًا ٤٥."""
    text = body.decode("utf-8", "ignore") if isinstance(body, bytes) else (body or "")
    m = re.search(r"[Rr]etry after\s*(\d+)", text)
    if m:
        return max(5, min(120, int(m.group(1))))
    return FREE_COOLDOWN_SECONDS


def is_free_limit(status: int, body: bytes | str) -> bool:
    text = body.decode("utf-8", "ignore") if isinstance(body, bytes) else (body or "")
    return status == 402 or "FREE_LIMIT" in text


def is_image(content_type: str, data: bytes) -> bool:
    if not (content_type or "").lower().startswith("image/"):
        return False
    return data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"
