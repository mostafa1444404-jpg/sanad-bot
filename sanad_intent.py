"""راوتر النوايا: يعرف نوع الرسالة من غير موديل، ويسأل سؤال توضيح واحد بس لو مش واضح."""
from __future__ import annotations

import re

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

LINK_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
CODE_HINTS = ("def ", "class ", "import ", "function ", "SELECT ", "```", "console.log",
              "Traceback", "npm ", "git ", "docker ", "<?php", "#include", "public static")
REMIND_HINTS = ("فكرني", "فكّرني", "ذكرني", "ذكّرني", "remind")
QUESTION_HINTS = ("ليه", "ازاي", "إزاي", "كام", "ايه", "إيه", "مين", "فين", "امتى", "إمتى",
                  "هل ", "اشرح", "اشرحلي", "قولي", "فسر", "معنى", "الفرق بين", "?"
                  , "؟")
GREETINGS = {"ازيك", "إزيك", "سلام", "السلام عليكم", "هاي", "hi", "hello", "صباح الخير",
             "مساء الخير", "اهلا", "أهلا", "هلا", "مرحبا", "مرحباً", "يا سند", "سند"}

TOOL_WORDS = ("حاسبة", "نسبة", "تحويل", "qr", "باسورد", "مؤقت", "وقت", "طقس", "عملة",
              "دولار", "جنيه", "يورو")

TOOL_HINT = ("عندي أدوات جاهزة: «احسب 12+30» · «نسبة 25 من 200» · «10 كلم الى متر» · "
             "«الساعة كام في دبي» · «الطقس في القاهرة» · «100 دولار بكام جنيه» · "
             "«qr <نص>» · «باسورد 20» · «مؤقت 5 دقايق» · «عد كلمات: <نص>».")

KIND_LABELS = {
    "link": "رابط", "image": "صورة", "pdf": "PDF", "voice": "صوت", "code": "كود",
    "reminder": "تذكير", "question": "سؤال", "greeting": "تحية", "tool": "أداة",
    "unclear": "مش واضح",
}


def detect(text: str, has_photo: bool = False, has_document: bool = False,
           is_pdf: bool = False, has_voice: bool = False) -> str:
    """نوع الرسالة كسلسلة واحدة من KIND_LABELS."""
    if has_document and is_pdf:
        return "pdf"
    if has_photo:
        return "image"
    if has_document:
        return "pdf" if is_pdf else "image"
    if has_voice:
        return "voice"
    raw = (text or "").translate(DIGITS).strip()
    low = raw.casefold()
    if not raw:
        return "unclear"
    if LINK_RE.search(raw):
        return "link"
    if any(h in raw for h in REMIND_HINTS):
        return "reminder"
    if any(h in raw for h in CODE_HINTS):
        return "code"
    words = raw.split()
    first = words[0].casefold() if words else ""
    if low in GREETINGS or first in GREETINGS:
        return "greeting"
    if len(words) <= 4 and any(g in low for g in GREETINGS if len(g) > 2):
        return "greeting"
    bare = low[2:] if low.startswith("ال") else low
    tools = {w.casefold() for w in TOOL_WORDS}
    if low in tools or bare in tools:
        return "tool"
    if any(h in raw for h in QUESTION_HINTS):
        return "question"
    if len(words) <= 2 and not any(h in raw for h in QUESTION_HINTS):
        return "unclear"
    return "question"


CLARIFY_LINE = ("مش فاهم قصدك بالظبط من «{text}». تقصد تسأل سؤال، ولا عايز حاجة أعملها؟ "
                "اكتبلي جملة قصيرة وأنا أبدأ.")


def needs_clarification(kind: str, text: str) -> str | None:
    """سؤال توضيح واحد بس — للرسايل اللي مش واضحة فعلًا."""
    if kind != "unclear":
        return None
    clean = " ".join((text or "").split())[:40]
    if not clean:
        return "ابعتلي رسالتك وأنا أساعدك."
    return CLARIFY_LINE.format(text=clean)
