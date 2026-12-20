"""البوت بيصحى بعد خمول: رسالة اتكتبت وهو نايم بتترد عليها، مش بتترمي.

- الافتراضي: بنرد على أي رسالة قديمة (تيليجرام بيحفظها لحد ٢٤ ساعة).
- اللي أقدم من ٦ ساعات: بنعتذر الأول وبعدين بنرد.
- SANAD_ALLOW_BACKLOG=0 بيرجع السلوك القديم (تجاهل) لو حبينا نقفله.
"""
import asyncio, logging, os, sys, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent
os.environ["BOT_TOKEN"] = "123456:fixture-not-a-real-token"
os.environ["GEMINI_API_KEY"] = "fixture"
os.environ["SANAD_OWNER_ID"] = "900000001"
os.environ.pop("SANAD_PRIVATE_PILOT", None)
os.environ.pop("SANAD_COADMIN_IDS", None)
os.environ.pop("SANAD_ALLOW_BACKLOG", None)
sys.path.insert(0, str(ROOT))

import bot  # noqa: E402
from telegram.ext import ApplicationHandlerStop  # noqa: E402

OWNER = 900000001


def setup():
    bot.init(tempfile.mkdtemp())
    return bot.load()


def upd(uid, text, age_seconds=0, sent=None):
    chat = SimpleNamespace(id=uid, type="private")

    async def reply_text(txt, **kw):
        if sent is not None:
            sent.append(txt)
        return SimpleNamespace(message_id=1)

    stamp = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)
    msg = SimpleNamespace(text=text, date=stamp, chat_id=uid, chat=chat,
                          reply_text=reply_text)
    user = SimpleNamespace(id=uid, is_bot=False)
    return SimpleNamespace(effective_user=user, effective_chat=chat, effective_message=msg,
                           message=msg, callback_query=None)


def gate(u):
    try:
        asyncio.run(bot._pilot_gate(u, SimpleNamespace(application=SimpleNamespace(bot_data={}))))
        return True
    except ApplicationHandlerStop:
        return False


def test_queued_message_is_answered_by_default():
    setup()
    records = []
    handler = logging.Handler()
    handler.emit = lambda r: records.append(r.getMessage())
    logging.getLogger("sanad.handlers").addHandler(handler)
    logging.getLogger("sanad.handlers").setLevel(logging.INFO)
    try:
        sent = []
        assert gate(upd(OWNER, "سؤال وأنا نايم", age_seconds=7200, sent=sent)) is True
    finally:
        logging.getLogger("sanad.handlers").removeHandler(handler)
    assert any(r.startswith("SANAD_BACKLOG answered age_s=") for r in records), records
    assert any(7000 < int(r.rsplit("=", 1)[1]) < 7400 for r in records if "age_s=" in r), records
    assert sent == [], "مفيش اعتذار للرسايل الحديثة"


def test_very_old_message_gets_apology_then_answer():
    setup()
    sent = []
    assert gate(upd(OWNER, "سؤال قديم جدًا", age_seconds=7 * 3600, sent=sent)) is True
    assert len(sent) == 1 and sent[0] == bot.BACKLOG_APOLOGY, sent


def test_opt_out_restores_old_behaviour():
    os.environ["SANAD_ALLOW_BACKLOG"] = "0"
    try:
        setup()
        assert bot._backlog_allowed() is False
        # لو المالك قفل الاستقبال القديم، الرسالة القديمة بتتجاهل زي الأول
        assert gate(upd(OWNER, "قديم", age_seconds=600)) is False
        # رسالة جديدة بتمر عادي
        assert gate(upd(OWNER, "جديد")) is True
    finally:
        os.environ.pop("SANAD_ALLOW_BACKLOG", None)


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as exc:
                failures += 1
                print("FAIL", name, "->", type(exc).__name__, exc)
    print("failed:", failures)
    sys.exit(1 if failures else 0)
