"""الترجمة: كشف الطلب، تحديد اللغة الهدف، وتنضيف النص — بدون شبكة."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bot

# 1) كشف طلب الترجمة
for text in ("ترجم ده للإنجليزي", "ترجملي الكلام ده", "translate this", "ممكن ترجمة للنص ده"):
    assert bot.wants_translate(text), text
for text in ("ازيك يا صاحبي", "احسب 2+2", "اعمل كروت مراجعة", "اشرحلي الصورة"):
    assert not bot.wants_translate(text), text
print("translate routing (PASS)")

# 2) اللغة الهدف
assert bot.translate_target("ترجم للإنجليزي") == "الإنجليزية"
assert bot.translate_target("ترجم للعربي") == "العربية المصرية"
assert bot.translate_target("translate to french") == "الفرنسية"
assert bot.translate_target("ترجم للتركي") == "التركية"
assert bot.translate_target("ترجم ده") is None
print("target language (PASS)")

# 3) اللغة الافتراضية حسب لغة النص
assert bot.translate_default_target("Good morning everyone") == "العربية المصرية"
assert bot.translate_default_target("صباح الخير يا جماعة") == "الإنجليزية"
print("default target (PASS)")

# 4) تنضيف النص من كلمة الأمر واسم اللغة
assert bot.translate_payload("ترجم ده للإنجليزي أنا رايح البيت").endswith("أنا رايح البيت")
cleaned = bot.translate_payload("ترجم للإنجليزي Good morning my friend")
assert "Good morning my friend" in cleaned, cleaned
assert "إنجليزي" not in cleaned, cleaned
assert "ترجم" not in bot.translate_payload("ترجملي الجملة دي للفرنساوي")
print("payload (PASS)")

# 5) برومبت الترجمة بيمنع الشرح والإضافة
assert "ما تضيفش" in bot.TRANSLATE_SYSTEM
assert "الترجمة بس" in bot.TRANSLATE_SYSTEM
print("PASS: translation routes, picks the target language and keeps the payload clean")
