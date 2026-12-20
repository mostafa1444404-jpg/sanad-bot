"""سند منفّذ: البرومبت، حزمة المذاكرة، والسيرة من كلام عادي."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bot

src = Path(bot.__file__).read_text(encoding="utf-8")

# 1) قاعدة التنفيذ موجودة في البرومبت
for must in ("نفّذ، ما توصفش", "خطة يوم بيوم", "توصية واحدة", "خطوة عملية واحدة"):
    assert must in src, must
assert "ردودك قصيرة: سطرين لـ٤ سطور. لو محتاج تفصيل" not in src
print("doer rules (PASS)")

# 2) حزمة المذاكرة
for text in ("دي محاضرة عن الخلية", "لخص وامتحني", "عايز كروت وامتحان", "امتحان تجريبي"):
    assert bot.wants_study_pack(text), text
assert not bot.wants_study_pack("ازيك يا صاحبي")
for part in ("ملخص", "كروت مراجعة", "امتحان تجريبي", "الإجابات"):
    assert part in bot.STUDY_PACK_SYSTEM, part
print("study pack (PASS)")

# 3) السيرة الذاتية من كلام عادي
for text in ("عايز سيرة ذاتية", "اعمل سي في", "محتاج CV"):
    assert bot._wants_cv_text(text), text
assert not bot._wants_cv_text("ازيك")
assert not bot._wants_cv_text("اشرحلي يعني إيه سيرة ذاتية في التاريخ " * 5)
print("cv from text (PASS)")
print("PASS: Sanad executes — rules, study pack, CV flow")

# 4) النبرة: من غير دلع مكرر ولا وعود ولا افتراض إن فيه حاجة مبعوتة
for must in ("الدلع المكرر ممنوع", "ممنوع توعد بحاجة مش هتعملها", "متفترضش إن المستخدم بعت"):
    assert must in src, must
assert "ابعت الصورة الأول وأنا أعدّلها على طول" not in src
assert "عايز أعدّل الصورة اللي بعتها قبل كده؟" in src
print("tone (PASS)")
