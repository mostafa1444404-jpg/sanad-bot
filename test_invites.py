"""اختبارات الدعوات: كود آمن، استخدام مرة واحدة، سعة، صلاحيات، وسباق حقيقي.

كل الأرقام هنا وهمية (90xxxxxxxx) — مفيش أي رقم حقيقي ولا كود بيتسجل في اللوج.
"""
import os, sqlite3, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).parent
os.environ.setdefault("BOT_TOKEN", "123456:x")
os.environ.setdefault("GEMINI_API_KEY", "k")
os.environ["SANAD_PRIVATE_PILOT"] = "false"
sys.path.insert(0, str(ROOT))
import bot  # noqa: E402


def fresh():
    bot.init(tempfile.mkdtemp())


def ok(cond, label):
    assert cond, label
    print("PASS", label)


# ---------------------------------------------------------------- الكود نفسه
fresh()
codes = {bot.invite_new_code() for _ in range(3000)}
ok(len(codes) == 3000, "3000 كود عشوائي من غير تكرار")
ok(all(len(c) == 9 and set(c) <= set(bot.INVITE_ALPHABET) for c in codes), "طول وشكل الكود ثابت")
ok(not (set(bot.INVITE_ALPHABET) & set("01OIL")), "مفيش حروف/أرقام بتتلخبط (0 1 O I L)")
ok(bot.invite_normalize(" abc-def ghk ") == "ABCDEFGHK", "المسافات والشرطات بتتشال")
ok(bot.invite_normalize("٤٥٦٧٨٩٢٣٤") == "456789234", "الأرقام العربية بتتحول")
ok(bot.invite_normalize("abcdefghk") == "ABCDEFGHK", "الحروف الصغيرة بتتحول")
ok(bot.invite_format("ABCDEFGHK") == "ABC-DEF-GHK", "العرض بمجموعات")
ok(bot.invite_is_shape("ABC") is False and bot.invite_is_shape("ABCDEFGH0") is False,
   "كود ناقص أو فيه حرف ممنوع بيترفض")
ok(bot.invite_hash("ABCDEFGHK", "p1") != bot.invite_hash("ABCDEFGHK", "p2"), "الـpepper بيغيّر الـhash")
ok(bot.invite_hash("ABCDEFGHK") != "ABCDEFGHK", "المخزّن مش الكود نفسه")

# ------------------------------------------------------- استخدام مرة واحدة
fresh()
made = bot.invite_create(created_by=900000001, is_owner=True)
ok(len(made["code"]) == 11 and made["max_uses"] == 1, "دعوة افتراضية باستخدام واحد")
first = bot.invite_redeem(made["code"], 900000010)
ok(first["ok"] and first["reason"] == "redeemed", "أول استخدام نجح")
second = bot.invite_redeem(made["code"], 900000011)
ok(not second["ok"] and second["reason"] == "used_up", "تاني استخدام اترفض: used_up")
ok(bot.invite_is_admitted(900000010) and not bot.invite_is_admitted(900000011), "الداخل بس اتسجل")

# نفس المستخدم بدعوة تانية: مش بياخد مكان حد، والدعوة التانية ما بتتحرقش
other = bot.invite_create(created_by=900000001, is_owner=True)
again = bot.invite_redeem(other["code"], 900000010)
ok(again["ok"] and again["reason"] == "already" and again["fresh"] is False, "المستخدم الداخل مش بيتحسب تاني")
rows = {r["id"]: r for r in bot.invite_list()}
ok(rows[other["invite_id"]]["used_count"] == 0, "الدعوة التانية ما اتستخدمتش")

# كود بأشكال كتابة مختلفة
third = bot.invite_create(created_by=900000001, is_owner=True)
messy = " " + third["code"].lower().replace("-", " ") + " "
ok(bot.invite_redeem(messy, 900000012)["ok"], "نفس الكود بحروف صغيرة ومسافات بيشتغل")

