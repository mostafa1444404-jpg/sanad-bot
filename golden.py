#!/usr/bin/env python3
"""القايمة الذهبية: جمل مصرية حقيقية على كل ميزة، وبتتأكد إنها بتروح للمكان الصح.

- الفحص المحلي: بيستورد bot ويشوف قرار الراوتر لكل جملة (بدون شبكة).
- الفحص الحي: بينده بروب الخدمة الحقيقية (/route أو /replytest) ويقارن الرد الفعلي.

الاستخدام:
    python3 golden.py            # محلي + حي
    python3 golden.py --local    # محلي بس
"""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "dummy:golden")
sys.path.insert(0, str(Path(__file__).parent))

import bot  # noqa: E402

BASE = os.getenv("SANAD_BASE_URL", "https://sanad-token-check.onrender.com")
KEY_FILE = Path("/tmp/selftest_key.txt")
KEY = KEY_FILE.read_text().strip() if KEY_FILE.exists() else os.getenv("SANAD_SELFTEST_KEY", "")


def _get(path: str, timeout: int = 120) -> str:
    sep = "&" if "?" in path else "?"
    url = f"{BASE}{path}{sep}key={KEY}"
    req = urllib.request.Request(url, headers={"User-Agent": "sanad-golden"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


# ------------------------------------------------------------------ الفحص المحلي

def route_of(text: str) -> str:
    """إيه اللي هيشتغل فعلاً على الجملة دي (نفس ترتيب on_text)."""
    user = type("U", (), {"id": 5550001})()
    try:
        if bot.voice_wanted(text):
            return "voice"
        if bot.wants_new_features(text):
            return "new_features"
        if bot._wants_menu(text):
            return "menu"
        if bot._wants_song(text):
            return "song"
        if bot._wants_download(text):
            return "download"
        if bot.watch_intent(text):
            return "watch"
        if bot.wants_audio_summary(text):
            return "audio_summary"
        if bot.coding_wanted(text):
            return "coding"
        if bot.research_topic(text):
            return "research"
        if bot._weather_city(text) is not None:
            return "weather"
        if bot.prayer_alert_intent(text) is not None:
            return "prayer_alert"
        if bot.prayer_city(text) is not None:
            return "prayer"
        if bot.gold_wanted(text):
            return "gold"
        if bot.rain_alert_intent(text) is not None:
            return "rain_alert"
        if bot.emergency_wanted(text):
            return "emergency"
        if bot.first_aid_topic(text):
            return "firstaid"
        if bot.egp_calc(text):
            return "egp_calc"
        if bot.daily_tools.currency_query(text):
            return "currency"
        if bot.daily_tools.weather_city(text) is not None:
            return "weather"
        if text.strip().startswith("/tr"):
            return "command"
        if bot.wants_translate(text):
            return "translate"
        if bot._wants_note(text):
            return "note"
        if bot._wants_reminder(text):
            return "reminder"
        if bot.games_reply(text, 900000 + (hash(text) % 90000), user.id, False):
            return "game"
        if bot._call_wanted(text):
            return "call"
        if bot._hotel_wanted(text):
            return "hotel"
        if bot.wants_ocr(text):
            return "ocr"
        if bot.daily_tools.handle(text):
            return "tool"
        return "model"
    except Exception as exc:  # noqa: BLE001
        return "error:" + type(exc).__name__


CASES = [
    # (المجموعة، الجملة، اللي المفروض يحصل محليًا، بروب حي أو None)
    ("شات", "ازيك يا سند", "model", "reply"),
    ("شات", "صباح الخير", "model", "reply"),
    ("شات", "شكرًا يا سند", "model", "reply"),
    ("شات", "عامل ايه النهاردة", "model", "reply"),
    ("شات", "البوست ده حلو كده؟", "model", "reply"),
    ("طقس", "الطقس اي", "weather", "route"),
    ("طقس", "الجو عامل ايه النهاردة", "weather", "route"),
    ("طقس", "محافظه كفر الشيخ الطقس اي", "weather", "route"),
    ("طقس", "الدنيا هتمطر بكرة؟", "weather", "route"),
    ("طقس", "الطقس في اسكندرية", "weather", "route"),
    ("صلاة", "مواقيت الصلاة", "prayer", "route"),
    ("صلاة", "الصلاة فين", "prayer", "route"),
    ("صلاة", "نبهني قبل الأذان بـ10 دقايق", "prayer_alert", "route"),
    ("فلوس", "الدهب كام النهاردة", "gold", "route"),
    ("فلوس", "بكام الدولار", "currency", "route"),
    ("فلوس", "100 دولار بكام جنيه", "currency", "route"),
    ("حاسبة", "احسب 12*30", "tool", "route"),
    ("حاسبة", "نسبة 25 من 200", "tool", "route"),
    ("حاسبة", "10 كلم الى متر", "tool", "route"),
    ("حاسبة", "احسبلي 3500 + 1200 جنيه", "egp_calc", "route"),
    ("ترجمة", "ترجم للفرنساوي انا جعان", "translate", "route"),
    ("ترجمة", "/tr en أنا جعان", "command", None),
    ("صورة", "استخرج النص من الصورة", "ocr", None),
    ("بحث", "اعملي تقرير عن أسعار البنزين في مصر", "research", "route"),
    ("مراقبة", "راقب سعر الدهب", "watch", "route"),
    ("صوت", "اعملي ملخص صوتي للمقال ده", "audio_summary", "route"),
    ("برمجة", "اكتبلي كود بايثون يجمع رقمين", "coding", "route"),
    ("ملفات", "حول الـPDF لوورد", "model", None),
    ("تسلية", "خمن الرقم", "game", "route"),
    ("تنظيم", "فكرني بعد ساعتين أشرب ميه", "reminder", "route"),
    ("تنظيم", "نوتة: أشتري لبن", "note", "route"),
    ("موسيقى", "شغل أغنية لمحمد منير", "song", "route"),
    ("مش مدعوم", "كلم ماما تليفون", "call", "route"),
    ("مش مدعوم", "احجز لي فندق في الغردقة", "hotel", "route"),
    ("مش مدعوم", "اشتري لي آيفون 17", "model", "reply"),
    ("جديد", "اي الي نزل فيك جديد", "new_features", "route"),
    ("جديد", "مميزاتك ايه", "new_features", "route"),
    ("جديد", "بتعمل ايه", "new_features", "route"),
    ("منيو", "المميزات", "menu", "route"),
    ("EN", "weather in London", "weather", "route"),
    ("EN", "prayer times in Istanbul", "prayer", "route"),
    ("EN", "gold price today", "gold", "route"),
    ("EN", "translate to French: I am hungry", "translate", "route"),
    ("EN", "write me a research report about electric cars", "research", "route"),
    ("غامض", "ظبطلي كده", "model", None),
    ("غامض", "هات لي حاجة تفرحني", "model", None),
    ("غامض", "عايز أعمل حاجة في حياتي ومش عارف أبدأ منين", "model", None),
    ("غامض", "الدنيا بقت صعبة صح؟", "model", None),
    ("غامض", "شوفلي موضوع كده وخليني أفهمه", "model", None),
]


def run_local() -> list:
    rows = []
    for group, text, expected, _live in CASES:
        got = route_of(text)
        rows.append((group, text, expected, got, got == expected))
    return rows


def run_live(rows: list) -> list:
    """بينده الخدمة الحقيقية لكل جملة ليها بروب، ويرجّع الرد الفعلي."""
    out = []
    route_texts = [t for _g, t, _e, live in CASES if live == "route"]
    reply_texts = [t for _g, t, _e, live in CASES if live == "reply"]
    route_body = ""
    for start in range(0, len(route_texts), 4):
        chunk = route_texts[start:start + 4]
        query = "&".join("text=" + urllib.parse.quote(t) for t in chunk)
        route_body += _get("/route?" + query) + "\n"
    reply_body = ""
    if reply_texts:
        query = "&".join("q=" + urllib.parse.quote(t) for t in reply_texts[:6])
        reply_body = _get("/replytest?" + query)
    # نستخرج الرد لكل سؤال من نص البروب
    blocks = {}
    current = None
    for line in route_body.splitlines():
        if line.startswith("Q: "):
            current = line[3:].strip()
            blocks[current] = []
        elif current and (line.startswith("A") or line.startswith("chat=")):
            blocks[current].append(line)
    reply_blocks = {}
    current = None
    for line in reply_body.splitlines():
        if line.startswith("Q: "):
            current = line[3:].strip()
            reply_blocks[current] = []
        elif current:
            reply_blocks[current].append(line)
    for group, text, expected, live in CASES:
        if live == "route":
            body = "\n".join(blocks.get(text, []))
            ok = (bool(body) and "مش لاقي مدينة اسمها" not in body and "error=" not in body
                  and "مش من الحالات دي" not in body)
            out.append((group, text, expected, body[:120].replace("\n", " ⏎ ") or "—", ok))
        elif live == "reply":
            body = "\n".join(reply_blocks.get(text, []))
            ok = bool(body.strip())
            if ok and bot._short_chat(text):
                answer = body.split("A[", 1)[-1].split("]: ", 1)[-1]
                ok = len([ln for ln in answer.split(" ⏎ ") if ln.strip()]) <= 3
            out.append((group, text, expected, body[:120].replace("\n", " ⏎ ") or "—", ok))
    return out


def run_probes() -> list:
    """بروبات الميزات اللي ملهاش جملة: الشخصية والتقويم — لازم ترجع أرقام حقيقية."""
    rows = []
    try:
        body = _get("/personaprobe", timeout=60).strip()
    except Exception as exc:  # noqa: BLE001
        body = "error=%s" % type(exc).__name__
    ok = ("saved=" in body and "read_back=" in body and "prompt_grew=1" in body
          and "persona_error=" not in body)
    rows.append(("شخصية", "/personaprobe", "prompt_grew=1", body.replace("\n", " ⏎ ")[:120], ok))
    try:
        body = _get("/icsprobe", timeout=60).strip()
    except Exception as exc:  # noqa: BLE001
        body = "error=%s" % type(exc).__name__
    ok = ("parsed=1" in body and "has_event=" in body and "ics_error=" not in body)
    rows.append(("تقويم", "/icsprobe", "parsed=1", body[:120], ok))
    try:
        body = _get("/memtest20", timeout=180).strip()
    except Exception as exc:  # noqa: BLE001
        body = "error=%s" % type(exc).__name__
    ok = body.startswith("memtest20 hits=") and "memtest20_error" not in body
    rows.append(("ذاكرة", "/memtest20", "hits=x/3", body[:160], ok))
    try:
        body = _get("/vagueprobe", timeout=180).strip()
    except Exception as exc:  # noqa: BLE001
        body = "error=%s" % type(exc).__name__
    ok = body.count("=>") >= 5 and "vagueprobe_error" not in body
    rows.append(("غامض", "/vagueprobe", "5 ردود", body[:200].replace("\n", " ⏎ "), ok))
    return rows


def main() -> int:
    rows = run_local()
    failed = [row for row in rows if not row[4]]
    print("=== محلي: %d حالة، %d فشل ===" % (len(rows), len(failed)))
    for group, text, expected, got, ok in rows:
        print("%s | %-12s | %-28s | متوقع=%-12s | طلع=%s" % (
            "PASS" if ok else "FAIL", group, text, expected, got))
    live_rows = []
    if "--local" not in sys.argv and KEY:
        live_rows = run_live(rows) + run_probes()
        live_failed = [row for row in live_rows if not row[4]]
        print("\n=== حي: %d حالة، %d فشل ===" % (len(live_rows), len(live_failed)))
        for group, text, expected, body, ok in live_rows:
            print("%s | %-12s | %-28s | %s" % ("PASS" if ok else "FAIL", group, text, body))
        failed += live_failed
    total = len(rows) + len(live_rows)
    print("\nالإجمالي: %d فحص، %d فشل" % (total, len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
