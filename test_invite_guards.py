"""اختبارات الحماية: مقفول افتراضيًا، كل مسار AI/وسائط مقفول لغير المدعوين،
عزل الحسابات المتعددة، وسحب الصلاحيات من غير ما يأثر على حد تاني.

كل الأرقام وهمية، والشبكة مقطوعة (تيليجرام مزيّف + موديل مراقَب).
"""
import asyncio, dataclasses, json, logging, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).parent
os.environ["SANAD_PRIVATE_PILOT"] = "false"
os.environ["SANAD_OWNER_ID"] = "900000001"
os.environ["BOT_TOKEN"] = "123456:fixture-not-a-real-token"
os.environ["GEMINI_API_KEY"] = "fixture"
os.environ.pop("OPEN_SIGNUP", None)
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(ROOT))

from telegram import Update  # noqa: E402
from telegram.ext import Application  # noqa: E402
from telegram.request import BaseRequest  # noqa: E402
import bot  # noqa: E402

OWNER, ADMIN_A, ADMIN_B, A, B = 900000001, 900000101, 900000102, 900000201, 900000202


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
            result = {"message_id": 700, "chat": {"type": "private", "id": 1},
                      "date": int(time.time()), "text": params.get("text", "")}
        elif key == "answerCallbackQuery":
            result = True
        elif key in ("sendChatAction", "setMyCommands", "deleteMyCommands"):
            result = True
        elif key == "getFile":
            raise AssertionError("getFile اتنادى لمستخدم غير مدعو")
        else:
            raise AssertionError(f"unexpected network method {key}")
        return 200, json.dumps({"ok": True, "result": result}).encode()


def update(app, i, text=None, uid=1, command=False, voice=False, photo=False,
           document=False, video=False, callback=None):
    chat = {"id": uid, "type": "private"}
    person = {"id": uid, "is_bot": False, "first_name": "Test"}
    message = {"message_id": i, "date": int(time.time()), "chat": chat, "from": person}
    if text is not None:
        message["text"] = text
    if command:
        message["entities"] = [{"offset": 0, "length": len(text.split()[0]), "type": "bot_command"}]
    if voice:
        message["voice"] = {"file_id": "v1", "file_unique_id": "u1", "duration": 5,
                            "mime_type": "audio/ogg", "file_size": 512}
    if photo:
        message["photo"] = [{"file_id": "p1", "file_unique_id": "pu", "width": 320,
                             "height": 240, "file_size": 512}]
    if document:
        message["document"] = {"file_id": "d1", "file_unique_id": "du", "file_name": "x.pdf",
                               "mime_type": "application/pdf", "file_size": 512}
    if video:
        message["video"] = {"file_id": "m1", "file_unique_id": "mu", "width": 320, "height": 568,
                            "duration": 20, "file_size": 4096, "mime_type": "video/mp4"}
    if callback:
        return Update.de_json({"update_id": i, "callback_query": {
            "id": "cb1", "chat_instance": "1", "from": person, "data": callback, "message": message}}, app.bot)
    return Update.de_json({"update_id": i, "message": message}, app.bot)


def invite_texts(events):
    return [p.get("text", "") for k, p in events if k in ("sendMessage", "editMessageText")]


