"""حماية الجروبات: تكرار، نسخ ولصق، وإيموجي زيادة — بدون شبكة."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bot

# 1) تطبيع النص: التشكيل والعلامات والحروف المكررة مش بتفرق
assert bot._norm_text("أناااااااااا مبسووووووووووط!!!") == bot._norm_text("انا مبسوط"), "norm"
assert bot._norm_text("ســـلام") == bot._norm_text("سلام"), "norm tatweel/combining"
print("normalisation (PASS)")

# 2) التكرار: نفس الشخص ٣ مرات في ٥ دقايق
chat, user = 9001, 501
assert bot._duplicate(chat, user, "اشتروا من الرابط ده دلوقتي حالا", now=0.0) is None
assert bot._duplicate(chat, user, "اشتروا من الرابط ده دلوقتي حالا", now=5.0) is None
assert bot._duplicate(chat, user, "اشتروا من الرابط ده دلوقتي حالا!", now=10.0) == "تكرار"
# رسالة تانية مالهاش علاقة
assert bot._duplicate(chat, user, "حد عنده فكرة عن المذاكرة النهاردة؟", now=11.0) is None
# بعد ما النافذة تعدي، العداد يبدأ من الأول
assert bot._duplicate(chat, user, "اشتروا من الرابط ده دلوقتي حالا", now=400.0) is None
# الرسايل القصيرة (تمام/ايوه) مش تكرار
short_chat = 9002
for i in range(4):
    assert bot._duplicate(short_chat, user, "تمام", now=float(i)) is None
print("duplicate (PASS)")

# 3) نسخ ولصق: نفس النص من ٣ أشخاص مختلفين في دقيقتين
copy_chat = 9003
spam = "اكسب فلوس من البيت وانتي قاعد من غير مجهود خالص"
assert bot._copies(copy_chat, 11, spam, now=0.0) is None
assert bot._copies(copy_chat, 12, spam, now=1.0) is None
assert bot._copies(copy_chat, 13, spam, now=2.0) == "نسخ ولصق"
# نفس الشخص بيكرر مش نسخ ولصق
solo_chat = 9004
for uid in (11, 11, 11, 11):
    assert bot._copies(solo_chat, uid, spam, now=3.0) is None
# كلام عادي من ٣ أشخاص مش نسخ ولصق
chat_chat = 9005
for i, text in enumerate(("ازيك يا جماعة أخباركم إيه", "الحمد لله تمام وانت عامل إيه", "كله تمام ربنا يكرمك يا رب")):
    assert bot._copies(chat_chat, 20 + i, text, now=4.0) is None
print("copies (PASS)")

# 4) إيموجي زيادة وكابس
assert bot._shouting("🎉" * 12 + " مبروك") == "إيموجي زيادة"
assert bot._shouting("HELLO EVERYONE THIS IS A VERY LONG SHOUTING MESSAGE HERE") == "كتابة كابس"
assert bot._shouting("مبروك يا صاحبي، ربنا يوفقك في اللي جاي") is None
assert bot._shouting("🎉🎉 مبروك") is None
print("shouting (PASS)")

# 5) الكلام العادي مش بيتمسك
for text in ("ازيك يا جماعة", "ممكن حد يساعدني في الواجب", "اللينك ده مفيد جدا للكل"):
    assert bot._duplicate(9006, 77, text, now=50.0) is None
    assert bot._copies(9006, 77, text, now=51.0) is None
print("PASS: group spam guard flags repeats, copies and shouting without touching normal chat")
