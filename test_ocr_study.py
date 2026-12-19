"""OCR واستخراج نص من صورة + كروت مراجعة: التوجيه والنصوص بدون شبكة."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bot

# 1) كشف طلب استخراج النص
for caption in ("استخرج النص من الصورة", "اقرا اللي فيها", "حولها نص", "OCR"):
    assert bot.wants_ocr(caption), caption
for caption in ("اشرحلي الصورة", "لخصلي الصورة", "اعملي ايدت للصورة"):
    assert not bot.wants_ocr(caption), caption
print("OCR routing (PASS)")

# 2) نص الاستخراج: بيمنع الشرح والتأليف
assert "زي ما هو" in bot.OCR_SYSTEM
assert "من غير أي شرح" in bot.OCR_SYSTEM
assert "[مش واضح]" in bot.OCR_SYSTEM
assert "مفيش نص واضح" in bot.OCR_SYSTEM
print("OCR prompt (PASS)")

# 3) كروت المراجعة
for text in ("اعملي فلاش كاردز من النص ده", "اعمل كروت مراجعة", "امتحنّي في اللي فوق"):
    assert bot.wants_study(text), text
for text in ("لخصلي الملف", "ازيك", "احسب 2+2"):
    assert not bot.wants_study(text), text
assert "سؤال:" in bot.STUDY_SYSTEM and "جواب:" in bot.STUDY_SYSTEM
assert "٥ لـ١٠" in bot.STUDY_SYSTEM
print("study cards (PASS)")

# 4) الـOCR مش بيخطف مسار التعديل ولا مسار الشرح
assert not bot.wants_ocr("اعملي ايدت للصورة دي وخليها 8k")
assert not bot.wants_ocr("دي إيه")
print("PASS: OCR and study cards route without stealing edit/explain paths")
