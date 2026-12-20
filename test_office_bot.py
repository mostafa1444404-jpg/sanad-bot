"""ربط أدوات Word/Excel/PowerPoint بالبوت: الكشف عن طلب المستند وردّ on_file المحلي."""
from __future__ import annotations

import asyncio
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import bot  # noqa: E402
import sanad_office as office  # noqa: E402


class Sent:
    def __init__(self) -> None:
        self.texts: list[str] = []
        self.docs: list[tuple[str, bytes]] = []

    async def reply_text(self, text, **kwargs):
        self.texts.append(text)
        return type("M", (), {"message_id": 1})()

    async def reply_document(self, document=None, filename=None, caption=None, **kwargs):
        data = document.read() if hasattr(document, "read") else bytes(document)
        self.docs.append((filename or "", data))
        return type("M", (), {"message_id": 2})()


class FakeUpdate:
    def __init__(self) -> None:
        self.effective_message = Sent()
        self.effective_user = type("U", (), {"id": 123450001, "first_name": "مصطفى"})()
        self.effective_chat = type("C", (), {"id": 123450001, "type": "private"})()


def _fixtures(tmp: Path) -> dict[str, Path]:
    import docx
    from openpyxl import Workbook
    from pptx import Presentation

    paths = {}
    doc = docx.Document()
    doc.add_heading("خطة الترم", level=1)
    doc.add_paragraph("المذاكرة تبدأ ٧ ونص مساءً.")
    word = tmp / "term.docx"
    doc.save(word)
    paths["docx"] = word

    book = Workbook()
    sheet = book.active
    sheet.title = "الدرجات"
    sheet.append(["المادة", "الدرجة"])
    sheet.append(["رياضة", 48])
    excel = tmp / "grades.xlsx"
    book.save(excel)
    paths["xlsx"] = excel

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "مشروع التخرج"
    slide.placeholders[1].text = "الفكرة والجدول الزمني"
    slides = tmp / "grad.pptx"
    deck.save(slides)
    paths["pptx"] = slides
    return paths


def _request_cases() -> None:
    hit = bot._word_request("اعملي ملف وورد عن خطة المذاكرة")
    assert hit and "خطة المذاكرة" in hit, hit
    assert bot._word_request("اكتبلي مستند وورد عن السيرة الذاتية"), "verb + hint"
    assert bot._word_request("عايز ملف word عن المشروع"), "english hint"
    assert bot._word_request("ايه هو الوورد؟") is None, "سؤال مش طلب مستند"
    assert bot._word_request("ملف وورد") is None, "مفيش فعل"
    assert bot._word_request("ازاي احسب النسبة") is None
    assert bot._word_request("اعملي ملف وورد") == "مستند", "بدون موضوع"
    print("word request detection (PASS):", hit)


def _office_tool_cases() -> None:
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        paths = _fixtures(tmp)

        # 1) قراءة Word بدون طلب محدد -> نص للموديل، من غير رد
        update = FakeUpdate()
        data = paths["docx"].read_bytes()
        handled, text = asyncio.run(
            bot._office_tool(update, None, data, "term.docx", "", "docx"))
        assert handled is False and "خطة الترم" in text, (handled, text[:80])
        assert update.effective_message.texts == [], update.effective_message.texts

        # 2) استخراج النص -> ملف txt
        update = FakeUpdate()
        handled, text = asyncio.run(
            bot._office_tool(update, None, data, "term.docx", "استخرج النص", "docx"))
        assert handled is True and text == ""
        assert update.effective_message.docs, "لازم يبعت ملف نصي"
        name, payload = update.effective_message.docs[0]
        assert name.endswith(".txt") and "خطة الترم" in payload.decode("utf-8"), name

        # 3) بحث في Excel
        update = FakeUpdate()
        handled, _ = asyncio.run(
            bot._office_tool(update, None, paths["xlsx"].read_bytes(), "grades.xlsx",
                             "ابحث عن رياضة", "xlsx"))
        assert handled is True
        assert any("رياضة" in t for t in update.effective_message.texts), update.effective_message.texts

        # 4) بحث مش موجود
        update = FakeUpdate()
        handled, _ = asyncio.run(
            bot._office_tool(update, None, paths["xlsx"].read_bytes(), "grades.xlsx",
                             "ابحث عن كيميا", "xlsx"))
        assert handled is True and any("مفيش" in t for t in update.effective_message.texts)

        # 5) تلخيص PowerPoint محليًا
        update = FakeUpdate()
        handled, _ = asyncio.run(
            bot._office_tool(update, None, paths["pptx"].read_bytes(), "grad.pptx",
                             "لخصلي", "pptx"))
        assert handled is True and update.effective_message.texts, "لازم رد تلخيص"

        # 6) ملف تالف -> رسالة عربية واضحة، من غير استثناء
        update = FakeUpdate()
        handled, _ = asyncio.run(
            bot._office_tool(update, None, b"not a real docx", "bad.docx", "", "docx"))
        assert handled is True and update.effective_message.texts, "لازم يعتذر بالعربي"
        print("bad file line:", update.effective_message.texts[0][:60])
    print("office tool wiring (PASS)")


def _docx_roundtrip() -> None:
    data, meta = office.make_docx("# خطة\n- نقطة\nفقرة", "خطة المذاكرة")
    assert data[:2] == b"PK" and meta["paragraphs"] == 3, meta
    assert office.safe_name("خطة/المذاكرة") == "خطة المذاكرة.docx", office.safe_name("خطة/المذاكرة")
    print("docx build (PASS):", meta)


def main() -> None:
    assert bot.office_tools is not None, "موديول المكتب مش متحمّل في البوت"
    assert "docx" in bot.office_tools.OFFICE_EXT
    assert "privacy" not in bot._word_request("اعملي ملف وورد عن الخصوصية").lower()
    _request_cases()
    _docx_roundtrip()
    _office_tool_cases()
    print("PASS: office tools wired into the bot")


if __name__ == "__main__":
    main()
