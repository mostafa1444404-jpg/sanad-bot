"""تحليل بيانات Excel/CSV محليًا: إحصاء + رسم بياني صورة، بدون أي مفتاح.

بيقرأ الشيت أو الملف، يطلّع ملخص أرقام لكل عمود، وأعلى القيم في الأعمدة النصية،
وبيرسم رسمة أعمدة بسيطة بـPillow (مش محتاج matplotlib).
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except Exception:  # noqa: BLE001
    Image = None

try:  # عربي متصل وصح في الرسم
    import arabic_reshaper
    from bidi.algorithm import get_display as _bidi
except Exception:  # noqa: BLE001
    arabic_reshaper = None
    _bidi = None

NO_LIB = "تحليل البيانات محتاج مكتبة Pillow مش متثبتة على النسخة دي."
MAX_ROWS = 5000
FONT_CANDIDATES = ("Tajawal-Regular.ttf", "Tajawal-Bold.ttf")


def available() -> bool:
    return Image is not None


def _shape(text: str) -> str:
    if arabic_reshaper is not None and _bidi is not None:
        try:
            return _bidi(arabic_reshaper.reshape(str(text)))
        except Exception:  # noqa: BLE001
            return str(text)
    return str(text)


def _font(size: int):
    for name in FONT_CANDIDATES:
        path = Path(name)
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except Exception:  # noqa: BLE001
                continue
    return ImageFont.load_default()


def read_table(path: str | Path, ext: str = "") -> tuple[list[str], list[list[str]]]:
    """بيرجّع (أسماء الأعمدة, الصفوف كنصوص)."""
    suffix = (ext or Path(str(path)).suffix.lstrip(".")).lower()
    if suffix in ("csv", "txt"):
        raw = Path(str(path)).read_bytes()
        for encoding in ("utf-8-sig", "utf-8", "cp1256", "latin-1"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = raw.decode("utf-8", "ignore")
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(text), dialect))
        rows = [r for r in rows if any(cell.strip() for cell in r)]
        if not rows:
            return [], []
        header = [c.strip() for c in rows[0]]
        return header, rows[1:MAX_ROWS + 1]

    from openpyxl import load_workbook
    book = load_workbook(str(path), data_only=True, read_only=True)
    try:
        sheet = book.worksheets[0]
        rows = []
        for row in sheet.iter_rows(values_only=True):
            rows.append(["" if v is None else str(v).strip() for v in row])
            if len(rows) > MAX_ROWS:
                break
    finally:
        try:
            book.close()
        except Exception:  # noqa: BLE001
            pass
    rows = [r for r in rows if any(cell for cell in r)]
    if not rows:
        return [], []
    header = [c or f"عمود {i + 1}" for i, c in enumerate(rows[0])]
    return header, rows[1:]


def _to_number(cell: str) -> float | None:
    clean = (cell or "").replace(",", "").replace("٬", "").strip()
    clean = re.sub(r"[^\d.\-]", "", clean)
    if not clean or clean in ("-", ".", "-."):
        return None
    try:
        return float(clean)
    except ValueError:
        return None


def stats(header: list[str], rows: list[list[str]]) -> dict:
    """ملخص لكل عمود: رقمي (مجموع/متوسط/أصغر/أكبر) أو نصي (أعلى القيم)."""
    columns = []
    for index, name in enumerate(header):
        values = [row[index] if index < len(row) else "" for row in rows]
        numbers = [n for n in (_to_number(v) for v in values) if n is not None]
        filled = [v for v in values if v]
        entry: dict = {"name": name or f"عمود {index + 1}", "count": len(filled)}
        if numbers and len(numbers) >= max(3, len(filled) // 2):
            entry.update({
                "kind": "number",
                "sum": round(sum(numbers), 2),
                "mean": round(sum(numbers) / len(numbers), 2),
                "min": min(numbers), "max": max(numbers),
            })
        else:
            counts: dict[str, int] = {}
            for value in filled:
                counts[value] = counts.get(value, 0) + 1
            top = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:3]
            entry.update({"kind": "text", "top": top})
        columns.append(entry)
    return {"rows": len(rows), "columns": columns}


def summary_text(data: dict, source: str = "الملف") -> str:
    lines = [f"{source}: {data['rows']} صف و{len(data['columns'])} عمود."]
    numbers = [c for c in data["columns"] if c["kind"] == "number"]
    texts = [c for c in data["columns"] if c["kind"] == "text"]
    if numbers:
        lines.append("")
        lines.append("الأرقام:")
        for col in numbers[:6]:
            lines.append(f"• {col['name']}: مجموع {col['sum']:,} · متوسط {col['mean']:,} "
                         f"· من {col['min']:,} لـ{col['max']:,}")
    if texts:
        lines.append("")
        lines.append("أكتر القيم تكرارًا:")
        for col in texts[:4]:
            top = " · ".join(f"{value} ({count})" for value, count in col["top"])
            if top:
                lines.append(f"• {col['name']}: {top}")
    return "\n".join(lines)


def chart(data: dict, title: str = "تحليل الأرقام", width: int = 900, height: int = 520) -> bytes | None:
    """رسمة أعمدة لأول ٨ أعمدة رقمية (أو أعلى ٨ قيم نصية لو مفيش أرقام)."""
    if Image is None:
        raise RuntimeError(NO_LIB)
    bars: list[tuple[str, float]] = []
    for col in data["columns"]:
        if col["kind"] == "number":
            bars.append((col["name"], float(col["sum"])))
    if not bars:
        for col in data["columns"]:
            if col["kind"] == "text" and col["top"]:
                for value, count in col["top"][:8]:
                    bars.append((f"{col['name']}: {value}", float(count)))
                break
    if not bars:
        return None
    bars = bars[:8]
    canvas = Image.new("RGB", (width, height), (24, 26, 32))
    draw = ImageDraw.Draw(canvas)
    title_font, label_font, value_font = _font(26), _font(15), _font(14)
    shown = _shape(title)
    tbox = draw.textbbox((0, 0), shown, font=title_font)
    draw.text(((width - (tbox[2] - tbox[0])) // 2, 18), shown, font=title_font,
              fill=(240, 240, 245))
    top, bottom = 80, height - 90
    peak = max(abs(value) for _, value in bars) or 1.0
    slot = (width - 120) / len(bars)
    bar_w = min(80, slot * 0.55)
    for index, (name, value) in enumerate(bars):
        cx = 60 + slot * (index + 0.5)
        bar_h = (bottom - top) * (abs(value) / peak)
        left, right = cx - bar_w / 2, cx + bar_w / 2
        draw.rounded_rectangle([left, bottom - bar_h, right, bottom], radius=8,
                               fill=(88, 140, 255))
        label = f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.2f}".rstrip("0").rstrip(".")
        draw.text((cx - 18, bottom - bar_h - 22), _shape(label), font=value_font,
                  fill=(220, 225, 235))
        short = name if len(name) <= 14 else name[:13] + "…"
        draw.text((cx - 45, bottom + 10), _shape(short), font=label_font, fill=(190, 195, 205))
    draw.line([(40, bottom), (width - 40, bottom)], fill=(90, 95, 110), width=2)
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def analyze(path: str | Path, ext: str = "", source: str = "الملف") -> tuple[str, bytes | None, dict]:
    header, rows = read_table(path, ext)
    if not header:
        return "الملف فاضي مفيهوش صفوف أقراها.", None, {"rows": 0, "columns": []}
    data = stats(header, rows)
    text = summary_text(data, source)
    try:
        image = chart(data)
    except Exception:  # noqa: BLE001
        image = None
    return text, image, data


WANTS_HINTS = ("حلل", "حلّل", "تحليل", "احصاء", "إحصاء", "احصائيات", "إحصائيات",
               "رسم", "رسمة", "شارت", "chart", "stats", "analyze")


def wants_analysis(caption: str) -> bool:
    low = (caption or "").casefold()
    return any(h.casefold() in low for h in WANTS_HINTS)
