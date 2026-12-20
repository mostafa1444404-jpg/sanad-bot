"""أدوات يومية بدون أي مفتاح ولا موديل: حاسبة، نسبة، وحدات، وقت الدول، QR، باسورد، عدّ كلمات، مؤقت.

كل دالة بترجّع نص عربي جاهز للإرسال، أو None لو الرسالة مش من نوعها.
الوحدة دي مش بتعمل أي اتصال شبكة — الاختبار بيشتغل أوفلاين بالكامل.
"""
from __future__ import annotations

import ast
import math
import operator
import re
import secrets
import string
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

ARABIC_CITIES = {
    "القاهرة": "Africa/Cairo", "مصر": "Africa/Cairo", "الاسكندرية": "Africa/Cairo",
    "الرياض": "Asia/Riyadh", "السعودية": "Asia/Riyadh", "جدة": "Asia/Riyadh",
    "دبي": "Asia/Dubai", "الامارات": "Asia/Dubai", "أبوظبي": "Asia/Dubai",
    "الدوحة": "Asia/Qatar", "قطر": "Asia/Qatar",
    "الكويت": "Asia/Kuwait", "البحرين": "Asia/Bahrain", "مسقط": "Asia/Muscat",
    "عمان": "Asia/Amman", "الاردن": "Asia/Amman", "بيروت": "Asia/Beirut",
    "بغداد": "Asia/Baghdad", "الخرطوم": "Africa/Khartoum",
    "تونس": "Africa/Tunis", "الجزائر": "Africa/Algiers",
    "الدار البيضاء": "Africa/Casablanca", "المغرب": "Africa/Casablanca",
    "طرابلس": "Africa/Tripoli", "اسطنبول": "Europe/Istanbul", "تركيا": "Europe/Istanbul",
    "لندن": "Europe/London", "باريس": "Europe/Paris", "برلين": "Europe/Berlin",
    "امريكا": "America/New_York", "نيويورك": "America/New_York",
    "لوس انجلوس": "America/Los_Angeles", "كندا": "America/Toronto",
    "طوكيو": "Asia/Tokyo", "اليابان": "Asia/Tokyo",
    "سيدني": "Australia/Sydney", "استراليا": "Australia/Sydney",
    "دلهي": "Asia/Kolkata", "الهند": "Asia/Kolkata",
    "باكستان": "Asia/Karachi", "جاكرتا": "Asia/Jakarta", "ماليزيا": "Asia/Kuala_Lumpur",
}

# وحدات: اسم عربي -> (نوع, معامل للوحدة الأساسية)
UNITS = {
    "متر": ("طول", 1.0), "م": ("طول", 1.0),
    "كيلومتر": ("طول", 1000.0), "كم": ("طول", 1000.0), "كلم": ("طول", 1000.0),
    "كلمتر": ("طول", 1000.0),
    "سنتيمتر": ("طول", 0.01), "سم": ("طول", 0.01),
    "مليمتر": ("طول", 0.001), "مم": ("طول", 0.001),
    "ميل": ("طول", 1609.344), "قدم": ("طول", 0.3048), "بوصة": ("طول", 0.0254),
    "كيلوجرام": ("وزن", 1.0), "كجم": ("وزن", 1.0), "كيلو": ("وزن", 1.0),
    "جرام": ("وزن", 0.001), "جم": ("وزن", 0.001),
    "طن": ("وزن", 1000.0), "باوند": ("وزن", 0.45359237), "رطل": ("وزن", 0.45359237),
    "أونصة": ("وزن", 0.0283495),
    "لتر": ("حجم", 1.0), "مللي": ("حجم", 0.001), "جالون": ("حجم", 3.785411784),
    "جيجا": ("بيانات", 1024.0), "ميجا": ("بيانات", 1.0), "كيلوبايت": ("بيانات", 1 / 1024),
    "جيجابايت": ("بيانات", 1024.0), "ميجابايت": ("بيانات", 1.0),
    "كيلو بايت": ("بيانات", 1 / 1024),
}

OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _norm(text: str) -> str:
    return (text or "").translate(DIGITS).strip()


def _num(value: float) -> str:
    if value == int(value):
        return f"{int(value):,}"
    out = f"{value:,.4f}".rstrip("0").rstrip(".")
    return out


