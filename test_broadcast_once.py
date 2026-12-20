"""البث لمرة واحدة: يتبعت مرة، ما يتكررش، والمقفول بيتخطى من غير إعادة، والمهلة بتتعاد مرة.

بنحاكي Postgres والتليجرام في الذاكرة — من غير أي شبكة.
"""
import asyncio, importlib.util, os, sys, tempfile
from pathlib import Path

os.environ.update(BOT_TOKEN='123456:fixture-not-a-real-token', GEMINI_API_KEY='fixture-not-a-real-key',
                  SANAD_OWNER_ID='101', COOLDOWN_SECONDS='0')
ROOT = Path(__file__).parent

spec = importlib.util.spec_from_file_location('bcastbot', ROOT / 'bot.py')
bot = importlib.util.module_from_spec(spec)
sys.modules['bcastbot'] = bot
spec.loader.exec_module(bot)
bot.init(tempfile.mkdtemp())

FLAGS = {}


def _flag_get(key):
    return FLAGS.get(key)


def _flag_set(key, val):
    FLAGS[key] = val
    return True


bot._users_pg_ready = lambda: True
bot.flag_get = _flag_get
bot.flag_set = _flag_set
bot.durable_user_ids = lambda: [5028983704, 777000111]
bot.all_user_ids = lambda: [123450001]

# نخلي التأخير صفر بدل 5 ثواني + 0.05 بين الرسايل
_real_sleep = asyncio.sleep


async def _fast_sleep(seconds, *a, **k):
    return await _real_sleep(0)


bot.asyncio.sleep = _fast_sleep


class FakeBot:
    def __init__(self, behaviour=None):
        self.sent = []
        self.calls = []
        self.behaviour = behaviour or {}

    async def send_message(self, chat_id, text):
        self.calls.append(chat_id)
        mode = self.behaviour.get(chat_id)
        if mode == 'forbidden':
            raise bot.Forbidden('bot was blocked by the user')
        if mode == 'timeout_always':
            raise bot.TimedOut('timed out')
        if mode == 'timeout_once' and self.calls.count(chat_id) == 1:
            raise bot.TimedOut('timed out')
        self.sent.append((chat_id, text))
        return None


class FakeApp:
    def __init__(self, b):
        self.bot = b


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# 1) أول تشغيل: بيوصل لكل الناس مرة واحدة، والنص مطابق بالحرف
FLAGS.clear()
fake = FakeBot({5028983704: 'forbidden'})
run(bot._broadcast_once(FakeApp(fake), None))
assert set(fake.calls) == {123450001, 5028983704, 777000111}, fake.calls
assert fake.calls.count(123450001) == 1
texts = {t for _, t in fake.sent}
assert texts == {bot.BROADCAST_TEXT}, texts
assert FLAGS[bot.BROADCAST_KEY].startswith('sent=2 failed=1 total=3'), FLAGS
print('first run sends once each, blocked skipped (PASS):', FLAGS[bot.BROADCAST_KEY])

# 2) إعادة تشغيل تانية: صفر رسايل
fake2 = FakeBot()
run(bot._broadcast_once(FakeApp(fake2), None))
assert fake2.calls == [], fake2.calls
print('second run sends nothing (PASS):', FLAGS[bot.BROADCAST_KEY])

# 3) نص البث هو نص المالك بالحرف
expected = 'سند بقي متاح الان🎉\nدوس /start الان عشان تقدر تستخدمه بكل سهوله 🤎'
assert bot.BROADCAST_TEXT == expected, repr(bot.BROADCAST_TEXT)
print('broadcast text is the owner text verbatim (PASS)')

# 4) مهلة عابرة: إعادة محاولة واحدة بس وبعدها تنجح
FLAGS.clear()
fake3 = FakeBot({777000111: 'timeout_once'})
run(bot._broadcast_once(FakeApp(fake3), None))
assert fake3.calls.count(777000111) == 2, fake3.calls
assert 777000111 in {c for c, _ in fake3.sent}
print('transient timeout retried once then delivered (PASS):', FLAGS[bot.BROADCAST_KEY])

# 5) مهلة مستمرة: محاولتين بس ومش بيتكرر أكتر من كده
FLAGS.clear()
fake4 = FakeBot({777000111: 'timeout_always'})
run(bot._broadcast_once(FakeApp(fake4), None))
assert fake4.calls.count(777000111) == 2, fake4.calls
assert 777000111 not in {c for c, _ in fake4.sent}
print('hard timeout never retried more than once (PASS):', FLAGS[bot.BROADCAST_KEY])

# 6) مفيش مخزن دائم: ما بيبعتش خالص (ما يبعتش مرتين بالغلط)
FLAGS.clear()
bot._users_pg_ready = lambda: False
fake5 = FakeBot()
run(bot._broadcast_once(FakeApp(fake5), None))
assert fake5.calls == [], fake5.calls
assert bot.BROADCAST_KEY not in FLAGS
print('no durable store means no send (PASS)')

print('PASS: broadcast once is guarded, verbatim, retried once and never doubled')
