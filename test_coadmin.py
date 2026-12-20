"""اختبارات الأدمن المساعد: المالك بيدّي رقم تيليجرام، والشخص بيبقى أدمن
من غير ما يكلّم البوت الأول، وبصلاحيات المالك نفسها ما عدا إنه ما يقدرش
يشيل المالك، والمالك بس هو اللي بيشيل الأدمن.

كل الأرقام وهمية، والشبكة مقطوعة.
"""
import json, logging, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).parent
os.environ["SANAD_PRIVATE_PILOT"] = "false"
os.environ["SANAD_OWNER_ID"] = "900000001"
os.environ["BOT_TOKEN"] = "123456:fixture-not-a-real-token"
os.environ["GEMINI_API_KEY"] = "fixture"
os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(ROOT))

import bot  # noqa: E402

OWNER, COADMIN, OTHER, STRANGER = 900000001, 9251428022, 900000301, 900000401


def setup():
    bot.init(tempfile.mkdtemp())
    return bot.load()


def test_grant_by_owner_gives_full_rights_and_admits_without_message():
    settings = setup()
    owners = bot._owner_ids(settings)
    made = bot.staff_grant(COADMIN, by=OWNER, owner_ids=owners, scopes={"full": True})
    assert made["scopes"] == {"full": True}
    assert bot.staff_is_admin(COADMIN) is True
    # نفس حقوق المالك على كل صلاحية
    for action in bot.STAFF_SCOPES:
        assert bot.staff_can(COADMIN, action, owners) is True
    # متسجل إنه مدخل من غير دعوة ولا رسالة منه
    row = bot._db().execute("SELECT reason FROM admissions WHERE user_id = ?", (COADMIN,)).fetchone()
    assert row is not None and row["reason"] == "staff"
    # والسجل مكتوب بالفاعل
    audit = bot._db().execute(
        "SELECT actor, action, target FROM staff_audit ORDER BY id DESC LIMIT 1").fetchone()
    assert (audit["actor"], audit["action"], audit["target"]) == (OWNER, "staff_granted", COADMIN)


def test_non_owner_cannot_grant(caplog=None):
    settings = setup()
    owners = bot._owner_ids(settings)
    records = []
    handler = logging.Handler()
    handler.emit = lambda record: records.append(record.getMessage())
    logging.getLogger("sanad.admin").addHandler(handler)
    try:
        for actor in (COADMIN, STRANGER):
            try:
                bot.staff_grant(OTHER, by=actor, owner_ids=owners, scopes={"full": True})
                raise AssertionError("grant from non-owner was accepted")
            except bot.InviteError as exc:
                assert exc.reason == "not_owner"
        assert bot.staff_is_admin(OTHER) is False
    finally:
        logging.getLogger("sanad.admin").removeHandler(handler)
    denied = [line for line in records if "action=grant" in line]
    assert len(denied) == 2, records
    assert bot.uid_tag(COADMIN) in denied[0] and bot.uid_tag(STRANGER) in denied[1]
    assert str(COADMIN) not in denied[0] and str(STRANGER) not in denied[1], "raw id leaked"


def test_admin_cannot_remove_owner_or_other_admins():
    settings = setup()
    owners = bot._owner_ids(settings)
    bot.staff_grant(COADMIN, by=OWNER, owner_ids=owners, scopes={"full": True})
    bot.staff_grant(OTHER, by=OWNER, owner_ids=owners, scopes={"full": True})
    # الأدمن ما يقدرش يشيل المالك
    try:
        bot.staff_revoke(OWNER, by=COADMIN, owner_ids=owners)
        raise AssertionError("admin revoked the owner")
    except bot.InviteError as exc:
        assert exc.reason == "cannot_revoke_owner"
    # ولا يشيل أدمن تاني
    try:
        bot.staff_revoke(OTHER, by=COADMIN, owner_ids=owners)
        raise AssertionError("admin revoked another admin")
    except bot.InviteError as exc:
        assert exc.reason == "not_owner"
    assert bot.staff_is_admin(OTHER) is True


def test_owner_can_revoke_and_rights_disappear():
    settings = setup()
    owners = bot._owner_ids(settings)
    bot.staff_grant(COADMIN, by=OWNER, owner_ids=owners, scopes={"full": True})
    assert bot.staff_revoke(COADMIN, by=OWNER, owner_ids=owners) is True
    assert bot.staff_is_admin(COADMIN) is False
    assert bot.staff_can(COADMIN, "invite", owners) is False
    audit = bot._db().execute(
        "SELECT actor, action, target FROM staff_audit ORDER BY id DESC LIMIT 1").fetchone()
    assert (audit["actor"], audit["action"], audit["target"]) == (OWNER, "staff_revoked", COADMIN)


def test_ensure_coadmins_reads_env_and_is_idempotent():
    os.environ["SANAD_COADMIN_IDS"] = f"{COADMIN}, {OTHER}"
    try:
        settings = setup()
        bot.ensure_coadmins(settings)
        assert bot.staff_is_admin(COADMIN) is True
        assert bot.staff_is_admin(OTHER) is True
        # تشغيل تاني ما بيكررش صفوف
        bot.ensure_coadmins(settings)
        rows = bot.staff_list()
        assert len(rows) == 2, rows
        # المالك نفسه ما بيتحولش لأدمن ولا بيتشال
        os.environ["SANAD_COADMIN_IDS"] = str(OWNER)
        bot.ensure_coadmins(settings)
        assert bot.staff_is_admin(OWNER) is False
    finally:
        os.environ.pop("SANAD_COADMIN_IDS", None)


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