# ------------------------------------------------------------------ حاسبة

def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ValueError("قيمة غير مسموحة")
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, (ast.Pow, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("قسمة على صفر")
        result = OPS[type(node.op)](left, right)
        if abs(result) > 1e15:
            raise ValueError("الرقم كبير أوي")
        return result
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval_node(node.operand))
    raise ValueError("تعبير غير مسموح")


CALC_RE = re.compile(r"^[\d\s+\-*/().,%^]+$")


def calculator(text: str) -> str | None:
    raw = _norm(text)
    body = raw.replace("احسب", "").replace("=", "").replace("×", "*").replace("÷", "/")
    body = body.replace("^", "**").replace("%", "/100").strip()
    if not body or not CALC_RE.match(_norm(text).replace("احسب", "").replace("=", "")):
        return None
    if not re.search(r"\d", body) or not re.search(r"[+\-*/]", body):
        return None
    try:
        value = _eval_node(ast.parse(body, mode="eval"))
    except Exception:  # noqa: BLE001
        return None
    return f"الناتج: {_num(value)}"


# ------------------------------------------------------------------ نسبة

PCT_RE = re.compile(r"(نسبة|نسبه|في المية|%)\s*([\d.]+)\s*(?:%|في المية)?\s*(?:من|من أصل|of)?\s*([\d.]+)")
# «نسبة ٢٥ من ٢٠٠» معناها ٢٥٪ من ٢٠٠ = ٥٠
PCT_OF_RE = re.compile(r"(?:نسبة|نسبه|نسبه مئويه)\s*([\d.]+)\s*(?:%|في المية)?\s*من\s*([\d.]+)")
# «٢٥ من ٢٠٠ كام في المية» معناها النسبة = ١٢.٥٪
PCT_RATIO_RE = re.compile(r"([\d.]+)\s*(?:من|من أصل)\s*([\d.]+)\s*(?:كام|كم|يساوي)?\s*(?:في المية|%)")
# «٢٥٪ من ٢٠٠» معناها ٥٠
PCT_TAKE_RE = re.compile(r"([\d.]+)\s*(?:%|في المية)\s*من\s*([\d.]+)")


def percentage(text: str) -> str | None:
    raw = _norm(text)
    ratio = PCT_RATIO_RE.search(raw)
    if ratio:
        part, whole = float(ratio.group(1)), float(ratio.group(2))
        if whole == 0:
            return "مينفعش أحسب نسبة من صفر."
        return f"{_num(part)} من {_num(whole)} = {_num(part / whole * 100)}٪"
    of = PCT_OF_RE.search(raw)
    if of:
        pct, whole = float(of.group(1)), float(of.group(2))
        return f"{_num(pct)}٪ من {_num(whole)} = {_num(pct * whole / 100)}"
    take = PCT_TAKE_RE.search(raw)
    if take:
        pct, whole = float(take.group(1)), float(take.group(2))
        return f"{_num(pct)}٪ من {_num(whole)} = {_num(pct * whole / 100)}"
    m = PCT_RE.search(raw)
    if m:
        part, whole = float(m.group(2)), float(m.group(3))
        if whole == 0:
            return "مينفعش أحسب نسبة من صفر."
        return f"{_num(part)} من {_num(whole)} = {_num(part / whole * 100)}٪"
    return None


# ------------------------------------------------------------------ وحدات

CONV_RE = re.compile(r"([\d.]+)\s*([^\d\s]+(?:\s[^\d\s]+)?)\s*(?:الى|إلى|لـ|في|to)\s*([^\d\s]+(?:\s[^\d\s]+)?)")


