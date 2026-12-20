"""اختبار تدفق الدعوات جوه البوت نفسه، بتيليجرام مزيّف وشبكة مقطوعة.

كل الأرقام وهمية، ومفيش أي اتصال بموديل أو تيليجرام حقيقي.
"""
import asyncio, dataclasses, importlib.util, os, re, sys, tempfile, time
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

OWNER, ADMIN, STRANGER, A, B = 900000001, 900000060, 900000070, 900000050, 900000051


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
        elif key in ("sendMessage", "sendDocument"):
            result = {"message_id": 700, "chat": {"type": "private", "id": 1},
                      "date": int(time.time()), "text": params.get("text", "")}
        elif key == "sendChatAction":
            result = True
        else:
            raise AssertionError(f"unexpected network method {key}")
        import json
        return 200, json.dumps({"ok": True, "result": result}).encode()


def update(app, i, text=None, uid=1, command=False):
    chat = {"id": uid, "type": "private"}
    person = {"id": uid, "is_bot": False, "first_name": "Test"}
    message = {"message_id": i, "date": int(time.time()), "chat": chat, "from": person}
    if text is not None:
        message["text"] = text
    if command:
        message["entities"] = [{"offset": 0, "length": len(text.split()[0]), "type": "bot_command"}]
    return Update.de_json({"update_id": i, "message": message}, app.bot)


def texts(events):
    return [p.get("text", "") for k, p in events if k == "sendMessage"]


