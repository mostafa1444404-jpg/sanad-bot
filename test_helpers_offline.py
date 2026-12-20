"""اختبارات أوفلاين للوظايف العادية في الأدوات المساعدة (من غير شبكة ولا مفاتيح).

الهدف: نتأكد إن المسارات اللي المستخدم بيشوفها شغالة فعلًا، بمكتبات مثبّتة
محليًا وملفات مؤقتة بنولّدها هنا.
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import sanad_image
import sanad_intent
import sanad_office
import sanad_pdf
import sanad_sheet
import sanad_tools

WORK = Path(tempfile.mkdtemp(prefix="sanad-helpers-"))

# ------------------------------------------------------------ أدوات يومية
assert "360" in sanad_tools.calculator("احسب 12*30")
assert "25" in sanad_tools.calculator("احسب 100/4")
assert sanad_tools.calculator("ازيك يا سند") is None
print("PASS: الحاسبة")

assert "50" in sanad_tools.percentage("نسبة 25 من 200")
assert "12.5" in sanad_tools.percentage("25 من 200 كام في المية")
print("PASS: النسبة")

assert "10,000" in sanad_tools.convert("10 كلم الى متر")
assert "86" in sanad_tools.convert("30 سيلزيوس الى فهرنهايت")
assert "مش من نفس النوع" in sanad_tools.convert("5 كجم الى متر")
assert sanad_tools.convert("كلام عادي") is None
print("PASS: تحويل الوحدات والحرارة")

assert sanad_tools.timer_seconds("مؤقت 5 دقايق") == 300
assert sanad_tools.timer_seconds("مؤقت 90 ثانية") == 90
assert sanad_tools.timer_seconds("مؤقت 10 ساعات") == 6 * 3600
assert sanad_tools.timer_seconds("كلام عادي") is None
print("PASS: المؤقت (مع الحد الأقصى)")

pw = sanad_tools.password("باسورد 12")
assert pw and "12" in pw
candidate = pw.splitlines()[1].strip()
assert len(candidate) == 12, candidate
assert any(c.islower() for c in candidate) and any(c.isupper() for c in candidate)
assert any(c.isdigit() for c in candidate) and any(c in "!@#$%&*?-" for c in candidate)
print("PASS: توليد باسورد")

wc = sanad_tools.word_count("عد كلمات: كلمة كلمة كلمة")
assert wc and "3" in wc
print("PASS: عد الكلمات")

budget = sanad_tools.budget("معايا 200 وصرفت 45 وعايز اشتري 3 حاجات ب 40")
assert budget and "35" in budget, budget
print("PASS: حساب الميزانية")

qr = sanad_tools.qr_link("اعمل QR لـ https://example.com")
assert qr and qr.startswith("https://api.qrserver.com/") and "example.com" in qr
print("PASS: توليد لينك QR")

wt = sanad_tools.world_time("الساعة كام في الرياض")
assert wt and "الرياض" in wt, wt
print("PASS: وقت الدول")

assert sanad_tools.handle("ازيك يا سند") is None
assert sanad_tools.handle("احسب 7*8") and "56" in sanad_tools.handle("احسب 7*8")
print("PASS: الموجّه بيرجع None للكلام العادي")

# ---------------------------------------------------------------- نوايا
assert sanad_intent.detect("فكرني بكرة الصبح") == "reminder"
assert sanad_intent.detect("https://example.com") == "link"
assert sanad_intent.detect("ازيك") == "greeting"
assert sanad_intent.detect("اكتبلي بوست عن القهوة") == "question"
kind = sanad_intent.detect("ازيك")
assert not sanad_intent.needs_clarification(kind, "ازيك"), "سؤال توضيح على تحية"
print("PASS: راوتر النوايا بيرجّع نوع لكل نوع رسالة")

# ---------------------------------------------------------------- وورد
docx_bytes, meta = sanad_office.make_docx("سطر أول\nسطر تاني", "عنوان الاختبار")
docx_path = WORK / "fixture.docx"
docx_path.write_bytes(docx_bytes)
text, info = sanad_office.extract(docx_path)
assert "سطر أول" in text and "سطر تاني" in text, text[:200]
assert info.get("kind") == "word", info
hits = sanad_office.search(docx_path, "تاني")
assert hits and "تاني" in hits[0][1]
print("PASS: إنشاء وورد وقراءته والبحث فيه")

# ---------------------------------------------------------------- إكسل
from openpyxl import Workbook

book = Workbook()
sheet = book.active
sheet.append(["الاسم", "المبلغ"])
sheet.append(["أحمد", 120])
sheet.append(["سارة", 80])
xlsx_path = WORK / "fixture.xlsx"
book.save(xlsx_path)

header, rows = sanad_sheet.read_table(xlsx_path)
assert header[:2] == ["الاسم", "المبلغ"], header
assert len(rows) == 2 and rows[0][0] == "أحمد", rows
text, image, table = sanad_sheet.analyze(xlsx_path, source="fixture.xlsx")
assert "120" in text and table["rows"] == 2
assert image and image[:4] == b"\x89PNG", (image or b"")[:4]
print("PASS: قراءة شيت إكسل وتحليله ورسمه")

csv_path = WORK / "fixture.csv"
csv_path.write_text("name,amount\nA,10\nB,20\n", encoding="utf-8")
header, rows = sanad_sheet.read_table(csv_path)
assert header == ["name", "amount"] and len(rows) == 2
print("PASS: قراءة CSV")

# ---------------------------------------------------------------- PDF
from reportlab.pdfgen import canvas as rl_canvas

pdf_path = WORK / "fixture.pdf"
c = rl_canvas.Canvas(str(pdf_path))
c.drawString(72, 720, "Hello audit report")
c.drawString(72, 700, "Second line for search")
c.showPage()
c.showPage()
c.save()

text, pages = sanad_pdf.extract_text(pdf_path)
assert pages == 2, pages
assert "Hello audit report" in text, text[:200]
hits = sanad_pdf.search(pdf_path, "search")
assert hits and hits[0][0] == 1, hits
files = sanad_pdf.split(pdf_path, "1", WORK / "split")
assert len(files) == 1 and files[0].exists()
print("PASS: استخراج PDF والبحث والتقسيم")

# ---------------------------------------------------------------- صور
from PIL import Image

src = Image.new("RGB", (200, 100), (30, 60, 90))
buf = io.BytesIO()
src.save(buf, format="PNG")
img_bytes = buf.getvalue()

out, before, after = sanad_image.edit(img_bytes, "كبر الصورة وخليها 400 بكسل")
img = Image.open(io.BytesIO(out))
assert img.width == 400, (before, after, img.size)
print("PASS: تعديل الصورة (تكبير لعرض محدد)")

branded = sanad_image.brand(img_bytes)
assert branded[:2] == b"\xff\xd8", "العلامة مش JPEG"
assert Image.open(io.BytesIO(branded)).size == (200, 100)
print("PASS: علامة سند على الصورة")

plan = sanad_image.parse("اعملها أبيض وأسود ولفها")
assert "gray" in plan["ops"] and plan["rotate"] == 90, plan
out2, _, _ = sanad_image.edit(img_bytes, "اعملها أبيض وأسود ولفها")
assert Image.open(io.BytesIO(out2)).size == (100, 200)
print("PASS: خطة تعديل الصورة (فلاتر ودوران)")

assert sanad_image.is_empty(sanad_image.parse("ابعت الصورة")), "خطة فاضية اتقرت كتعديل"
print("PASS: مفيش تعديل من غير طلب")

print("PASS: كل الأدوات المساعدة شغالة أوفلاين")
