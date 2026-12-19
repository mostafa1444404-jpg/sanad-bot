"""راوتر النوايا: يعرف نوع الرسالة من غير موديل.

القاعدة الأساسية: التحيات والكلام العادي بيروحوا للموديل يرد زي إنسان.
سؤال التوضيح آخر حل، وبس لو الرسالة كلمة واحدة مفيهاش أي معنى أصلاً.
"""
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

# تحيات وكلام عادي: كل دي بتروح للموديل يرد زي الصاحب، مش سؤال توضيح
GREETINGS = (
    "ازيك", "ازيك يا صاحبي", "ازيك يا سند", "إزيك", "ازيكم",
    "عامل ايه", "عامل اي", "عامل إيه", "عامله ايه", "عاملين ايه", "عامل ايه يا صاحبي",
    "اخبارك", "اخبارك ايه", "أخبارك", "ايه الاخبار", "إيه الأخبار", "ايه اخبارك",
    "اخبار الدنيا", "الدنيا عامله ايه", "الدنيا ايه",
    "صباح الخير", "صباح الفل", "صباح النور", "مساء الخير", "مساء الفل", "مساء النور",
    "تصبح على خير", "تصبح علي خير", "صباحو",
    "وحشتني", "وحشني", "اشتقتلك",
    "السلام عليكم", "سلام", "سلامو عليكم", "هاي", "هلا", "اهلا", "أهلا", "اهلا وسهلا",
    "مرحبا", "مرحباً", "يا هلا", "نورت", "منور",
    "ايه الجديد", "إيه الجديد", "في ايه جديد", "ايه الاخبار الجديده",
    "ايه يا عم", "مالك", "انت مين", "انت مين يا سند", "بتعمل ايه", "انت فين",
    "كله تمام", "تمام", "ماشي", "خلاص", "اوكي", "أوكي", "اوك", "يلا",
    "تسلم", "تسلم ايدك", "شكرا", "شكراً", "متشكر", "شكرا يا سند", "جزاك الله خير",
    "نايم", "صاحي", "انت صاحي", "انت نايم", "صباح الخير يا سند",
    "ايه رايك", "إيه رأيك", "ايه رأيك في القهوة", "إيه رأيك في القهوة",
    "عامل اي يا صاحبي", "اخبارك يا صاحبي", "ازيك عامل ايه",
)

# كلمات مفردة عادية: لو جت لوحدها مش «رسالة غامضة»
SINGLE_WORDS = {"تمام", "ماشي", "خلاص", "اوكي", "اوك", "يلا", "شكرا", "متشكر", "تسلم",
                "سلام", "هاي", "هلا", "اهلا", "مرحبا", "نورت", "منور", "نايم", "صاحي",
                "مالك", "ايه", "إيه", "ليه", "ازاي", "فين", "مين", "امتى", "كام"}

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

_TASHKEEL = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_NOT_WORD = re.compile(r"[^\w\s]+", re.UNICODE)


def _norm(text: str) -> str:
    """تطبيع عربي: شيل التشكيل والتطويل، ووحّد الألف والياء والتاء المربوطة، وشيل الرموز."""
    low = (text or "").casefold()
    low = _TASHKEEL.sub("", low)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ى", "ي"),
                 ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        low = low.replace(a, b)
    low = _NOT_WORD.sub(" ", low)
    return " ".join(low.split())


_GREETINGS_NORM = {_norm(g) for g in GREETINGS}
_GREETING_STARTS = {g.split()[0] for g in _GREETINGS_NORM if g.split()}
_SINGLE_NORM = {_norm(w) for w in SINGLE_WORDS}


def is_small_talk(text: str) -> bool:
    """تحية أو كلام عادي قصير؟ (كل دي بتروح للموديل يرد زي إنسان.)"""
    low = _norm(text)
    if not low:
        return False
    words = low.split()
    if low in _GREETINGS_NORM or low in _SINGLE_NORM:
        return True
    # «ازيك يا صاحبي» / «صباح الخير يا سند»: أول كلمة تحية والباقي قصير
    if len(words) <= 6 and words[0] in _GREETING_STARTS:
        return True
    # تحية جوه جملة قصيرة: «السلام عليكم، اخبارك ايه»
    if len(words) <= 6 and any(g in low for g in _GREETINGS_NORM if " " in g):
        return True
    return False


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
    low = _norm(raw)
    if not low:
        return "unclear"
    if LINK_RE.search(raw):
        return "link"
    if any(h in raw for h in REMIND_HINTS):
        return "reminder"
    if any(h in raw for h in CODE_HINTS):
        return "code"
    if is_small_talk(raw):
        return "greeting"
    bare = low[2:] if low.startswith("ال") else low
    tools = {_norm(w) for w in TOOL_WORDS}
    if low in tools or bare in tools:
        return "tool"
    if any(h in raw for h in QUESTION_HINTS):
        return "question"
    words = low.split()
    if len(words) == 1 and len(words[0]) > 2:
        # كلمة واحدة مش معروفة ومش فيها أي معنى واضح — الحالة الوحيدة لسؤال التوضيح
        return "unclear"
    # أي كلام عادي تاني: للموديل برضه، مش سؤال توضيح
    return "question"


CLARIFY_LINE = ("معلش، الكلمة دي لوحدها مش واضحة ليّا 🙂 اكتبلي جملة صغيرة وأنا معاك، "
                "أو اسألني أي حاجة على طول.")


def needs_clarification(kind: str, text: str) -> str | None:
    """سؤال توضيح: آخر حل، وبس لكلمة واحدة مفيهاش أي معنى."""
    if kind != "unclear":
        return None
    clean = " ".join((text or "").split())
    if not clean:
        return "ابعتلي رسالتك وأنا أساعدك."
    tokens = _norm(clean).split()
    if len(tokens) != 1:
        return None
    token = tokens[0]
    if token in _GREETINGS_NORM or token in _SINGLE_NORM or len(token) <= 2:
        return None
    return CLARIFY_LINE
