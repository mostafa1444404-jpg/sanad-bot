"""بزنس مود: رسايل الحساب الموصّل — من غير شبكة ولا تيليجرام حقيقي."""
import asyncio, importlib.util, os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.update(BOT_TOKEN='123456:fixture-not-a-real-token', GEMINI_API_KEY='fixture-not-a-real-key',
                  SANAD_OWNER_ID='101', COOLDOWN_SECONDS='0')
ROOT = Path(__file__).parent


def load():
    spec = importlib.util.spec_from_file_location('bizbot', ROOT / 'bot.py')
    m = importlib.util.module_from_spec(spec)
    sys.modules['bizbot'] = m
    spec.loader.exec_module(m)
    m.init(tempfile.mkdtemp())
    return m


class FakeBot:
    def __init__(self): self.sent = []
    async def send_message(self, **kw): self.sent.append(kw)


def ctx(m):
    bot = FakeBot()
    app = SimpleNamespace(bot_data={})
    app.bot_data['settings'] = None
    return SimpleNamespace(application=app, bot=bot)


async def main():
    m = load()
    async def fake_chat(settings, system, history, user_text, **kw):
        return m.Reply(text='أهلاً بيك، صاحب الحساب هيبعتلك الدعوة.', provider='gemini', model='x', tokens=1)
    m.chat = fake_chat

    c = ctx(m)
    # 1) رسالة قبل أي اتصال: مفيش رد
    upd = SimpleNamespace(effective_message=SimpleNamespace(chat_id=555, text='ابعتلي دعوة',
                                                           business_connection_id='bc-1'))
    await m.on_business_message(upd, c)
    assert not c.bot.sent, c.bot.sent

    # 2) اتصال متوقف: برضه مفيش رد
    await m.on_business_connection(SimpleNamespace(business_connection=SimpleNamespace(
        id='bc-1', user=SimpleNamespace(id=101), is_enabled=False, can_reply=True)), c)
    await m.on_business_message(upd, c)
    assert not c.bot.sent

    # 3) اتصال شغال وصلاحية رد: سند بيرد بالـ business_connection_id
    await m.on_business_connection(SimpleNamespace(business_connection=SimpleNamespace(
        id='bc-1', user=SimpleNamespace(id=101), is_enabled=True, can_reply=True)), c)
    await m.on_business_message(upd, c)
    assert len(c.bot.sent) == 1, c.bot.sent
    sent = c.bot.sent[0]
    assert sent['business_connection_id'] == 'bc-1' and sent['chat_id'] == 555, sent
    assert 'الدعوة' in sent['text']

    print('PASS بزنس مود: تجاهل قبل الاتصال، تجاهل لما يكون مقفول، رد صح لما يشتغل')


asyncio.run(main())