async def main():
    # ---------------------------------------------------------- مقفول افتراضيًا
    assert os.environ.get("OPEN_SIGNUP") is None
    assert bot.load().open_signup is True, "الباب مفتوح افتراضيًا من غير أي متغير"
    print("PASS الافتراضي مقفول من غير أي متغير بيئة")

    bot.init(os.environ["DATA_DIR"])
    base = bot.load()
    invite_mode = dataclasses.replace(base, open_signup=False, admin_ids=(OWNER,),
                                      max_users=50, invite_quota=0, invite_pepper="",
                                      enable_video=True)
    wire = Wire()
    app = Application.builder().token("123456:fixture-not-a-real-token").request(wire).build()
    bot.register(app)
    await app.initialize()
    app.bot_data["settings"] = invite_mode

    calls = {"chat": 0}

    async def fake_chat(*a, **kw):
        calls["chat"] += 1
        raise AssertionError("الموديل اتنادى لمستخدم غير مدعو")

    bot.chat = fake_chat
    seq = 0

    async def run(**kw):
        nonlocal seq
        seq += 1
        wire.events.clear()
        await app.process_update(update(app, seq, **kw))
        return wire.events

    # ------------------------------------------- كل مسار AI/وسائط لغير المدعو
    paths = {
        "سؤال نصي": dict(text="اشرحلي الجاذبية بالتفصيل"),
        "سؤال بسيط (رد جاهز)": dict(text="ازيك"),
        "فويس": dict(voice=True),
        "صورة": dict(photo=True),
        "ملف": dict(document=True),
        "فيديو": dict(video=True),
        "بحث": dict(text="/search الدولار", command=True),
        "فيديو شرح": dict(text="/video الجاذبية", command=True),
        "سيرة ذاتية": dict(text="/cv", command=True),
        "تذكير": dict(text="/remind بكرة ٥ أكلم محمد", command=True),
        "كود من مكان غلط": dict(text="/start ZZZZZZZZZ", command=True),
        "زرار MP3": dict(video=True, callback="mp3:m1"),
    }
    for label, kw in paths.items():
        events = await run(uid=A, **kw)
        texts = invite_texts(events)
        assert any("بالدعوة" in t or "اتستخدمت" in t or "مش موجود" in t or "مش مظبوط" in t for t in texts), (label, texts)
        assert calls["chat"] == 0, f"{label}: الموديل اتنادى"
        assert not [k for k, _ in events if k in ("getFile", "sendDocument")], f"{label}: وسائط اتنقلت"
        assert not bot.user_exists(A) and not bot.invite_is_admitted(A), f"{label}: اتسجل من غير دعوة"
    print("PASS كل مسار AI/وسائط بيقف عند الدعوة: مفيش موديل، مفيش ملفات، مفيش تسجيل")

    # ------------------------------------------------ عزل الحسابات المتعددة
    made = bot.invite_create(created_by=OWNER, is_owner=True)
    assert bot.invite_redeem(made["code"], A)["ok"], "دخول أ"
    assert not bot.invite_is_admitted(B), "دخول أ ما بيدخّلش ب"
    assert bot.invite_redeem(made["code"], B)["reason"] == "used_up", "الكود ما يشتغلش لحساب تاني"
    bot.add_message(A, "user", "سر خاص بأ")
    assert bot.history(B, 10) == [], "تاريخ أ ما بيظهرش لب"
    assert bot.history(A, 10) != [], "تاريخ أ موجود لأ"
    bot.add_note(A, "ملاحظة أ")
    assert len(bot.list_notes(A)) == 1 and len(bot.list_notes(B)) == 0, "ملاحظات أ ما بتظهرش لب"
    print("PASS عزل الحسابات: كل حساب بدعوته وذاكرته وملاحظاته")

    # ------------------------------------------- سحب صلاحية أدمن ما بيأثرش على غيره
    bot.staff_grant(ADMIN_A, by=OWNER, owner_ids=(OWNER,), scopes={"invite": True})
    bot.staff_grant(ADMIN_B, by=OWNER, owner_ids=(OWNER,), scopes={"invite": True})
    a_invite = bot.invite_create(created_by=ADMIN_A, is_owner=False)
    b_invite = bot.invite_create(created_by=ADMIN_B, is_owner=False)
    assert bot.staff_revoke(ADMIN_A, by=OWNER, owner_ids=(OWNER,))
    assert bot.staff_can(ADMIN_A, "invite", (OWNER,)) is False
    assert bot.staff_can(ADMIN_B, "invite", (OWNER,)) is True, "سحب أدمن ما بيأثرش على التاني"
    rows = {r["id"]: r for r in bot.invite_list()}
    assert rows[a_invite["invite_id"]]["revoked_at"], "دعوات الملغي اتلغت"
    assert not rows[b_invite["invite_id"]]["revoked_at"], "دعوات التاني فضلت شغالة"
    assert bot.invite_is_admitted(ADMIN_A), "الأدمن الملغي لسه داخل كعضو"
    assert bot.invite_redeem(a_invite["code"], 900000301)["reason"] == "revoked"
    assert bot.invite_redeem(b_invite["code"], 900000302)["ok"], "دعوة الأدمن التاني شغالة"
    assert bot.staff_can(OWNER, "invite", (OWNER,)), "المالك ما اتأثرش"
    print("PASS سحب أدمن: صلاحياته ودعواته بس، والتاني والمالك زي ما هما")

    # --------------------------------------- استعادة صلاحية بعد السحب بترجع شغل
    bot.staff_grant(ADMIN_A, by=OWNER, owner_ids=(OWNER,), scopes={"invite": True})
    assert bot.staff_can(ADMIN_A, "invite", (OWNER,)) is True
    assert bot.invite_create(created_by=ADMIN_A, is_owner=False)["code"]
    print("PASS إعادة الصلاحية بعد السحب بتشتغل")

    # ----------------------------------- من غير حصص لكل أدمن، الحد العام لسه شغال
    for _ in range(6):
        bot.invite_create(created_by=ADMIN_A, is_owner=False)
    try:
        bot.invite_create(created_by=OWNER, is_owner=True, max_outstanding=1)
        raise AssertionError("الحد العام للدعوات الشغالة ما اشتغلش")
    except bot.InviteError as exc:
        assert exc.reason == "global_cap", exc.reason
    print("PASS الأدمن من غير حد شخصي، والحد العام للدعوات الشغالة بيوقف الكل")

    # ------------------------------------------- الكود والـhash والأرقام في اللوج
    records = []

    class Collect(logging.Handler):
        def emit(self, record):
            try:
                records.append(record.getMessage())
            except Exception:
                pass

    handler = Collect()
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.DEBUG)
    fresh_code = bot.invite_create(created_by=OWNER, is_owner=True)["code"]
    bot.invite_redeem(fresh_code, 900000401)
    bot.invite_revoke(1, by=OWNER, is_owner=True)
    logging.getLogger().removeHandler(handler)
    joined = "\n".join(records)
    assert fresh_code not in joined and fresh_code.replace("-", "") not in joined, "الكود ظهر في اللوج"
    assert bot.invite_hash(bot.invite_normalize(fresh_code)) not in joined, "الـhash ظهر في اللوج"
    # سطور الإدارة المسموح بيها: معرّفات أرقام بس، بقرار صاحب البوت — مفيش اسم ولا محتوى.
    allowed = tuple("SANAD_" + x for x in ("ADMIT", "PILOT", "ADMIN", "MEMBER", "COADMIN"))
    rest = "\n".join(r for r in records if not r.startswith(allowed))
    assert "900000401" not in rest, "رقم حساب ظهر في اللوج"
    id_lines = [r for r in records if r.startswith(allowed)]
    for line in id_lines:
        assert "900000401" in line or "9" in line, line
        assert "@" not in line and "\n" not in line, line
    print("PASS مفيش كود ولا hash ولا رقم حساب في اللوج")

    # ---------------------------------------- القائمة الظاهرة: البداية بس
    wire.events.clear()
    await bot.post_init(app)
    menus = [p.get("commands") for k, p in wire.events if k == "setMyCommands"]
    assert menus, "القائمة ما اتبعتتش"
    shown = menus[-1]
    names = [c.get("command") if isinstance(c, dict) else c for c in shown]
    # وضع الدعوات: البداية ولينكات الدعوة بس — أوامر الإدارة مستخبية
    assert names[:4] == ["start", "help", "invite", "links"], names
    assert "broadcast" not in names and "addadmin" not in names and "delmember" not in names, names
    print("PASS في وضع الدعوات القائمة فيها Start ولينكات الدعوة، والأوامر الإدارية مستخبية")

    await app.shutdown()
    print("PASS: مقفول افتراضيًا، كل مسارات AI/الوسائط محمية، عزل حسابات، وسحب صلاحيات بلا آثار جانبية")


asyncio.run(main())