def convert(text: str) -> str | None:
    raw = _norm(text).replace("كم يساوي", "").replace("حوّل", "").replace("حول", "")
    # «5 كلم لمتر»: اللام ملزوقة بالوحدة، فنفصلها عشان CONV_RE يشوفها
    raw = re.sub(r"\sل([\u0621-\u064A]+)",
                 lambda mm: (" لـ " + mm.group(1)) if mm.group(1) in UNITS else mm.group(0), raw)
    m = CONV_RE.search(raw)
    if not m:
        return None
    value = float(m.group(1))
    src, dst = m.group(2).strip(), m.group(3).strip()

    def temp_unit(name: str, other_raw: str) -> str | None:
        if "سيلزيوس" in name or "مئوي" in name or name.lower() == "c":
            return "C"
        if "فهرنهايت" in name or name.lower() == "f":
            return "F"
        if name in {"درجة", "درجه", "درجات"}:
            if "فهرنهايت" in other_raw:
                return "F"
            return "C"
        return None

    ts, td = temp_unit(src, raw), temp_unit(dst, raw)
    if ts and td:
        if ts == td:
            return f"{_num(value)} — نفس الوحدة، مفيش تحويل."
        if ts == "C":
            return f"{_num(value)} سيلزيوس = {_num(value * 9 / 5 + 32)} فهرنهايت"
        return f"{_num(value)} فهرنهايت = {_num((value - 32) * 5 / 9)} سيلزيوس"
    if src not in UNITS or dst not in UNITS:
        return None
    kind_src, factor_src = UNITS[src]
    kind_dst, factor_dst = UNITS[dst]
    if kind_src != kind_dst:
        return f"مينفعش أحوّل {src} لـ{dst} — دول مش من نفس النوع."
    return f"{_num(value)} {src} = {_num(value * factor_src / factor_dst)} {dst}"


# ------------------------------------------------------------------ وقت الدول

def _city_zone(name: str) -> str | None:
    name = name.strip()
    return ARABIC_CITIES.get(name)


def world_time(text: str) -> str | None:
    raw = _norm(text)
    if "الساعة" not in raw and "الوقت" not in raw and "توقيت" not in raw:
        return None
    diff = "فرق" in raw
    cities = [c for c in ARABIC_CITIES if c in raw]
    if not cities:
        return None
    seen, picks = set(), []
    for city in sorted(cities, key=len, reverse=True):
        zone = ARABIC_CITIES[city]
        if zone in seen:
            continue
        seen.add(zone)
        picks.append((city, zone))
        if len(picks) == 2:
            break
    now_utc = datetime.now(ZoneInfo("UTC"))
    lines = []
    for city, zone in picks:
        local = now_utc.astimezone(ZoneInfo(zone))
        lines.append(f"{city}: {local.strftime('%I:%M %p').lstrip('0')} ({local.strftime('%d/%m')})")
    if diff and len(picks) == 2:
        a = now_utc.astimezone(ZoneInfo(picks[0][1])).utcoffset()
        b = now_utc.astimezone(ZoneInfo(picks[1][1])).utcoffset()
        hours = (b - a).total_seconds() / 3600
        if hours == 0:
            return "\n".join(lines) + "\nمفيش فرق في التوقيت بينهم."
        who = picks[0][0] if hours > 0 else picks[1][0]
        return "\n".join(lines) + f"\n{who} متقدم بـ{_num(abs(hours))} ساعة."
    return "\n".join(lines)


# ------------------------------------------------------------------ QR

QR_RE = re.compile(r"(qr|كيو ?ار|كود ?qr)\s*(?:لـ|ل|:)?\s*(.+)$", re.I)


def qr_link(text: str) -> str | None:
    m = QR_RE.search(_norm(text))
    if not m:
        return None
    data = m.group(2).strip()
    if not data:
        return None
    from urllib.parse import quote
    return ("https://api.qrserver.com/v1/create-qr-code/?size=400x400&data="
            + quote(data, safe=""))


def qr_read(text: str) -> str | None:
    if re.search(r"(اقرا|اقرأ|read)\s*(ال)?qr", _norm(text), re.I):
        return ("قراءة كود QR من صورة هتيجي في المرحلة الجاية — محتاجة مكتبة قراءة "
                "مش موجودة على الاستضافة المجانية دلوقتي.")
    return None


# ------------------------------------------------------------------ باسورد

def password(text: str) -> str | None:
    raw = _norm(text)
    if not re.search(r"(باسورد|password|كلمة سر|كلمه سر|كلمة مرور)", raw, re.I):
        return None
    m = re.search(r"(\d{1,3})", raw)
    length = int(m.group(1)) if m else 16
    length = max(8, min(64, length))
    alphabet = string.ascii_letters + string.digits + "!@#$%&*?-"
    while True:
        candidate = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in candidate) and any(c.isupper() for c in candidate)
                and any(c.isdigit() for c in candidate)
                and any(c in "!@#$%&*?-" for c in candidate)):
            break
    return f"باسورد {length} حرف:\n{candidate}\nمتحفظهوش في الشات — انسخه في مكان آمن."


