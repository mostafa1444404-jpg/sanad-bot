"""اختبارات الإصلاحات اللي طلعت من مراجعة ديسمبر ٢٠٢٦ (سلوك عادي + استقرار).

كل الاختبار هنا بيشتغل أوفلاين: مفيش شبكة، مفيش مفاتيح حقيقية، ومفيش قاعدة بيانات
حقيقية. البدائل (الموديل، الـsubprocess، وPostgres) كلها mocks بسيطة.
"""
from __future__ import annotations

import asyncio
import io
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("BOT_TOKEN", "123456:fixture-not-a-real-token")
os.environ.setdefault("GEMINI_API_KEY", "fixture-not-a-real-key")
os.environ["SANAD_SELFTEST_KEY"] = "audit-key"
os.environ.pop("DATABASE_URL", None)
# وضع البايلوت الخاص بيقيّد التذكيرات على المالك؛ الاختبار بيشتغل في الوضع العام
os.environ["SANAD_PRIVATE_PILOT"] = "false"

sys.path.insert(0, str(Path(__file__).parent))
import bot

bot.init(tempfile.mkdtemp())


class _Probe:
    """طلب وهمي على _HealthHandler من غير سوكيت حقيقي."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.wfile = io.BytesIO()
        self.status: int | None = None

    def send_response(self, code: int) -> None:
        self.status = code

    def send_header(self, key: str, value: str) -> None:
        pass

    def end_headers(self) -> None:
        pass

    def body(self) -> str:
        return self.wfile.getvalue().decode("utf-8", "ignore")


# ------------------------------------------- 1) فحص التشغيل /logtest بيرد فعلًا
async def _fake_chat(settings, system, history, user_text, max_tokens=0, **kwargs):
    return bot.Reply(text="تمم", provider="fixture", model="fixture-model")


bot.chat = _fake_chat

probe = _Probe("/logtest?key=audit-key&q=hi")
bot._HealthHandler.do_GET(probe)
body = probe.body()
assert probe.status == 200, (probe.status, body)
assert body.startswith("ok provider=fixture"), body
assert "UnboundLocalError" not in body
print("PASS: /logtest بيرد (كان بيرمي UnboundLocalError قبل الإصلاح)")

probe_fun = _Probe("/fun?key=audit-key&q=ازيك&chat=123&uid=5")
bot._HealthHandler.do_GET(probe_fun)
assert probe_fun.status == 200, (probe_fun.status, probe_fun.body())
print("PASS: /fun لسه شغال بعد تغيير اسم المتغير")

probe_bad = _Probe("/logtest?key=wrong&q=hi")
bot._HealthHandler.do_GET(probe_bad)
assert probe_bad.status in (403, 404), probe_bad.status
print("PASS: /logtest من غير المفتاح الصح مرفوض")


# ------------------------------- 2) سياسة اللينكات: عام http(s) بس، والباقي مرفوض
_real_gai = bot.socket.getaddrinfo
bot.socket.getaddrinfo = lambda host, port, *a, **k: [
    (bot.socket.AF_INET, bot.socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
try:
    assert bot._check_public_url("https://example.com/page") == "https://example.com/page"
finally:
    bot.socket.getaddrinfo = _real_gai
print("PASS: اللينك العام بيتقبل")

for refused in ("http://127.0.0.1/", "http://localhost:8080/x", "file:///etc/passwd"):
    try:
        bot._check_public_url(refused)
    except bot.MediaError:
        continue
    raise AssertionError("لينك مش مسموح اتقبل: " + refused)
print("PASS: عنوان الجهاز نفسه والبروتوكولات غير http مرفوضة")


# --------------------------------- 3) التذكير مايضيعش لو الإرسال فشل مؤقتًا
class _FlakyBot:
    def __init__(self) -> None:
        self.fail = True
        self.calls = 0

    async def send_message(self, user_id, text):
        self.calls += 1
        if self.fail:
            raise bot.TelegramError("fixture network blip")
        return SimpleNamespace(message_id=1)


flaky = _FlakyBot()
app = SimpleNamespace(bot=flaky)
rid = bot.add_reminder(424242, "اشرب مية", int(bot.time.time()) - 5)
assert asyncio.run(bot._deliver_due_reminders(app)) == 0
row = bot._db().execute("SELECT sent FROM reminders WHERE id=?", (rid,)).fetchone()
assert int(row["sent"]) == 0, "التذكير اتعلّم «اتبعت» وهو ماوصلش"
flaky.fail = False
assert asyncio.run(bot._deliver_due_reminders(app)) == 1
row = bot._db().execute("SELECT sent FROM reminders WHERE id=?", (rid,)).fetchone()
assert int(row["sent"]) == 1, "التذكير ما اتعلّمش بعد ما اتبعت"
print("PASS: التذكير بيفضل معلّق لو الإرسال فشل، وبيتبعت لما ينجح")

rid2 = bot.add_reminder(424243, "تذكير مش هيتسلم", int(bot.time.time()) - 5)
flaky.fail = True
for _ in range(bot.REMIND_MAX_SEND_FAILS):
    asyncio.run(bot._deliver_due_reminders(app))
row = bot._db().execute("SELECT sent FROM reminders WHERE id=?", (rid2,)).fetchone()
assert int(row["sent"]) == 1, "المحاولات مش بتتوقفش بعد الحد"
print("PASS: بعد %d محاولات فاشلة بيتوقف عن المحاولة" % bot.REMIND_MAX_SEND_FAILS)


# ------------------------------ 4) مسار الفيديو/الصوت مابيسيبش ملفات في /tmp
class _FakeProc:
    def __init__(self, out_path: str) -> None:
        self.out_path = out_path
        self.returncode = 0

    async def communicate(self):
        return (("%s\nعنوان تجريبي\n" % self.out_path).encode(), b"")

    def kill(self) -> None:
        pass


async def _fake_exec(*cmd, **kwargs):
    out_arg = cmd[cmd.index("-o") + 1]
    target_dir = os.path.dirname(out_arg)
    name = "fixture.mp4"
    with open(os.path.join(target_dir, name), "wb") as fh:
        fh.write(b"x" * 1024)
    return _FakeProc(os.path.join(target_dir, name))


_dl_before = {d for d in os.listdir(tempfile.gettempdir()) if d.startswith("sanad-dl-")}
_real_exec = bot.asyncio.create_subprocess_exec
bot.asyncio.create_subprocess_exec = _fake_exec
try:
    media_path, media_title = asyncio.run(bot._fetch_media("https://example.invalid/only-a-mock"))
finally:
    bot.asyncio.create_subprocess_exec = _real_exec

assert media_title == "عنوان تجريبي", media_title
assert os.path.exists(media_path), media_path
assert "sanad-dl-" not in media_path, "الملف لسه جوه مجلد التنزيل المؤقت"
_dl_after = {d for d in os.listdir(tempfile.gettempdir()) if d.startswith("sanad-dl-")}
assert not (_dl_after - _dl_before), "مجلد تنزيل مؤقت جديد اتساب ورا"
os.remove(media_path)
print("PASS: التنزيل الناجح بينقل الملف ويمسح المجلد المؤقت")


# -------------------- 5) التذكيرات في Postgres: إعادة محاولة الكتابة والإغلاق
class _FakeCur:
    def __init__(self, pg) -> None:
        self.pg = pg
        self._rows = []

    def execute(self, sql, params=None):
        flat = " ".join(sql.split())
        if flat.startswith("INSERT INTO sanad_reminders"):
            rid, uid, text, due, created = params
            self.pg.rows.setdefault(int(rid), {"user_id": uid, "text": text,
                                               "due_epoch": due, "created_at": created, "sent": 0})
        elif flat.startswith("UPDATE sanad_reminders SET sent=1"):
            rid = int(params[0])
            if rid not in self.pg.rows:
                raise RuntimeError("no such reminder")
            self.pg.rows[rid]["sent"] = 1
        elif flat.startswith("SELECT id,user_id,text,due_epoch,created_at"):
            self._rows = [(k, v["user_id"], v["text"], v["due_epoch"], v["created_at"])
                          for k, v in self.pg.rows.items() if not v["sent"]]

    def fetchall(self):
        return self._rows

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeConn:
    def __init__(self, pg) -> None:
        self.pg = pg

    def cursor(self):
        return _FakeCur(self.pg)

    def commit(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakePG:
    def __init__(self) -> None:
        self.rows: dict[int, dict] = {}
        self.fail = False

    def connect(self):
        if self.fail:
            raise RuntimeError("pg down")
        return _FakeConn(self)


pg = _FakePG()
bot._pg_dsn = lambda: "postgresql://fixture/db"
bot._pg_connect = pg.connect
bot._REMIND_PG_READY = True
bot._remind_pending_mirror.clear()
bot._remind_pending_drop.clear()

pg.fail = True
rid = bot.add_reminder(5150, "مكالمة", int(bot.time.time()) + 3600)
assert rid in bot._remind_pending_mirror, "تذكير اتنسى وقت عطل Postgres"
pg.fail = False
bot._flush_reminder_pg()
assert rid not in bot._remind_pending_mirror and pg.rows[rid]["sent"] == 0
bot.init(tempfile.mkdtemp())          # إعادة تشغيل: قاعدة محلية فاضية
assert bot.restore_reminders() >= 1
assert bot._db().execute("SELECT 1 FROM reminders WHERE id=?", (rid,)).fetchone() is not None
print("PASS: تذكير اتكتب بعد عطل Postgres ورجع بعد إعادة التشغيل")

rid2 = bot.add_reminder(5151, "حجز", int(bot.time.time()) + 3600)
assert pg.rows[rid2]["sent"] == 0
pg.fail = True
bot.mark_reminder_sent(rid2)
assert rid2 in bot._remind_pending_drop, "إغلاق فاشل في Postgres اتنسي"
pg.fail = False
bot._flush_reminder_pg()
assert pg.rows[rid2]["sent"] == 1 and rid2 not in bot._remind_pending_drop
bot.init(tempfile.mkdtemp())
bot.restore_reminders()
assert bot._db().execute("SELECT 1 FROM reminders WHERE id=?", (rid2,)).fetchone() is None, \
    "تذكير اتبعت رجع تاني بعد إعادة التشغيل"
print("PASS: إغلاق التذكير بيتعاد ومفيش إرسال مكرر بعد إعادة التشغيل")

bot._pg_dsn = lambda: ""
bot._remind_pending_mirror.clear()
bot._remind_pending_drop.clear()
bot.add_reminder(5152, "بدون قاعدة", int(bot.time.time()) + 3600)
assert not bot._remind_pending_mirror
print("PASS: من غير قاعدة بيانات مفيش طابور بيتجمّع")

print("PASS: كل إصلاحات المراجعة متغطية")


# ------------------- 6) فصل المالك عن الأدمن: مالك واحد، والأدمن صلاحياته المعرّفة
import dataclasses

OWNER = 700000111
ADMIN = 700000222
MEMBER = 700000333
STRANGER = 700000444


def _settings(**over):
    base = dataclasses.replace(bot.load(), admin_ids=(), invite_quota=0,
                               invite_max_outstanding=100, invite_pepper="fixture-pepper")
    return dataclasses.replace(base, **over)


def _clear_env():
    for name in ("OWNER_ID", "SANAD_OWNER_ID", "ADMIN_IDS"):
        os.environ.pop(name, None)


# (أ) المالك متعرّف عليه من OWNER_ID لوحده (المتغير اللي owner_id بيقراه أولًا)
_clear_env()
os.environ["OWNER_ID"] = str(OWNER)
try:
    assert OWNER in bot._owner_ids(_settings()), "المالك مش متعرّف عليه من OWNER_ID"
    assert bot.invite_role(_settings(), OWNER) == "owner"
finally:
    _clear_env()

# (ب) ونفس الحاجة مع SANAD_OWNER_ID
os.environ["SANAD_OWNER_ID"] = str(OWNER)
try:
    assert bot.invite_role(_settings(), OWNER) == "owner"
finally:
    _clear_env()
print("PASS: المالك بيتعرّف عليه من البيئة بس")

# (ج) الأدمن: بيتضاف من المالك بصلاحية invite، وبيفضل مش مالك
os.environ["OWNER_ID"] = str(OWNER)
try:
    settings = _settings()
    bot.staff_grant(ADMIN, by=OWNER, owner_ids=(OWNER,), scopes={"invite": True})
    assert bot.invite_role(settings, ADMIN) == "admin"
    assert bot._is_owner(settings, ADMIN) is False, "الأدمن اتحسب مالك"
    # الأدمن ما يقدرش يرقّي حد أو يلمس المالك — دي صلاحية مالك بس
    try:
        bot.staff_grant(MEMBER, by=ADMIN, owner_ids=(OWNER,), scopes={"full": True})
        raise AssertionError("الأدمن قدر يعمل أدمن")
    except bot.InviteError as exc:
        assert exc.reason == "not_owner", exc.reason
    # الغريب والعضو العادي: ممنوعين من الأمر (زي ما هو)
    assert bot.invite_role(settings, STRANGER) is None
    assert bot.invite_role(settings, MEMBER) is None
finally:
    _clear_env()
print("PASS: الأدمن صلاحياته المعرّفة بس، والمالك لوحده بيرقّي")

# (د) الأدمن محدود بحصة الأدمن، والمالك مش محدود بيها
os.environ["OWNER_ID"] = str(OWNER)
try:
    capped = _settings(invite_quota=2)
    for _ in range(2):
        bot.invite_create(created_by=ADMIN, is_owner=False, admin_quota=capped.invite_quota,
                          max_outstanding=capped.invite_max_outstanding)
    try:
        bot.invite_create(created_by=ADMIN, is_owner=False, admin_quota=capped.invite_quota,
                          max_outstanding=capped.invite_max_outstanding)
        raise AssertionError("الأدمن عدّى حصته")
    except bot.InviteError as exc:
        assert exc.reason == "quota", exc.reason

    owner_settings = _settings(invite_quota=1)
    for _ in range(3):     # المالك بيعمل أكتر من حصة الأدمن
        bot.invite_create(created_by=OWNER, is_owner=True, admin_quota=owner_settings.invite_quota,
                          max_outstanding=owner_settings.invite_max_outstanding)
finally:
    _clear_env()
print("PASS: الأدمن بحصته، والمالك من غير حد")

# (هـ) نص الرد بيوصف الدور والحد الحقيقي
owner_line = bot._invite_quota_line(role="owner", max_uses=10)
assert "١٠ استخدامات" in owner_line and "مفيش حد" in owner_line, owner_line
assert "استخدمت" not in owner_line, owner_line
assert "مفيش حد" in bot._invite_quota_line(role="owner", max_uses=1)
admin_line = bot._invite_quota_line(role="admin", max_uses=1, admin_quota=3, admin_live=1)
assert "١ من ٣" in admin_line and "فاضل ٢" in admin_line, admin_line
assert "مفيش حد" in bot._invite_quota_line(role="admin", max_uses=1, admin_quota=0)
print("PASS: كل دور بيشوف حده الحقيقي في الرد")

print("PASS: فصل المالك عن الأدمن متغطي")


# (و) أدمن بـfull ما بيتحوّلش مالك: مفيش تصعيد من الصلاحيات الموجودة
os.environ["OWNER_ID"] = str(OWNER)
try:
    settings = _settings()
    bot.staff_grant(ADMIN, by=OWNER, owner_ids=(OWNER,), scopes={"full": True})
    owners = bot._owner_ids(settings)
    assert ADMIN not in owners, "أدمن full دخل في قايمة المالكين"
    assert bot._is_owner(settings, ADMIN) is False
    assert bot.invite_role(settings, ADMIN) == "admin"
    # ولسه مش قادر يعمل أدمن ولا يلمس المالك
    try:
        bot.staff_grant(MEMBER, by=ADMIN, owner_ids=(OWNER,), scopes={"full": True})
        raise AssertionError("أدمن full قدر يرقّي")
    except bot.InviteError as exc:
        assert exc.reason == "not_owner", exc.reason
    # ومفيش أي إدخال staff بيتحوّل مالك حتى لو الصلاحية full
    for row in bot.staff_list():
        assert int(row["user_id"]) not in owners, row
finally:
    _clear_env()
print("PASS: أدمن full ما بيتحوّلش مالك ومفيش تصعيد")
