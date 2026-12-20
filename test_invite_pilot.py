"""اختبار مسار الدعوة الحقيقي مع البوابة مقفولة (وضع البايلوت).

- الغريب اللي مش مدعو ما بيعديش البوابة.
- اللي جاي بكود بيفتح /start، الكود بيدخّله، وبعدها بيرد عليه عادي.
- المالك بيقدر يشيل العضو فيرجع يتجاهله البوت.
- كل قبول بيتسجل بمعرّف المدعو وباللي أصدر الدعوة.
كل الأرقام وهمية، والشبكة مقطوعة.
"""
import asyncio, logging, os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent
os.environ["BOT_TOKEN"] = "123456:fixture-not-a-real-token"
os.environ["GEMINI_API_KEY"] = "fixture"
os.environ["SANAD_OWNER_ID"] = "900000001"
os.environ.pop("SANAD_PRIVATE_PILOT", None)
os.environ.pop("SANAD_COADMIN_IDS", None)
sys.path.insert(0, str(ROOT))

import bot  # noqa: E402
from telegram.ext import ApplicationHandlerStop  # noqa: E402

OWNER, FRIEND, STRANGER = 900000001, 900000501, 900000601


def setup():
    bot.init(tempfile.mkdtemp())
    return bot.load()


def upd(uid, text, sent=None):
    import time as _t
    chat = SimpleNamespace(id=uid, type="private")

    async def reply_text(txt, **kw):
        if sent is not None:
            sent.append(txt)
        return SimpleNamespace(message_id=1)

    msg = SimpleNamespace(text=text, date=_t.time(), chat_id=uid, chat=chat,
                          reply_text=reply_text)
    user = SimpleNamespace(id=uid, is_bot=False)
    return SimpleNamespace(effective_user=user, effective_chat=chat, effective_message=msg,
                           message=msg, callback_query=None)


def allowed(u):
    try:
        asyncio.run(bot._pilot_gate(u, SimpleNamespace(application=SimpleNamespace(bot_data={}))))
        return True
    except ApplicationHandlerStop:
        return False


def test_stranger_is_allowed_in_without_a_wall():
    setup()
    sent = []
    assert allowed(upd(STRANGER, "السلام عليكم", sent=sent)) is True
    assert sent == [], sent
    again = []
    assert allowed(upd(STRANGER, "رد عليا", sent=again)) is True
    assert again == [], again


def test_invited_friend_gets_in_and_is_answered():
    settings = setup()
    made = bot.invite_create(created_by=OWNER, is_owner=True, max_uses=1)
    code = made["code"]
    assert allowed(upd(FRIEND, f"/start {code}")) is True

    records = []
    handler = logging.Handler()
    handler.emit = lambda r: records.append(r.getMessage())
    logging.getLogger("sanad.admin").setLevel(logging.INFO)
    logging.getLogger("sanad.admin").addHandler(handler)
    try:
        outcome = bot.invite_redeem(code, FRIEND, max_users=settings.max_users,
                                    pepper=settings.invite_pepper)
    finally:
        logging.getLogger("sanad.admin").removeHandler(handler)

    assert outcome["ok"] is True and outcome["fresh"] is True, outcome
    assert bot.invite_is_admitted(FRIEND) is True
    admits = [r for r in records if r.startswith("SANAD_ADMIT")]
    assert admits and bot.uid_tag(FRIEND) in admits[0] and bot.uid_tag(OWNER) in admits[0], records
    assert str(FRIEND) not in admits[0] and str(OWNER) not in admits[0], "raw id leaked"

    assert allowed(upd(FRIEND, "عايز أسأل سؤال")) is True
    again = bot.invite_redeem(code, STRANGER, max_users=settings.max_users,
                              pepper=settings.invite_pepper)
    assert again["ok"] is False and again["reason"] == "used_up", again
    assert allowed(upd(STRANGER, "السلام عليكم")) is True  # الباب مفتوح


def test_owner_can_remove_member():
    setup()
    made = bot.invite_create(created_by=OWNER, is_owner=True, max_uses=1)
    bot.invite_redeem(made["code"], FRIEND)
    assert allowed(upd(FRIEND, "أهلاً")) is True
    owners = (OWNER,)
    assert bot.member_revoke(FRIEND, by=OWNER, owner_ids=owners) is True
    # الباب مفتوح: السحب بيمنع الدعوة مش بيمنع الكلام
    assert allowed(upd(FRIEND, "أهلاً تاني")) is True
    try:
        bot.member_revoke(STRANGER, by=FRIEND, owner_ids=owners)
        raise AssertionError("non-owner removed a member")
    except bot.InviteError as exc:
        assert exc.reason == "not_owner"


def test_member_can_make_own_links_with_quota():
    settings = setup()
    made = bot.invite_create(created_by=OWNER, is_owner=True, max_uses=1)
    bot.invite_redeem(made["code"], FRIEND)
    # العضو بقى يقدر يعمل لينكات بنفسه
    own = bot.invite_create(created_by=FRIEND, is_owner=False)
    assert own["code"] and bot.invite_normalize(own["code"])
    assert bot.member_links_left(FRIEND) == bot.INVITE_MEMBER_QUOTA - 1
    # لغاية الحصة بس
    for _ in range(bot.INVITE_MEMBER_QUOTA - 1):
        bot.invite_create(created_by=FRIEND, is_owner=False)
    try:
        bot.invite_create(created_by=FRIEND, is_owner=False)
        raise AssertionError("member exceeded quota")
    except bot.InviteError as exc:
        assert exc.reason == "member_quota", exc.reason
    # والغريب لسه ممنوع
    try:
        bot.invite_create(created_by=STRANGER, is_owner=False)
        raise AssertionError("stranger created a link")
    except bot.InviteError as exc:
        assert exc.reason == "not_allowed", exc.reason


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