# ------------------------------------------------------------------ عدّ كلمات

def word_count(text: str) -> str | None:
    raw = _norm(text)
    if not re.search(r"(عدّ|عد|كام)\s*(كلمة|كلمه|كلمات)", raw):
        return None
    body = re.sub(r"^.*?(كلمة|كلمه|كلمات)\s*:?\s*", "", raw, flags=re.S)
    if not body.strip():
        return "ابعت النص بعد الأمر وأنا أعدّه: «عد كلمات: <النص>»."
    words = len(re.findall(r"\S+", body))
    chars = len(body.replace(" ", "").replace("\n", ""))
    return f"الكلمات: {words} · الحروف (من غير مسافات): {chars} · الأسطر: {len(body.splitlines())}"


# ------------------------------------------------------------------ مؤقت

TIMER_RE = re.compile(r"(?:مؤقت|تايمر|timer)\s*(\d{1,3})\s*(ثانية|ثانيه|ث|دقيقة|دقيقه|د|ساعة|ساعه|س)?", re.I)


def timer_seconds(text: str) -> int | None:
    m = TIMER_RE.search(_norm(text))
    if not m:
        return None
    value = int(m.group(1))
    unit = (m.group(2) or "دقيقة").strip()
    if unit.startswith("ث"):
        return max(1, min(3600, value))
    if unit.startswith("س"):
        return max(60, min(6 * 3600, value * 3600))
    return max(60, min(6 * 3600, value * 60))


BUDGET_HAVE = re.compile(r"(?:معايا|معي|عندي)\s*([\d.]+)\s*(?:جنيه|جنية|ج|ريال|دولار)?")
BUDGET_SPENT = re.compile(r"(?:صرفت|دفعت|اتصرفت|خلصت)\s*([\d.]+)")
BUDGET_BUY = re.compile(r"(?:اشتري|اشترى|هشتري|عايز اشتري)\s*([\d.]+)\s*(?:حاجات|حاجة|شغلات|قطع)?\s*(?:الواحدة|كل واحدة)?\s*(?:بـ?|ب|في)\s*([\d.]+)")


def budget(text: str) -> str | None:
    """«معايا ٢٠٠ وصرفت ٤٥ وعايز اشتري ٣ حاجات ب ٤٠» -> الباقي، بحساب خطوة خطوة."""
    raw = _norm(text)
    have = BUDGET_HAVE.search(raw)
    if not have:
        return None
    spent = BUDGET_SPENT.search(raw)
    buy = BUDGET_BUY.search(raw)
    if not spent and not buy:
        return None
    try:
        total = float(have.group(1))
        steps = [f"معاك {_num(total)}"]
        if spent:
            amount = float(spent.group(1))
            total -= amount
            steps.append(f"صرفت {_num(amount)} → فاضل {_num(total)}")
        if buy:
            count, price = float(buy.group(1)), float(buy.group(2))
            cost = count * price
            total -= cost
            steps.append(f"{_num(count)} × {_num(price)} = {_num(cost)}")
        if total < 0:
            return "\n".join(steps) + f"\nيعني ناقص {_num(-total)} — مش هتكفي."
        return "\n".join(steps) + f"\nالباقي معاك: {_num(total)}"
    except (TypeError, ValueError):
        return None


def handle(text: str) -> str | None:
    """بيجرّب كل أداة بالترتيب ويرجّع أول نتيجة. None يعني مش من نوعها."""
    for fn in (qr_read, qr_link, timer_seconds, password, word_count, budget, percentage,
               convert, world_time, calculator):
        try:
            out = fn(text)
        except Exception:  # noqa: BLE001
            out = None
        if out:
            return out if isinstance(out, str) else None
    return None


# ------------------------------------------------------------------ طقس وعملة (تفسير فقط، الشبكة في bot.py)

WEATHER_WORDS = ("الطقس", "طقس", "الجو", "درجة الحرارة", "حرارة",
                 "weather", "forecast", "temperature", "rain", "how hot", "how cold")


