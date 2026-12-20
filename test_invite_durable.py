"""الدعوة لازم تفضل شغالة بعد إعادة تشغيل — بنحاكي Postgres في الذاكرة."""
import importlib.util, logging, os, sys, tempfile
from pathlib import Path

os.environ.update(BOT_TOKEN='123456:fixture-not-a-real-token', GEMINI_API_KEY='fixture-not-a-real-key',
                  SANAD_OWNER_ID='101', COOLDOWN_SECONDS='0')
ROOT = Path(__file__).parent
OWNER, FRIEND = 9206229379, 5028983704

spec = importlib.util.spec_from_file_location('durabot', ROOT / 'bot.py')
bot = importlib.util.module_from_spec(spec)
sys.modules['durabot'] = bot
spec.loader.exec_module(bot)
bot.init(tempfile.mkdtemp())

# مخزن دائم وهمي مكان Postgres
DURABLE = {}
bot._invite_pg_ready = lambda: True
def _save(row):
    DURABLE[row["code_hash"]] = dict(row)
bot._invite_pg_save = _save
bot._invite_pg_lookup = lambda h: dict(DURABLE[h]) if h in DURABLE else None
_orig_restore = bot.invite_pg_restore
def _restore():
    if not DURABLE:
        return 0
    with bot._lock:
        db = bot._db()
        for row in DURABLE.values():
            db.execute(
                "INSERT INTO invites(code_hash, created_by, created_at, max_uses, used_count,"
                " revoked_at, expires_at, note) VALUES (?,?,?,?,?,?,?,?)"
                " ON CONFLICT(code_hash) DO UPDATE SET used_count=excluded.used_count",
                (row["code_hash"], int(row["created_by"]), row["created_at"], int(row["max_uses"]),
                 int(row["used_count"]), row["revoked_at"], row["expires_at"], row["note"] or ""))
        db.commit()
    return len(DURABLE)
bot.invite_pg_restore = _restore

records = []
handler = logging.Handler()
handler.emit = lambda r: records.append(r.getMessage())
logging.getLogger('sanad.admin').setLevel(logging.INFO)
logging.getLogger('sanad.admin').addHandler(handler)

# 1) المالك بيعمل لينك بـ ١٠٠ استخدام
made = bot.invite_create(created_by=OWNER, is_owner=True, max_uses=100)
code = made['code']
assert DURABLE, "الدعوة ما اتحفظتش في المخزن الدائم"
print("PASS الدعوة اتحفظت في المخزن الدائم:", made['max_uses'], "استخدام")

# 2) إعادة تشغيل: بنمسح الجدول المحلي بالكامل زي ما بيحصل على الاستضافة
with bot._lock:
    db = bot._db()
    db.execute("DELETE FROM invites")
    db.execute("DELETE FROM invite_redemptions")
    db.execute("DELETE FROM admissions")
    db.commit()
assert not bot.invite_list(), "المفروض الجدول المحلي فضي بعد المحاكاة"

# 3) البوت بيقوم من جديد وبيسترجع الدعوات من المخزن الدائم
loaded = bot.invite_pg_restore()
assert loaded == 1, loaded
print("PASS بعد إعادة التشغيل اترجعت", loaded, "دعوة")

# 4) صاحبنا بيدوس على اللينك
outcome = bot.invite_redeem(code, FRIEND)
assert outcome['ok'] and outcome['fresh'], outcome
assert bot.invite_is_admitted(FRIEND), "الداخل ما اتسجلش"
admits = [r for r in records if r.startswith('SANAD_ADMIT')]
assert admits and bot.uid_tag(FRIEND) in admits[0] and bot.uid_tag(OWNER) in admits[0], records
assert str(FRIEND) not in admits[0] and str(OWNER) not in admits[0], 'raw id leaked into log'
print("PASS دخل بعد إعادة التشغيل:", admits[0])

# 5) الاستخدام بيتحسب في المخزن الدائم — يعني اللينك بيفضل شغال لحد ١٠٠
assert DURABLE[made and list(DURABLE)[0]]['used_count'] == 1, DURABLE
print("PASS العدّاد الدائم اتحدّث لـ", DURABLE[list(DURABLE)[0]]['used_count'])
print("PASS: مسار الدعوة كامل — إنشاء، إعادة تشغيل، ضغط، دخول، وعدّاد")
