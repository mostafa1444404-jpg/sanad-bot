"""مسح شامل للأوامر: كل أمر لازم يرد، ومهما حصل ما يقعش.

أوفلاين بالكامل: تيليجرام مزيّف، مفيش شبكة، ومفيش مفاتيح حقيقية.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("BOT_TOKEN", "123456:fixture-not-a-real-token")
os.environ.setdefault("GEMINI_API_KEY", "fixture-not-a-real-key")
os.environ.pop("DATABASE_URL", None)
os.environ["SANAD_PRIVATE_PILOT"] = "false"
os.environ["OWNER_ID"] = "910000001"

sys.path.insert(0, str(Path(__file__).parent))
import bot  # noqa: E402
from telegram.ext import CommandHandler  # noqa: E402

bot.init(tempfile.mkdtemp())
OWNER, STRANGER = 910000001, 910000999


class Msg:
    def __init__(self, text: str = "") -> None:
        self.text = text
        self.caption = ""
        self.chat_id = 1
        self.photo = []
        self.document = None
        self.video = None
        self.voice = None
        self.audio = None
        self.entities = []
        self.reply_to_message = None
        self.sent: list[str] = []
        self.docs: list[str] = []

    async def reply_text(self, text, **kwargs):
        self.sent.append(str(text))
        return SimpleNamespace(message_id=len(self.sent))

    async def reply_document(self, document=None, filename=None, caption=None, **kwargs):
        self.docs.append(filename or "")
        return SimpleNamespace(message_id=1)

    async def reply_photo(self, photo=None, caption=None, **kwargs):
        self.sent.append(caption or "")
        return SimpleNamespace(message_id=1)

    async def reply_voice(self, voice=None, caption=None, **kwargs):
        self.sent.append(caption or "voice")
        return SimpleNamespace(message_id=1)

    async def reply_audio(self, audio=None, caption=None, **kwargs):
        self.sent.append(caption or "audio")
        return SimpleNamespace(message_id=1)

    async def edit_text(self, text, **kwargs):
        self.sent.append(str(text))
        return SimpleNamespace(message_id=1)

    async def delete(self, **kwargs):
        return True

    async def set_reaction(self, *a, **k):
        return True


class Bot:
    id = 1
    username = "sanad1_ai_bot"
    first_name = "سند"

    def __init__(self) -> None:
        self.sent: list[str] = []

    async def get_chat(self, chat_id=None):
        return SimpleNamespace(id=chat_id if isinstance(chat_id, int) else 1,
                               username="fixture_channel", type="channel", title="قناة")

    async def get_chat_member(self, chat_id=None, user_id=None):
        return SimpleNamespace(status="administrator", user=SimpleNamespace(id=user_id))

    async def send_message(self, chat_id=None, text=None, **kwargs):
        self.sent.append(str(text))
        return SimpleNamespace(message_id=1)

    async def send_chat_action(self, **kwargs):
        return True

    async def set_my_commands(self, *a, **k):
        return True

    async def get_me(self):
        return SimpleNamespace(username="sanad1_ai_bot", id=1, first_name="سند")

    async def get_file(self, file_id):
        class F:
            async def download_as_bytearray(self_inner):
                return bytearray(b"x" * 100)
        return F()

    async def delete_message(self, *a, **k):
        return True


class _Handlers(dict):
    def __init__(self, groups):
        super().__init__(groups)
        self._groups = groups

    def get(self, key, default=None):
        return self._groups.get(key, default)


class App:
    def __init__(self, settings) -> None:
        self.bot_data = {"settings": settings}
        self.bot = Bot()
        self.handlers: dict = {}

    def add_handler(self, handler, group=0):
        self.handlers.setdefault(group, []).append(handler)

    def add_error_handler(self, handler):
        return None


class Ctx:
    def __init__(self, app, args=None) -> None:
        self.application = app
        self.bot = app.bot
        self.args = list(args or [])
        self.user_data: dict = {}
        self.chat_data: dict = {}
        self.bot_data = app.bot_data


class Upd:
    def __init__(self, user_id: int, text: str = "") -> None:
        self.effective_message = Msg(text)
        self.message = self.effective_message
        self.effective_user = SimpleNamespace(id=user_id, username="fixture", first_name="مصطفى",
                                              is_bot=False, language_code="ar")
        self.effective_chat = SimpleNamespace(id=user_id, type="private")
        self.update_id = 1
        self.callback_query = None
        self.my_chat_member = None
        self.business_connection = None


def _commands(settings) -> dict[str, object]:
    app = App(settings)
    bot.register(app)
    found = {}
    for group_handlers in app.handlers.values():
      for handler in group_handlers:
        if isinstance(handler, CommandHandler):
            for name in handler.commands:
                found[str(name)] = handler.callback
    return found


import dataclasses  # noqa: E402

# المسح مش عن الـcooldown: كل أمر بيتنادى مرة ورا مرة لنفس المستخدم
settings = dataclasses.replace(bot.load(), cooldown_seconds=0, daily_msg_limit=1000,
                               daily_file_limit=1000, daily_search_limit=1000,
                               daily_video_limit=1000)
commands = _commands(settings)
print("أوامر مسجّلة:", len(commands))

# --- مسح المالك: كل أمر لازم يرد (أو ينفّذ) من غير استثناء
ARGS = {
    "addadmin": ["910000999", "invite"], "deladmin": ["910000999"],
    "ban": ["910000999"], "unban": ["910000999"], "broadcast": ["تجربة"],
    "flag": ["files", "off"], "flags": [], "revokeinvite": ["1"],
    "watch": ["الساعة"], "note": ["ملاحظة تجريبية"], "delnote": ["1"],
    "block": ["910000999"], "blocked": [], "forgive": ["910000999"],
    "delmember": ["910000999"], "devdone": ["1"], "devreject": ["1"],
    "post": ["تجربة"], "digest": [], "forward": ["تجربة"], "devreqs": [],
    "tr": ["hello"], "search": ["القاهرة"], "script": ["القهوة"],
    "video": ["القهوة"], "rain": ["القاهرة"], "prayer": ["القاهرة"],
    "remind": ["بكرة ٥"], "unremind": ["1"], "persona": ["اتكلم بجدية"],
    "mode": ["2"], "ics": [], "cv": [], "protect": [], "guard": [],
}

owner_ctx = Ctx(App(settings))
no_reply: list[str] = []
crashed: list[str] = []
for name, callback in sorted(commands.items()):
    upd = Upd(OWNER, "/" + name)
    ctx = Ctx(owner_ctx.application)
    ctx.args = ARGS.get(name, [])
    try:
        asyncio.run(callback(upd, ctx))
    except Exception as exc:  # noqa: BLE001
        crashed.append(f"{name}:{type(exc).__name__}")
        continue
    produced = upd.effective_message.sent or upd.effective_message.docs or ctx.bot.sent
    if not produced:
        no_reply.append(name)

# digest أمر جروبات بس، وبيرجع بصمت في الشات الخاص — مقصود
GROUP_ONLY = {"digest"}
no_reply = [name for name in no_reply if name not in GROUP_ONLY]
assert not crashed, ("أوامر وقعت", crashed)
assert not no_reply, ("أوامر مردتش", no_reply)
print("PASS: كل أمر رد للمالك من غير استثناء (%d أمر)" % len(commands))

# --- مسح الغريب: أوامر المالك لازم ترفض برسالة واضحة، والباقي يرد عادي
denied_ok, silent, failed = [], [], []
for name in ("ban", "unban", "broadcast", "flags", "flag", "addadmin", "deladmin",
             "stats", "settings", "post", "protect", "guard", "digest", "forward", "devreqs"):
    if name not in commands:
        continue
    upd = Upd(STRANGER, "/" + name)
    ctx = Ctx(owner_ctx.application, args=["1"])
    try:
        asyncio.run(commands[name](upd, ctx))
    except Exception as exc:  # noqa: BLE001
        failed.append(f"{name}:{type(exc).__name__}")
        continue
    out = " ".join(upd.effective_message.sent) + " ".join(ctx.bot.sent)
    if not out.strip():
        silent.append(name)
    elif "صاحب سند" in out or "مش مسموح" in out or "الأمر ده" in out:
        denied_ok.append(name)

assert not failed, ("أوامر وقعت للغريب", failed)
assert not silent, ("أوامر مردتش للغريب", silent)
assert denied_ok, "مفيش رفض واضح لأوامر المالك"
print("PASS: أوامر المالك بترفض الغريب برسالة واضحة (%d أمر)" % len(denied_ok))

# --- الأوامر العامة للغريب لازم ترد برضه
public = [n for n in ("start", "help", "menu", "id", "privacy", "new", "mode", "persona",
                      "memory", "reminders", "links", "invite", "cv", "notes", "ics") if n in commands]
public_silent = []
for name in public:
    upd = Upd(STRANGER, "/" + name)
    ctx = Ctx(owner_ctx.application)
    asyncio.run(commands[name](upd, ctx))
    if not (upd.effective_message.sent or upd.effective_message.docs or ctx.bot.sent):
        public_silent.append(name)
assert not public_silent, ("أوامر عامة مردتش", public_silent)
print("PASS: الأوامر العامة بترد لأي مستخدم (%d أمر)" % len(public))

print("PASS: المسح الشامل خلص — %d أمر" % len(commands))
