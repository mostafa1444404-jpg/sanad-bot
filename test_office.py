"""اختبار أدوات Word/Excel/PowerPoint: قراءة، بحث، وتكوين ملف وورد — كله محلي."""
from __future__ import annotations

import io
import tempfile
from pathlib import Path

import sanad_office as office


def _fixtures(tmp: Path) -> dict[str, Path]:
    import docx
    from openpyxl import Workbook
    from pptx import Presentation
    from pptx.util import Inches

    paths: dict[str, Path] = {}

    doc = docx.Document()
    doc.add_heading("تقرير المبيعات", level=1)
    doc.add_paragraph("المبيعات زادت 12% في ديسمبر.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "الشهر"
    table.cell(0, 1).text = "المبلغ"
    table.cell(1, 0).text = "ديسمبر"
    table.cell(1, 1).text = "48000"
    word_path = tmp / "report.docx"
    doc.save(word_path)
    paths["docx"] = word_path

    book = Workbook()
    sheet = book.active
    sheet.title = "المصروفات"
    sheet.append(["البند", "المبلغ"])
    sheet.append(["إيجار", 5000])
    sheet.append(["كهرباء", 700])
    second = book.create_sheet("ملاحظات")
    second.append(["ملاحظة", "الشهر الجاي"])
    excel_path = tmp / "money.xlsx"
    book.save(excel_path)
    paths["xlsx"] = excel_path

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "خطة الربع الأول"
    slide.placeholders[1].text = "نمو 20%"
    slide.notes_slide.notes_text_frame.text = "نتكلم عن الميزانية"
    slides_path = tmp / "plan.pptx"
    deck.save(slides_path)
    paths["pptx"] = slides_path

    return paths


def main() -> None:
    assert office.available() == {"docx": True, "xlsx": True, "pptx": True}
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        paths = _fixtures(tmp)

        word, meta = office.extract(paths["docx"])
        assert "تقرير المبيعات" in word, word
        assert "12%" in word and "48000" in word, word
        assert meta["kind"] == "word" and meta["tables"] == 1, meta

        excel, meta = office.extract(paths["xlsx"])
        assert "المصروفات" in excel and "إيجار" in excel and "5000" in excel, excel
        assert meta["kind"] == "excel" and meta["sheets"] == 2, meta

        slides, meta = office.extract(paths["pptx"])
        assert "خطة الربع الأول" in slides and "نمو 20%" in slides, slides
        assert "الميزانية" in slides, slides
        assert meta["kind"] == "slides" and meta["slides"] == 1, meta

        hits = office.search(paths["docx"], "ديسمبر")
        assert hits, hits
        assert any("48000" in snippet for _, snippet in hits), hits
        assert office.search(paths["docx"], "حاجة مش موجودة") == []

        body = "# عنوان\n## عنوان فرعي\n- نقطة أولى\n- نقطة تانية\n1. خطوة\nفقرة عادية"
        data, made = office.make_docx(body, title="مستند تجريبي")
        assert data[:2] == b"PK", data[:4]
        assert made["paragraphs"] == 6 and made["bullets"] == 3, made

        out = tmp / "made.docx"
        out.write_bytes(data)
        back, meta = office.extract(out)
        assert "عنوان فرعي" in back and "نقطة أولى" in back and "خطوة" in back, back
        assert meta["kind"] == "word", meta

        assert office.safe_name("تقرير/الشهر: ديسمبر").endswith(".docx")
        assert "/" not in office.safe_name("تقرير/الشهر: ديسمبر")
        assert office.safe_name("").endswith(".docx")
        assert office.label("xlsx") == "Excel" and office.label("pptx") == "PowerPoint"
        assert office.text_bytes("نص") == "نص".encode("utf-8")
    print("test_office OK")


if __name__ == "__main__":
    main()
