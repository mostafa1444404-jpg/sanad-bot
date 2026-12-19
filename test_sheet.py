"""تحليل Excel/CSV: إحصاء + رسمة صورة، على ملفات نصنعها هنا."""
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sanad_sheet as sh

with tempfile.TemporaryDirectory() as raw:
    tmp = Path(raw)

    csv_path = tmp / "sales.csv"
    csv_path.write_text("الشهر,المبيعات,الفرع\nيناير,12000,القاهرة\nفبراير,15000,الجيزة\n"
                        "مارس,9000,القاهرة\nابريل,18000,الأسكندرية\n", encoding="utf-8")
    text, image, data = sh.analyze(csv_path, "csv", "مبيعات.csv")
    assert data["rows"] == 4 and len(data["columns"]) == 3, data
    numbers = [c for c in data["columns"] if c["kind"] == "number"]
    assert numbers and numbers[0]["sum"] == 54000, numbers
    assert "54,000" in text, text
    assert image and image[:4] == b"\x89PNG", image[:4] if image else None
    print("CSV (PASS):", numbers[0]["name"], numbers[0]["sum"], "chart bytes", len(image))

    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = "مصروفات"
    sheet.append(["البند", "المبلغ"])
    for item, amount in (("إيجار", 5000), ("كهرباء", 700), ("نت", 300), ("مواصلات", 900)):
        sheet.append([item, amount])
    xlsx = tmp / "money.xlsx"
    book.save(xlsx)
    text2, image2, data2 = sh.analyze(xlsx, "xlsx", "مصروفات.xlsx")
    assert data2["rows"] == 4, data2
    assert "6,900" in text2, text2
    assert image2 and image2[:4] == b"\x89PNG"
    print("XLSX (PASS):", text2.splitlines()[0], "chart bytes", len(image2))

    empty = tmp / "empty.csv"
    empty.write_text("", encoding="utf-8")
    text3, image3, data3 = sh.analyze(empty, "csv")
    assert data3["rows"] == 0 and image3 is None and "فاضي" in text3
    print("empty file (PASS):", text3)

    assert sh.wants_analysis("حلل الملف ده وارسملي")
    assert sh.wants_analysis("إحصائيات سريعة")
    assert not sh.wants_analysis("لخصلي الملف")

print("PASS: sheet analysis works offline with a real chart")
