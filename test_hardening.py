"""اختبار الهاردننج: مفيش مسار صامت، والبث للمالك بس بتأكيد، والأخطاء ما بتكسرش البوت.

تيليجرام مزيّف بالكامل وشبكة مقطوعة — مفيش أي اتصال حقيقي.
"""
import asyncio, dataclasses, importlib.util, json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).parent
os.environ["SANAD_PRIVATE_PILOT"] = "false"
os.environ["SANAD_OWNER_ID"] = "900000001"
os.environ["BOT_TOKEN"] = "123456:fixture-not-a-real-token"
os.environ["GEMINI_API_KEY"] = "fixture"
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(ROOT))

from telegram import Update  # noqa: E402
from telegram.error import Conflict, BadRequest  # noqa: E402
from telegram.ext import Application  # noqa: E402
from telegram.request import BaseRequest  # noqa: E402
import bot  # noqa: E402

OWNER, STRANGER, FRIEND = 900000001, 900000070, 900000071


class Wire(BaseRequest):
    def __init__(self):
        self.events = []

    @property
    def read_timeout(self):
        return 0.5

    async def initialize(self):
        pass

    async def shutdown(self):
        pass

    async def do_request(self, url, method, request_data=None, **kwargs):
        key = url.rsplit("/", 1)[-1]
        params = {} if request_data is None else request_data.parameters
        self.events.append((key, params))
        if key == "getMe":
            result = {"id": 123456, "is_bot": True, "first_name": "Sanad", "username": "sanad1_ai_bot"}
        elif key == "sendMessage":
            result = {"message_id": 700, "chat": {"type": "private", "id": params.get("chat_id", 1)},
                      "date": int(time.time()), "text": params.get("text", "")}
        elif key == "sendChatAction":
            result = True
        else:
            raise AssertionError(f"unexpected network method {key}")
        return 200, json.dumps({"ok": True, "result": result}).encode()


def make(app, i, text=None, uid=1, command=False, sticker=False, location=False):
    chat = {"id": uid, "type": "private"}
    person = {"id": uid, "is_bot": False, "first_name": "Test"}
    message = {"message_id": i, "date": int(time.time()), "chat": chat, "from": person}
    if text is not None:
        message["text"] = text
    if command:
        message["entities"] = [{"offset": 0, "length": len(text.split()[0]), "type": "bot_command"}]
    if sticker:
        message["sticker"] = {"file_id": "s1", "file_unique_id": "u1", "type": "regular",
                              "width": 512, "height": 512, "is_animated": False,
                              "is_video": False}
    if location:
        message["location"] = {"latitude": 31.0, "longitude": 30.9}
    return Update.de_json({"update_id": i, "message": message}, app.bot)


def texts(events, chat_id=None):
    out = []
    for k, p in events:
        if k == "sendMessage" and (chat_id is None or p.get("chat_id") == chat_id):
            out.append(p.get("text", ""))
    return out


async def main():
    bot.init(os.environ["DATA_DIR"])
    base = bot.load()
    settings = dataclasses.replace(base, open_signup=True, admin_ids=(OWNER,), max_users=100,
                                   invite_pepper="")
    wire = Wire()
    app = Application.builder().token("123456:fixture-not-a-real-token").request(wire).build()
    bot.register(app)
    await app.initialize()
    app.bot_data["settings"] = settings
    seq = 0

    async def run(**kw):
        nonlocal seq
        seq += 1
        wire.events.clear()
        await app.process_update(make(app, seq, **kw))
        return texts(wire.events)

    # 1) أمر مش معروف من غريب: بيرد
    out = await run(text="/blahblah", command=True, uid=STRANGER)
    assert out == [bot.UNKNOWN_COMMAND_REPLY], out
    print("unknown command answers (PASS):", out[0][:40], "...")

    # 2) استيكر: بيرد
    out = await run(uid=STRANGER, sticker=True)
    assert out == [bot.STICKER_REPLY], out
    print("sticker answers (PASS):", out[0][:40], "...")

    # 3) لوكيشن: بيرد
    out = await run(uid=STRANGER, location=True)
    assert out == [bot.PLACE_REPLY], out
    print("location answers (PASS):", out[0][:40], "...")

    # 4) /broadcast من غير المالك: مرفوض ومسجّل
    out = await run(text="/broadcast hi all", command=True, uid=STRANGER)
    assert out == [bot.BROADCAST_NOT_OWNER], out
    print("non-owner /broadcast refused (PASS):", out[0])

    # 5) المالك: /broadcast من غير نص → البوت يطلب النص
    out = await run(text="/broadcast", command=True, uid=OWNER)
    assert out == [bot.BROADCAST_ASK_TEXT], out
    print("owner /broadcast asks for the text (PASS)")

    # 6) المالك يبعت النص → طلب تأكيد، ومفيش إرسال لسه
    out = await run(text="اختبار البث", uid=OWNER)
    assert len(out) == 1 and "هيتبعت" in out[0], out
    assert not [t for t in texts(wire.events) if t == "اختبار البث"], "sent before confirmation"
    print("text stored, confirmation requested (PASS):", out[0][:40], "...")

    # 7) التأكيد: بيتبعت للجمهور مرة واحدة + سطر ملخص للمالك
    bot.broadcast_audience = lambda: [FRIEND, 900000072]
    seq += 1
    wire.events.clear()
    await app.process_update(make(app, seq, text=bot.BROADCAST_CONFIRM, uid=OWNER))
    sent = [p for k, p in wire.events if k == "sendMessage"]
    body = [p for p in sent if p.get("text") == "اختبار البث"]
    assert {p["chat_id"] for p in body} == {FRIEND, 900000072}, body
    assert len(body) == 2
    summary = [p for p in sent if p.get("chat_id") == OWNER and "تم البث" in p.get("text", "")]
    assert summary, sent
    print("confirmed broadcast delivered once (PASS):", summary[0]["text"])

    # 8) "تم" تانية: مفيش إرسال تاني
    seq += 1
    wire.events.clear()
    await app.process_update(make(app, seq, text=bot.BROADCAST_CONFIRM, uid=OWNER))
    assert not [p for k, p in wire.events if k == "sendMessage" and p.get("text") == "اختبار البث"]
    print("second confirm sends nothing (PASS)")

    # 9) إلغاء بيمنع الإرسال
    await run(text="/broadcast", command=True, uid=OWNER)
    await run(text="نص ملغي", uid=OWNER)
    seq += 1
    wire.events.clear()
    await app.process_update(make(app, seq, text="الغاء", uid=OWNER))
    assert not [p for k, p in wire.events if p.get("text") == "نص ملغي"]
    print("cancel stops the broadcast (PASS)")

    # 10) أخطاء: Conflict مش بيرد ومش بيرفع، وBadRequest not modified صامت
    class Ctx:
        def __init__(self, err):
            self.error = err

    await bot.on_error(None, Ctx(Conflict("terminated by other getUpdates request")))
    await bot.on_error(None, Ctx(BadRequest("Message is not modified")))
    print("conflict and not-modified handled quietly (PASS)")

    print("PASS: no silent path, owner-only confirmed broadcast, errors contained")
    await app.shutdown()


asyncio.run(main())
