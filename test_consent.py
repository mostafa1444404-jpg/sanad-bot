"""اختبار إن مفيش بوابة موافقة: أول رسالة بتوصل للموديل على طول.

قرار المالك (١٩ ديسمبر): مفيش موافقة تمنع الكلام؛ مجرد سطر تعريفي في الترحيب.
شبكة مقطوعة: تيليجرام مزيّف والموديل متستبدل.
"""
import asyncio, dataclasses, json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).parent
os.environ["SANAD_PRIVATE_PILOT"] = "false"
os.environ["SANAD_OWNER_ID"] = "900000001"
os.environ["BOT_TOKEN"] = "123456:fixture-not-a-real-token"
os.environ["GEMINI_API_KEY"] = "fixture"
os.environ["COOLDOWN_SECONDS"] = "0"
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(ROOT))

from telegram import Update  # noqa: E402
from telegram.ext import Application  # noqa: E402
from telegram.request import BaseRequest  # noqa: E402
import bot  # noqa: E402

OWNER, A = 900000001, 900000301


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
        params = {} if request_data is None else dict(request_data.parameters)
        self.events.append((key, params))
        if key == "getMe":
            result = {"id": 123456, "is_bot": True, "first_name": "Sanad", "username": "sanad1_ai_bot"}
        elif key in ("sendMessage", "editMessageText"):
            result = {"message_id": 900, "chat": {"type": "private", "id": 1},
                      "date": int(time.time()), "text": params.get("text", "")}
        elif key in ("sendDocument", "sendChatAction", "answerCallbackQuery", "setMyCommands"):
            result = True
        else:
            raise AssertionError(f"unexpected network method {key}")
        return 200, json.dumps({"ok": True, "result": result}).encode()


def msg_update(app, i, text, uid, command=False):
    message = {"message_id": i, "date": int(time.time()), "chat": {"id": uid, "type": "private"},
               "from": {"id": uid, "is_bot": False, "first_name": "T"}, "text": text}
    if command:
        message["entities"] = [{"offset": 0, "length": len(text.split()[0]), "type": "bot_command"}]
    return Update.de_json({"update_id": i, "message": message}, app.bot)


async def main():
    bot.init(os.environ["DATA_DIR"])
    base = bot.load()
    settings = dataclasses.replace(base, open_signup=False, admin_ids=(OWNER,), max_users=20,
                                   invite_quota=0, invite_pepper="")
    wire = Wire()
    app = Application.builder().token("123456:fixture-not-a-real-token").request(wire).build()
    bot.register(app)
    await app.initialize()
    app.bot_data["settings"] = settings

    calls = {"chat": 0}

    async def fake_chat(*a, **kw):
        calls["chat"] += 1
        return bot.Reply(text="رد من الموديل على طول", provider="fixture", model="fixture")

    bot.chat = fake_chat
    seq = 0

    async def run(upd):
        nonlocal seq
        seq += 1
        wire.events.clear()
        await app.process_update(upd)
        return wire.events

    def texts(events):
        return [p.get("text", "") for k, p in events if k in ("sendMessage", "editMessageText")]

    made = bot.invite_create(created_by=OWNER, is_owner=True)
    assert bot.invite_redeem(made["code"], A)["ok"]

    # ١) أول سؤال من مستخدم داخل: رد موديل على طول، من غير أي خطوة موافقة
    ev = await run(msg_update(app, seq, "اشرحلي الجاذبية", A))
    assert calls["chat"] == 1, calls
    assert any("رد من الموديل" in t for t in texts(ev)), texts(ev)
    assert not any("consent" in str(p.get("reply_markup", "")) for k, p in ev), "مفيش أزرار موافقة"
    assert not any("محتاج موافقتك" in t for t in texts(ev)), "مفيش رسالة موافقة"
    print("PASS أول رسالة بترد من الموديل على طول، من غير بوابة")

    # ٢) مفيش أي جدول موافقات بيتطلب
    tables = {r[0] for r in bot._db().execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "consents" not in tables and "consent_events" not in tables, tables
    print("PASS مفيش جداول موافقة في القاعدة")

    # ٣) الترحيب فيه سطر تعريفي واحد عن الذكاء الاصطناعي، ومفيش زرار
    ev = await run(msg_update(app, seq, "/start", A, command=True))
    welcome = texts(ev)[0]
    assert welcome == bot.START_INVITED, welcome
    assert "مرحبا بك" in welcome and "ابعت اللي في دماغك" in welcome and "مجانًا" in welcome, welcome
    assert "ذكاء اصطناعي" not in welcome and "تغلط" not in welcome, "مفيش أي تنبيه في الترحيب"
    assert not any(p.get("reply_markup") for k, p in ev if k == "sendMessage"), "الترحيب من غير أزرار"
    print("PASS الترحيب الجديد: مقدمة قصيرة + أمثلة + /help، من غير تنبيه ولا أزرار")
    assert "الإيموجي مسموح" in bot.CHAT_SYSTEM and "إيموجي واحد بالكتير" not in bot.CHAT_SYSTEM
    assert "بدل الإجابة" in bot.CHAT_SYSTEM and "مش في كل سطر" in bot.CHAT_SYSTEM
    print("PASS تعليمات الإيموجي في الـsystem prompt طبيعية ومن غير فلتر")

    await app.shutdown()
    print("PASS: مفيش بوابة موافقة — الكلام عادي زي أي شخص، والتعريف سطر في الترحيب")


asyncio.run(main())
