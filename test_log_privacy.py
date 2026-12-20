"""اللوج مافيهوش نص رسالة ولا معرّف تيليجرام حقيقي."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bot

src = Path(bot.__file__).read_text(encoding="utf-8")

# 1) مفيش سطر لوج بيطبع نص رسالة
for bad in ('text=%s', 'text=%r', 'body[:', 'reply.text[:'):
    for line in src.splitlines():
        if "log." in line and bad in line:
            raise AssertionError("content logged: " + line.strip())
print("no content in logs (PASS)")

# 2) مفيش user_id خام في أي سطر لوج
for line in src.splitlines():
    if ("log.info" in line or "log.warning" in line or "ADMIN_LOG" in line) and "user_id=%s" in line:
        raise AssertionError("raw user id in log: " + line.strip())
print("no raw user id (PASS)")

# 3) البصمة ثابتة، ٨ حروف، ومختلفة لكل مستخدم، ومش بتحتوي الرقم
a = bot.uid_tag(9206229379)
assert re.fullmatch(r"[0-9a-f]{8}", a), a
assert bot.uid_tag(9206229379) == a
assert bot.uid_tag(9206229380) != a
assert "9206229379" not in a
assert bot.uid_tag(None) and re.fullmatch(r"[0-9a-f]{8}", bot.uid_tag(None))
print("uid tag (PASS)")

# 4) سطر الرد فيه اللي طلبوه وبس
import logging, io
stream = io.StringIO()
handler = logging.StreamHandler(stream)
bot.log.addHandler(handler)
bot.log.setLevel(logging.INFO)
bot._reply_log(9206229379, "gemini", "نص سري جدًا لا يجب أن يظهر", status="ok")
handler.flush()
line = stream.getvalue().strip()
bot.log.removeHandler(handler)
assert "SANAD_REPLY" in line and "chars=" in line and "provider=gemini" in line and "rid=" in line, line
assert "سري" not in line and "9206229379" not in line, line
assert a in line, line
print("reply line (PASS)")

# 5) رقم الطلب بيتغير
r1, r2 = bot._next_rid(), bot._next_rid()
assert r1 != r2 and r1.startswith("r")
print("PASS: logs carry rid, hashed user tag, provider, chars, status only")
