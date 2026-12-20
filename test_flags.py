"""مفاتيح المميزات: افتراضي، بيئة، قاعدة، كاش، وتغيير فوري — كله من غير شبكة."""
import os, sys, time, importlib
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
os.environ.pop("DATABASE_URL", None)

import sanad_flags as f  # noqa: E402

# 1) الافتراضي لما مفيش قاعدة ولا بيئة
f.clear_cache()
assert f.is_on("video") is True
assert f.is_on("mystery") is True
print("defaults on (PASS)")

# 2) متغير البيئة بيغلب الافتراضي
os.environ["SANAD_FEATURE_VIDEO"] = "0"
f.clear_cache()
assert f.is_on("video") is False
print("env off wins over default (PASS):", f.is_on("video"))

# 3) القاعدة بتغلب البيئة
DB = {}


def fake_ready():
    return True


def fake_from_db(name):
    return DB.get(name)


f._ready = fake_ready
f._from_db = fake_from_db
DB["video"] = True
f.clear_cache()
assert f.is_on("video") is True
print("db wins over env (PASS):", f.is_on("video"))

# 4) الكاش بيمنع القراءة المتكررة
calls = {"n": 0}


def counting(name):
    calls["n"] += 1
    return DB.get(name)


f._from_db = counting
f.clear_cache()
f.is_on("video"); f.is_on("video"); f.is_on("video")
assert calls["n"] == 1, calls
print("cache avoids repeat reads (PASS):", calls)

# 5) set_flag بيحدّث الكاش فورًا
written = {}


def fake_set_ready():
    return True


class _Cur:
    def __init__(self): self.q = None
    def execute(self, q, params=None):
        self.q = q
        written[params[0]] = params[1]
    def fetchone(self): return None
    def fetchall(self): return []

    def __enter__(self): return self
    def __exit__(self, *a): return False


class _Conn:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return _Cur()
    def commit(self): pass


f._connect = lambda: _Conn()
f._ready = fake_set_ready
f.clear_cache()
assert f.set_flag("video", False, 42) is True
assert f.is_on("video") is False, "cache not updated after set_flag"
print("set_flag takes effect immediately (PASS):", written)

# 6) البوت بيقرأ المفتاح فعلًا: /dl مقفول لما download=off
os.environ.update(BOT_TOKEN="123456:fixture-not-a-real-token", GEMINI_API_KEY="fixture",
                  SANAD_OWNER_ID="900000001", SANAD_PRIVATE_PILOT="false")
os.environ["DATA_DIR"] = "/tmp/flags-data"
import bot  # noqa: E402

bot.feature_flags = f
f.clear_cache()
DB["download"] = False
assert bot._feature_on("download") is False
assert bot.FEATURE_OFF_LINE.startswith("الميزة دي مقفولة")
print("bot gate reads the flag (PASS):", bot._feature_on("download"))

# 7) لو الموديول مش موجود، البوت بيكمل وكل حاجة شغالة
bot.feature_flags = None
assert bot._feature_on("download") is True
print("missing module means everything on (PASS)")

print("PASS: feature flags work offline, per-source precedence, cached, instant switch")