# ------------------------------------------------------------------ الإلغاء
fourth = bot.invite_create(created_by=900000001, is_owner=True)
ok(bot.invite_revoke(fourth["invite_id"], by=900000001, is_owner=True), "المالك بيلغي الدعوة")
ok(bot.invite_redeem(fourth["code"], 900000013)["reason"] == "revoked", "الدعوة الملغية اترفضت")

# ------------------------------------------------------------------ الانتهاء
fifth = bot.invite_create(created_by=900000001, is_owner=True, ttl_hours=1)
ok(bot.invite_redeem(fifth["code"], 900000014, now=time.time() + 7200)["reason"] == "expired",
   "الدعوة المنتهية اترفضت")

# -------------------------------------------------------------------- السعة
fresh()
full = bot.invite_create(created_by=900000001, is_owner=True)
bot.invite_redeem(full["code"], 900000020)
cap = bot.invite_capacity(1)
ok(cap["admitted"] == 1 and cap["remaining"] == 0 and cap["near_full"], "حساب السعة صح")
waiting = bot.invite_create(created_by=900000001, is_owner=True)
res = bot.invite_redeem(waiting["code"], 900000021, max_users=1)
ok(not res["ok"] and res["reason"] == "at_capacity", "السعة الكاملة بتوقف الدخول بلطف")
ok({r["id"]: r for r in bot.invite_list()}[waiting["invite_id"]]["used_count"] == 0,
   "الدعوة ما اتحرقتش وهي مستنية")
ok(bot.invite_redeem(waiting["code"], 900000021, max_users=5)["ok"], "لما السعة تزيد الدعوة بتشتغل")

# ------------------------------------------------- الكود مش متخزن صريح
fresh()
saved = bot.invite_create(created_by=900000001, is_owner=True)
plain = bot.invite_normalize(saved["code"])
db = bot._db()
dump = []
for table in ("invites", "invite_redemptions", "admissions", "staff_audit", "invite_attempts"):
    for row in db.execute(f"SELECT * FROM {table}").fetchall():
        dump.append("|".join(str(v) for v in tuple(row)))
ok(all(plain not in line for line in dump), "الكود مش موجود صريح في أي جدول")
db.execute("PRAGMA wal_checkpoint(FULL)")
raw = Path(bot._path).read_bytes()
ok(plain.encode() not in raw, "الكود مش موجود صريح في ملف القاعدة نفسه")

