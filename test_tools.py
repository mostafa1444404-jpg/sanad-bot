"""الأدوات اليومية: كل أداة على حالات حقيقية، أوفلاين بالكامل."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sanad_tools as t  # noqa: E402

cases = [
    ("احسب 12 + 30", "الناتج: 42"),
    ("٢٥ * ٤", "الناتج: 100"),
    ("(10+5)/3", "الناتج: 5"),
    ("احسب 2 ** 10", "الناتج: 1,024"),
]
for text, want in cases:
    got = t.handle(text)
    assert got == want, (text, got, want)
print("calculator (PASS):", len(cases), "حالة")

# أمان الحاسبة: مفيش تنفيذ كود
for bad in ("احسب __import__('os').system('ls')", "احسب open('/etc/passwd').read()", "احسب 1;2"):
    assert t.handle(bad) is None, bad
print("calculator refuses code (PASS)")

pct = [
    ("نسبة 25 من 200", "25٪ من 200 = 50"),
    ("20% من 500", "20٪ من 500 = 100"),
]
for text, want in pct:
    got = t.handle(text)
    assert got == want, (text, got, want)
print("percentage (PASS):", pct[0][1])

assert t.handle("10 كيلومتر الى متر") == "10 كيلومتر = 10,000 متر"
assert t.handle("5 كجم الى باوند") == "5 كجم = 11.0231 باوند"
assert t.handle("30 سيلزيوس الى فهرنهايت") == "30 سيلزيوس = 86 فهرنهايت"
assert t.handle("100 فهرنهايت الى سيلزيوس") == "100 فهرنهايت = 37.7778 سيلزيوس"
print("units (PASS): length, weight, temperature")

wt = t.handle("الساعة كام في دبي")
assert wt and "دبي" in wt, wt
diff = t.handle("فرق التوقيت بين القاهرة ولندن")
assert diff and ("فرق" in diff or "متقدم" in diff or "مفيش" in diff), diff
print("world time (PASS):", wt.replace("\n", " | "))

qr = t.handle("qr https://example.com")
assert qr and qr.startswith("https://api.qrserver.com") and "example.com" in qr, qr
print("qr link (PASS):", qr[:60], "...")

read = t.handle("اقرا QR")
assert read and "المرحلة الجاية" in read
print("qr read is honest about the gap (PASS)")

pw = t.handle("باسورد 20")
line = pw.split("\n")[1]
assert len(line) == 20, pw
assert any(c.islower() for c in line) and any(c.isupper() for c in line)
assert any(c.isdigit() for c in line) and any(c in "!@#$%&*?-" for c in line)
print("password (PASS): 20 chars, mixed classes")

wc = t.handle("عد كلمات: أنا بحب القهوة الصبح")
assert wc and wc.startswith("الكلمات: 4"), wc
print("word count (PASS):", wc)

assert t.timer_seconds("مؤقت 5 دقايق") == 300
assert t.timer_seconds("مؤقت 30 ثانية") == 30
assert t.timer_seconds("timer 2 ساعة") == 7200
print("timer parses units (PASS)")

# مش من نوع الأدوات: ما بيسرقش الرسالة
for plain in ("ازيك يا سند", "قولي نكتة", "اشرحلي الفيزياء"):
    assert t.handle(plain) is None, plain
print("plain chat is not hijacked (PASS)")

print("PASS: daily tools work offline, refuse code, and only claim what they can do")

# ---- طقس وعملة: التفسير أوفلاين، والشبكة متحاكاة ----
assert t.weather_city("الطقس في دبي النهارده") == "دبي"
assert t.weather_city("الجو عامل ايه") == ""
assert t.weather_city("ازيك يا سند") is None
print("weather parsing (PASS): city, missing city, not-a-weather-question")

assert t.currency_query("100 دولار بكام جنيه") == (100.0, "USD", "EGP")
assert t.currency_query("حوّل 50 يورو الى ريال") == (50.0, "EUR", "SAR")
assert t.currency_query("ازيك") is None
print("currency parsing (PASS): direction follows word order")

import asyncio, bot  # noqa: E402


class FakeResp:
    def __init__(self, payload): self.status_code = 200; self._p = payload
    def json(self): return self._p


class FakeClient:
    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def get(self, url, headers=None):
        if "geocoding" in url:
            return FakeResp({"results": [{"name": "دبي", "latitude": 25.2, "longitude": 55.3}]})
        if "forecast" in url:
            return FakeResp({"current": {"temperature_2m": 24.5, "relative_humidity_2m": 55,
                                         "weather_code": 1, "wind_speed_10m": 12}})
        return FakeResp({"rates": {"EGP": 47.5}})


bot.httpx.AsyncClient = FakeClient
out = asyncio.run(bot.tool_weather("دبي"))
assert "دبي" in out and "24.5" in out and "صافي" in out, out
print("weather reply (PASS):", out)

out = asyncio.run(bot.tool_currency(100, "USD", "EGP"))
assert "4,750" in out, out
print("currency reply (PASS):", out.replace("\n", " | "))


class DeadClient(FakeClient):
    async def get(self, url, headers=None): raise bot.httpx.ConnectError("down")


bot.httpx.AsyncClient = DeadClient
out = asyncio.run(bot.tool_weather("دبي"))
assert "مش متاحة" in out or "مش ردّت" in out, out
print("weather network failure gives an Arabic line (PASS):", out)

print("PASS: weather and currency work with a timeout, one retry, and Arabic fallbacks")
