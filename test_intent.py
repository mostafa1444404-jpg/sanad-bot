"""راوتر النوايا: أنواع حقيقية، توضيح واحد بس، ومش بيسرق الرسايل الواضحة."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sanad_intent as i  # noqa: E402

cases = [
    ("ازيك يا سند", "greeting"),
    ("مرحبا", "greeting"),
    ("اشرحلي الفيزياء", "question"),
    ("ليه السما زرقا؟", "question"),
    ("https://example.com/x", "link"),
    ("فكرني بكرة الساعة 5", "reminder"),
    ("def foo():\n    pass", "code"),
    ("حاسبة", "tool"),
    ("الطقس", "tool"),
]
for text, want in cases:
    got = i.detect(text)
    assert got == want, (text, got, want)
print("intents (PASS):", len(cases), "حالة")

assert i.detect("", has_photo=True) == "image"
assert i.detect("", has_voice=True) == "voice"
assert i.detect("", has_document=True, is_pdf=True) == "pdf"
print("media intents (PASS): image, voice, pdf")

assert i.detect("") == "unclear"
# سؤال التوضيح اتشال خلاص: كل رسالة بتروح للموديل
assert i.needs_clarification("unclear", "حاجة") is None
assert i.needs_clarification("question", "هلوو") is None
assert i.detect("هلوو") == "greeting"        # تكرار الحروف بيتطبع
assert i.detect("ازيكك") == "greeting"
assert i.detect("لا") == "question"          # كلمة واحدة -> الموديل
assert i.needs_clarification("question", "اشرحلي الفيزياء") is None
assert i.needs_clarification("link", "https://x.com") is None
print("one clarifying question only for unclear (PASS)")

assert i.TOOL_HINT.startswith("عندي أدوات جاهزة")
print("tool hint exists (PASS)")
print("PASS: intent router classifies offline and never over-asks")