# -------------------------------------------------------------- سباق حقيقي
fresh()
race = bot.invite_create(created_by=900000001, is_owner=True)
child = f'''
import sys
sys.path.insert(0, {str(ROOT)!r})
import bot
bot.init({str(Path(bot._path).parent)!r})
print(bot.invite_redeem({race["code"]!r}, int(sys.argv[1]))["reason"])
'''
env = dict(os.environ)
procs = [subprocess.Popen([sys.executable, "-c", child, str(900001000 + i)],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
         for i in range(6)]
outs = [p.communicate()[0].strip() for p in procs]
ok(outs.count("redeemed") == 1 and outs.count("used_up") == 5, f"ستة عمليات في نفس اللحظة: داخل واحد بس {outs}")
ok(bot.invite_admitted_count() == 1, "سجل الدخول فيه واحد بس")

# --------------------------------------------------------- محاولات خاطئة
fresh()
good = bot.invite_create(created_by=900000001, is_owner=True)
for _ in range(bot.INVITE_ATTEMPT_LIMIT):
    bot.invite_redeem("ZZZZZZZZZ", 900000030)
blocked = bot.invite_redeem(good["code"], 900000030)
ok(blocked["reason"] == "rate_limited", "بعد ٥ محاولات غلط بيتمنع مؤقتًا")
later = bot.invite_redeem(good["code"], 900000030, now=time.time() + bot.INVITE_ATTEMPT_WINDOW + 1)
ok(later["ok"], "بعد ما المدة تعدي يقدر يدخل بالكود الصح")
ok(bot.invite_redeem("ABC", 900000031)["reason"] == "bad_code", "كود قصير بيترفض من غير لمس القاعدة")

# --------------------------------------------------------- الصلاحيات
fresh()
OWNER, ADMIN, STRANGER, TARGET = 900000001, 900000002, 900000003, 900000004
try:
    bot.staff_grant(ADMIN, by=STRANGER, owner_ids=(OWNER,))
    ok(False, "غير المالك ما يقدرش يضيف أدمن")
except bot.InviteError as exc:
    ok(exc.reason == "not_owner", "غير المالك ما يقدرش يضيف أدمن")
try:
    bot.staff_grant(OWNER, by=OWNER, owner_ids=(OWNER,))
    ok(False, "المالك ما بيتحولش لأدمن")
except bot.InviteError as exc:
    ok(exc.reason == "already_owner", "المالك ما بيتحولش لأدمن")
made = bot.staff_grant(ADMIN, by=OWNER, owner_ids=(OWNER,), scopes={"invite": True})
ok(made["scopes"] == {"invite": True}, "الأدمن بياخد صلاحية الدعوات بس")
ok(bot.staff_can(ADMIN, "invite", (OWNER,)) and not bot.staff_can(ADMIN, "ban", (OWNER,)),
   "الصلاحية بتشتغل في حدودها بس")
ok(bot.staff_can(ADMIN, "broadcast", (OWNER,)) is False, "الأدمن مش بيبعت لكل الناس افتراضيًا")
try:
    bot.invite_create(created_by=STRANGER, is_owner=False)
    ok(False, "غير الأدمن ما يعملش دعوة")
except bot.InviteError as exc:
    ok(exc.reason == "not_allowed", "غير الأدمن ما يعملش دعوة")
for i in range(3):
    bot.invite_create(created_by=ADMIN, is_owner=False, admin_quota=3)
try:
    bot.invite_create(created_by=ADMIN, is_owner=False, admin_quota=3)
    ok(False, "الأدمن ما يعديش حصته")
except bot.InviteError as exc:
    ok(exc.reason == "quota", "الأدمن ما يعديش حصته (٣)")
try:
    bot.staff_revoke(OWNER, by=OWNER, owner_ids=(OWNER,))
    ok(False, "المالك ما يتشالش")
except bot.InviteError as exc:
    ok(exc.reason == "cannot_revoke_owner", "المالك ما يتشالش")
try:
    bot.staff_revoke(OWNER, by=ADMIN, owner_ids=(OWNER,))
    ok(False, "الأدمن ما يشيلش المالك")
except bot.InviteError as exc:
    # الرفض مقصود: المالك ما بيتشالش — والسبب بقى صريح (cannot_revoke_owner)
    ok(exc.reason in {"not_owner", "cannot_revoke_owner"}, "الأدمن ما يشيلش المالك")
live_before = [r for r in bot.invite_list(ADMIN) if not r["revoked_at"]]
ok(len(live_before) == 3, "دعوات الأدمن متسجلة باسمه")
ok(bot.staff_revoke(ADMIN, by=OWNER, owner_ids=(OWNER,)), "المالك شال الأدمن")
ok(bot.staff_can(ADMIN, "invite", (OWNER,)) is False, "الصلاحية اتشالت فورًا")
ok(all(r["revoked_at"] for r in bot.invite_list(ADMIN)), "دعوات الأدمن الملغي اتلغت كلها")
ok(bot.invite_is_admitted(ADMIN), "الأدمن لسه داخل البوت كعضو عادي")

# ------------------------------------------------------------------ السجل
audit = [tuple(r) for r in bot._db().execute("SELECT action, detail FROM staff_audit").fetchall()]
actions = {a for a, _ in audit}
ok({"staff_granted", "staff_revoked", "invites_cancelled", "invite_created"} <= actions, "كل العمليات متسجلة")
ok(all(len(d) <= 40 for _, d in audit), "السجل بكود سبب قصير بس، من غير نص رسايل")

print("PASS: دعوات بكود آمن، مرة واحدة، سعة بتستنى، صلاحيات محددة وقابلة للسحب، وسجل بلا محتوى")
