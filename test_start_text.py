"""الترحيب المعتمد الوحيد: /start لازم يبعت START_INVITED بالحرف، في أي وضع.

تيليجرام مزيّف بالكامل، مفيش شبكة.
"""
import asyncio, dataclasses, json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).parent
os.environ["SANAD_PRIVATE_PILOT"] = "false"
os.environ["SANAD_OWNER_ID"] = "900000001"
os.environ["BOT_TOKEN"] = "123456:fixture-not-a-real-token"
os.environ["GEMINI_API_KEY"] = "fixture"
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(ROOT))

from telegram import Update  # noqa: E402
from telegram.ext import Application  # noqa: E402
from telegram.request import BaseRequest  # noqa: E402
import bot  # noqa: E402

OWNER, STRANGER = 900000001, 900000070
APPROVED_START = 'مرحبا بك 👋\nأنا سند، المساعد الشخصي بتاعك.\n\nأقدر أساعدك في حاجات كتير، زي:\n• أجاوبك على أي سؤال\n• أشرحلك أي حاجة صعبة ببساطة\n• ألخّصلك كلام طويل تبعتهولي\n• أنظّم شغلك ويومك وأعملك خطة واضحة\n• أساعدك في المذاكرة والتحصيل\n• أكتبلك رسالة أو بوست أو إعلان يبيع\n• أطلّعلك من أفكارك خطة تنفيذ\n• ادير حساباتك و شغلك بسهوله\n\nبالعربي، بسرعة، ومجانًا.\nابعت اللي في دماغك وأنا أبدأ.'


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


def start_update(app, i, uid):
    message = {"message_id": i, "date": int(time.time()),
               "chat": {"id": uid, "type": "private"},
               "from": {"id": uid, "is_bot": False, "first_name": "Test"},
               "text": "/start",
               "entities": [{"offset": 0, "length": 6, "type": "bot_command"}]}
    return Update.de_json({"update_id": i, "message": message}, app.bot)


async def check(open_signup: bool, uid: int, label: str):
    bot.init(tempfile.mkdtemp())
    base = bot.load()
    settings = dataclasses.replace(base, open_signup=open_signup, admin_ids=(OWNER,),
                                   max_users=100, invite_pepper="")
    wire = Wire()
    app = Application.builder().token("123456:fixture-not-a-real-token").request(wire).build()
    bot.register(app)
    await app.initialize()
    app.bot_data["settings"] = settings
    await app.process_update(start_update(app, 1, uid))
    sent = [p.get("text", "") for k, p in wire.events if k == "sendMessage"]
    assert sent, f"{label}: /start sent nothing"
    text = sent[0]
    assert text == APPROVED_START, f"{label}: wrong welcome:\n{text}"
    assert len(text) == len(APPROVED_START), f"{label}: chars={len(text)}"
    assert "دي نسخة خاصة للاختبار" not in text, f"{label}: disclaimer leaked"
    print(f"{label}: /start sends the approved text, chars={len(text)} (PASS)")
    await app.shutdown()


async def main():
    assert bot.START_INVITED == APPROVED_START, "START_INVITED changed"
    print("START_INVITED is the approved text, chars=", len(bot.START_INVITED))
    await check(True, STRANGER, "open admission")
    await check(False, OWNER, "invite mode, owner")
    print("PASS: one approved welcome, both modes, character-for-character")


asyncio.run(main())