def weather_city(text: str) -> str | None:
    """بيرجّع اسم المدينة لو الرسالة سؤال طقس، وإلا None."""
    raw = _norm(text)
    low = raw.lower()
    if not any(w in low for w in WEATHER_WORDS):
        return None
    # English: "weather in London", "forecast for New York", "rain in Tokyo?"
    if not re.search(r"[\u0600-\u06ff]", raw):
        m_en = re.search(r"\b(?:in|at|for)\s+([A-Za-z][A-Za-z .\-']{1,40})", raw)
        city_en = m_en.group(1).strip(" .?") if m_en else ""
        if not city_en:
            m_en2 = re.search(r"\b(?:weather|forecast|temperature)\b\s+([A-Za-z][A-Za-z .\-']{1,40})",
                              raw, flags=re.IGNORECASE)
            city_en = m_en2.group(1).strip(" .?") if m_en2 else ""
        city_en = re.sub(r"^(?:the|a|an)\s+", "", city_en.strip(), flags=re.IGNORECASE)
        city_en = " ".join(city_en.split())
        return city_en if len(city_en) >= 2 else ""
    # «الطقس في دبي» / «طقس القاهرة» / «الجو النهارده في اسكندرية»
    m = re.search(r"(?:في|ب|بمدينة)\s+([\u0621-\u064A\s]{2,25})", raw)
    if m:
        city = m.group(1).strip()
    else:
        m2 = re.search(r"(?:الطقس|طقس|الجو)\s+([\u0621-\u064A\s]{2,25})", raw)
        city = m2.group(1).strip() if m2 else ""
    for noise in ("النهارده", "النهاردة", "دلوقتي", "بكرة", "اليوم", "عايز اعرف", "قولي",
                  "عامل ايه", "عامل إيه", "ايه", "إيه", "كام", "الدرجة", "درجه", "حرارة",
                  "درجة الحرارة", "عايز", "اعرف", "بقى", "بقي", "؟", "?"):
        city = city.replace(noise, " ")
    city = " ".join(city.split())
    if not city or len(city) < 2:
        return ""      # سؤال طقس بدون مدينة — البوت يسأل عن المدينة
    return city


CURRENCY_CODES = {
    "دولار": "USD", "جنيه": "EGP", "يورو": "EUR", "ريال": "SAR", "درهم": "AED",
    "دينار": "KWD", "ليرة": "TRY", "جنية": "EGP", "دولار امريكي": "USD",
    "استرليني": "GBP", "فرنك": "CHF", "ين": "JPY", "روبل": "RUB", "ريال سعودي": "SAR",
}


def currency_query(text: str) -> tuple[float, str, str] | None:
    """«100 دولار بكام جنيه» -> (100, 'USD', 'EGP'). بيرجّع None لو مش تحويل عملة."""
    raw = _norm(text).lower()
    if not any(w in raw for w in ("بكام", "كام", "بـ", "الى", "إلى", "تحويل", "سعر")):
        return None
    found = []
    seen_codes = set()
    for word in sorted(CURRENCY_CODES, key=len, reverse=True):
        if word in raw:
            code = CURRENCY_CODES[word]
            if code in seen_codes:
                continue
            seen_codes.add(code)
            found.append((word, code))
    if not found:
        return None
    if len(found) == 1:
        # عملة واحدة في السؤال: الهدف الجنيه المصري، ولو هي هي يبقى الدولار
        code = found[0][1]
        amount_m = re.search(r"([\d.]+)", raw)
        amount = float(amount_m.group(1)) if amount_m else 1.0
        return amount, code, ("USD" if code == "EGP" else "EGP")
    amount_m = re.search(r"([\d.]+)", raw)
    amount = float(amount_m.group(1)) if amount_m else 1.0
    # «كام جنيه في الدولار»: العملة اللي بعد «كام» هي الهدف مش المصدر
    how_many = re.search(r"كام\s+(\S+)", raw)
    if how_many:
        wanted = CURRENCY_CODES.get(how_many.group(1))
        if wanted:
            source = next((c for _, c in found if c != wanted), None)
            if source:
                return amount, source, wanted
    # ترتيب الظهور في الرسالة هو اتجاه التحويل
    first = min(found, key=lambda x: raw.index(x[0]))
    second = max(found, key=lambda x: raw.index(x[0]))
    return amount, first[1], second[1]
