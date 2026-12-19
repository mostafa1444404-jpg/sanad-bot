"""خصوصية الجروبات: مفيش كوكيز، مفيش نص مخزّن، والتنفيذ لازم يتفتح بنفسه."""
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bot

src = Path(bot.__file__).read_text(encoding="utf-8")

# 1) الكوكيز اتشالت خالص من الكود
assert "_cookie_args" not in src, "cookie args still in code"
assert "YT_COOKIES" not in src, "cookie path still in code"
assert "--cookies" not in src, "--cookies still passed to yt-dlp"
print("no cookies (PASS)")

# 2) ملف كوكيز من مستخدم بيترفض من غير ما يتفتح
class Doc:
    def __init__(self, name): self.file_name = name

assert bot._cookie_file(Doc("cookies.txt"))
assert bot._cookie_file(Doc("youtube_cookies (1).txt"))
assert bot._cookie_file(Doc("كوكيز.txt"))
assert not bot._cookie_file(Doc("report.pdf"))
assert not bot._cookie_file(Doc("notes.txt"))
print("cookie file refused (PASS)")

# 3) كلام الجروب العادي مش طلب
class Msg:
    def __init__(self, text): self.text = text

assert bot._group_invoked(Msg("ازيك يا جماعة، أخباركم إيه")) is None
assert bot._group_invoked(Msg("يا سند ازيك")) == "ازيك"
assert bot._group_invoked(Msg("سند لخص الكلام ده")) == "لخص الكلام ده"
print("plain group chatter ignored (PASS)")

# 4) التنفيذ مقفول افتراضيًا، والتنبيه هو الافتراضي
bot.init(tempfile.mkdtemp())
bot.set_group_protected(111, True)
assert bot.group_protected(111) is not None
assert bot.group_enforce(111) is False, "enforcement must default off"
bot.set_group_enforce(111, True)
assert bot.group_enforce(111) is True
bot.set_group_enforce(111, False)
assert bot.group_enforce(111) is False
assert bot.group_enforce(222) is False
print("warn-only default (PASS)")

# 5) ذاكرة التكرار بتخزن هاش مش نص
bot._REPEAT.clear(); bot._COPIES.clear()
secret = "رسالة سرية جدا عن حاجة شخصية مكتوبة في جروب"
bot._duplicate(333, 9, secret, now=0.0)
bot._copies(333, 9, secret, now=0.0)
stored = [b for _, b in bot._REPEAT[(333, 9)]] + [b for _, _, b in bot._COPIES[333]]
assert stored, "nothing stored"
for value in stored:
    assert re.fullmatch(r"[0-9a-f]{16}", value), value
    assert "سرية" not in value
print("PASS: no cookies, cookie files refused, warn-only default, hashes not text")