async def main():
    bot.init(os.environ["DATA_DIR"])
    base = bot.load()
    invite_mode = dataclasses.replace(base, open_signup=False, admin_ids=(OWNER,),
                                      max_users=10, invite_quota=3, invite_pepper="")
    wire = Wire()
    app = Application.builder().token("123456:fixture-not-a-real-token").request(wire).build()
    bot.register(app)
    await app.initialize()
    app.bot_data["settings"] = invite_mode
    seq = 0

    async def run(**kw):
        nonlocal seq
        seq += 1
        wire.events.clear()
        await app.process_update(update(app, seq, **kw))
        return texts(wire.events)

    # 1) حد غريب: /start من غير دعوة
    out = await run(text="/start", command=True, uid=A)
    assert len(out) == 1 and "بالدعوة" in out[0], out
    assert not bot.user_exists(A) and not bot.invite_is_admitted(A), "مفيش تسجيل قبل الدعوة"
    print("PASS غريب من غير دعوة بيشوف رسالة الدعوات، وما بيتسجلش")

    # 2) كلام عادي من غير دعوة: نفس الرد، من غير أي موديل
    out = await run(text="ازيك يا سند", uid=A)
    assert len(out) == 1 and "بالدعوة" in out[0], out
    assert not wire.events or all(k == "sendMessage" for k, _ in wire.events), "مفيش أي طلب موديل"
    print("PASS الكلام العادي من غير دعوة ما بيوصلش للموديل")

    # 3) المالك بيعمل دعوة
    out = await run(text="/invite", command=True, uid=OWNER)
    assert len(out) == 1 and "جرب سند" in out[0] and "https://t.me/" in out[0], out
    # الرسالة الجديدة: مقدمة جاهزة للنسخ وبعدها اللينك في سطر لوحده، من غير كود ظاهر
    match = re.search(r"\?start=([A-Z2-9]{9})", out[0])
    assert match, out[0]
    code = match.group(1)
    assert out[0].startswith("جرب سند"), out[0]
    lines = [ln for ln in out[0].rstrip().splitlines() if ln.strip()]
    assert "https://t.me/sanad1_ai_bot?start=" + code in lines, out[0]
    # سطر الحصة بعد اللينك
    assert lines[-1].startswith("الدعوة جاهزة"), out[0]
    print("PASS المالك عمل دعوة بكود ولينك")

    # 4) حد غريب بيدخل بالكود — وصاحب الدعوة بيوصله إشعار استخدام (مجمّع)
    bot.ADMIT_BATCH_SECONDS = 0
    out = await run(text=f"/start {code}", command=True, uid=A)
    await asyncio.sleep(0.2)
    sent = [p for k, p in wire.events if k == "sendMessage"]
    notes = [p.get("text", "") for p in sent if "دخل من الدعوة" in (p.get("text") or "")]
    out = [m for m in out if "دخل من الدعوة" not in m]
    assert len(out) == 2 and out[0] == bot.START_INVITED and out[1] == bot.FIRST_LOOK, out
    assert notes and "استخدمت ١ من ١" in notes[0] and f"ID {A}" in notes[0], notes
    assert bot.invite_is_admitted(A) and bot.user_exists(A), "الداخل اتسجل بعد الدعوة"
    print("PASS الدخول بالكود نجح")

    # 5) بعد الدخول: /start بيعرض الأمثلة اللي اتأكدت بس
    out = await run(text="/start", command=True, uid=A)
    assert len(out) == 2 and out[0] == bot.START_INVITED and out[1] == bot.FIRST_LOOK, out
    assert "مرحبا بك" in out[0] and "ابعت اللي في دماغك" in out[0], out
    print("PASS /start بعد الدخول بيعرض نص الترحيب المعتمد")

    # 6) نفس الكود لحد تاني: مرفوض
    out = await run(text=f"/start {code}", command=True, uid=B)
    assert len(out) == 1 and "SASA_109" in out[0], out
    assert not bot.invite_is_admitted(B), "التاني ما دخلش"
    print("PASS الكود ما بيشتغلش مرتين")

    # 7) حد غريب بيحاول يعمل دعوة
    out = await run(text="/invite", command=True, uid=STRANGER)
    assert len(out) == 1 and "صاحب سند" in out[0], out
    assert not [r for r in bot.invite_list(STRANGER)], "ما اتعملتش دعوة"
    print("PASS الغريب ما بيعملش دعوة")

    # 8) المالك بيضيف أدمن بصلاحية الدعوات
    out = await run(text=f"/addadmin {ADMIN} invite", command=True, uid=OWNER)
    assert len(out) == 1 and "اتضاف أدمن" in out[0], out
    out = await run(text="/invite", command=True, uid=ADMIN)
    assert len(out) == 1 and "جرب سند" in out[0] and "https://t.me/" in out[0], out
    print("PASS الأدمن المسموح له بيعمل دعوة")

    # 9) الأدمن ما يقدرش يضيف أدمن ولا يشيل المالك
    out = await run(text=f"/addadmin {STRANGER}", command=True, uid=ADMIN)
    assert len(out) == 1 and "صاحب سند" in out[0], out
    out = await run(text=f"/deladmin {OWNER}", command=True, uid=ADMIN)
    assert len(out) == 1 and "صاحب سند" in out[0], out
    assert bot.staff_can(OWNER, "invite", (OWNER,)), "المالك لسه مالك"
    print("PASS الأدمن ما بيوسّعش صلاحياته ولا بيلمس المالك")

    # 10) المالك بيسحب الصلاحية فورًا
    out = await run(text=f"/deladmin {ADMIN}", command=True, uid=OWNER)
    assert len(out) == 1 and "اتشالت" in out[0], out
    out = await run(text="/invite", command=True, uid=ADMIN)
    assert len(out) == 1 and "صاحب سند" in out[0], out
    print("PASS سحب الصلاحية بيمنع الأدمن فورًا")

    # 11) الوضع المفتوح: نفس الترحيب المعتمد بالحرف — مفيش نص ترحيب تاني
    app.bot_data["settings"] = dataclasses.replace(base, open_signup=True, admin_ids=(OWNER,))
    out = await run(text="/start", command=True, uid=B)
    assert len(out) == 2 and out[0] == bot.START_INVITED and out[1] == bot.FIRST_LOOK, out
    assert len(out[0]) == len(bot.START_INVITED), len(out[0])
    print("PASS الوضع المفتوح بيبعت نفس الترحيب المعتمد (371 حرف)")

    await app.shutdown()
    print("PASS: تدفق دعوات كامل على تيليجرام مزيّف — من غير شبكة ولا أرقام حقيقية")


asyncio.run(main())
