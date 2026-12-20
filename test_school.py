"""فحص وضع الطالب: التوجيه لكل نوع، وإن مفيش توجيه غلط للكلام العادي."""
import bot

CASES = [
    ("حل المسألة: عربية بسرعة 20 م/ث وقفت في 4 ثواني، احسب العجلة", "solve"),
    ("اثبت أن مجموع زوايا المثلث 180", "solve"),
    ("امتحني في الضوء والانعكاس", "quiz"),
    ("اختبرني في قواعد الإنجليزي", "quiz"),
    ("عايز جدول مذاكرة، عندي 5 أيام و3 ساعات", "schedule"),
    ("اشرحلي درس الضغط الجوي", "explain"),
    ("اكتبلي برجراف عن التلوث", "essay"),
    ("صححلي الكلام ده: I go to school yesterday", "essay"),
    ("ازيك يا سند", None),
    ("احسب 12*30", None),
    ("اعمل ملف وورد عن القهوة", None),
    ("ترجم ده للإنجليزي", None),
]

bad = []
for text, want in CASES:
    route = bot.school_route(text)
    got = route[0] if route else None
    if got != want:
        bad.append((text, want, got))
    print(("OK  " if got == want else "FAIL"), text[:44], "->", got, "(متوقع", want, ")")

assert not bad, bad
for text, want in CASES:
    if not want:
        continue
    name, system, prompt, cap, deep = bot.school_route(text)
    assert system.strip() and prompt.strip() and 500 <= cap <= 3000, (name, cap)
    assert isinstance(deep, bool), name

for name in ("SOLVE_SYSTEM", "QUIZ_SYSTEM", "SCHEDULE_SYSTEM", "EXPLAIN_SYSTEM", "ESSAY_SYSTEM", "PAGE_PACK_SYSTEM"):
    assert getattr(bot, name).strip(), name

print("school ok: %d routes" % len({w for _t, w in CASES if w}))
