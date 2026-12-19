"""أدوات Word/Excel/PowerPoint محلية بدون أي مفتاح: قراءة، بحث، وتكوين ملف وورد.

بتستخدم python-docx و openpyxl و python-pptx (بيثون خالص، بيتثبتوا من requirements).
لو مكتبة مش موجودة، الدالة الخاصة بيها بترجّع رسالة عربية واضحة بدل ما ترفع استثناء.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

try:
    import docx  # python-docx
    from docx.shared import Pt as _Pt
except Exception:  # noqa: BLE001
    docx = None
    _Pt = None

try:
    import openpyxl
except Exception:  # noqa: BLE001
    openpyxl = None

try:
    from pptx import Presentation
except Exception:  # noqa: BLE001
    Presentation = None

MAX_CHARS = 40_000
MAX_ROWS = 300
MAX_COLS = 30
MAX_SHEETS = 8
MAX_SLIDES = 120

NO_DOCX = "قراءة Word محتاجة مكتبة python-docx مش متثبتة على النسخة دي."
NO_XLSX = "قراءة Excel محتاجة مكتبة openpyxl مش متثبتة على النسخة دي."
NO_PPTX = "قراءة PowerPoint محتاجة مكتبة python-pptx مش متثبتة على النسخة دي."

WORD_EXT = ("docx",)
EXCEL_EXT = ("xlsx", "xlsm")
SLIDES_EXT = ("pptx",)
OFFICE_EXT = WORD_EXT + EXCEL_EXT + SLIDES_EXT


def available() -> dict:
    return {"docx": docx is not None, "xlsx": openpyxl is not None,
            "pptx": Presentation is not None}


def _ext(path: str | Path | None, ext: str = "") -> str:
    if ext:
        return ext.lower().lstrip(".")
    return Path(str(path)).suffix.lower().lstrip(".")


def _clip(text: str, limit: int = MAX_CHARS) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n\n(اتقصّ عند {limit} حرف — الملف أكبر من كده.)"


# --------------------------------------------------------------- قراءة Word

def _docx_text(path: str | Path) -> tuple[str, dict]:
    if docx is None:
        raise RuntimeError(NO_DOCX)
    document = docx.Document(str(path))
    lines: list[str] = []
    for block in document.paragraphs:
        text = (block.text or "").strip()
        if not text:
            continue
        style = (getattr(block.style, "name", "") or "").casefold()
        if style.startswith("heading") or style.startswith("title"):
            lines.append(f"# {text}")
        else:
            lines.append(text)
    tables = 0
    for table in document.tables:
        tables += 1
        lines.append(f"\n[جدول {tables}]")
        for row in table.rows:
            cells = [(c.text or "").strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    meta = {"kind": "word", "paragraphs": len(document.paragraphs), "tables": tables}
    return _clip("\n".join(lines)), meta


# -------------------------------------------------------------- قراءة Excel

def _xlsx_text(path: str | Path) -> tuple[str, dict]:
    if openpyxl is None:
        raise RuntimeError(NO_XLSX)
    book = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    chunks: list[str] = []
    sheets = 0
    rows_total = 0
    try:
        for sheet in book.worksheets:
            if sheets >= MAX_SHEETS:
                chunks.append(f"(فيه شيتات أكتر من {MAX_SHEETS} — الباقي مش مرفوع.)")
                break
            sheets += 1
            chunks.append(f"\n[شيت: {sheet.title}]")
            used = 0
            for row in sheet.iter_rows(values_only=True):
                if used >= MAX_ROWS:
                    chunks.append(f"(الشيت ده أطول من {MAX_ROWS} صف — اتقصّ.)")
                    break
                cells = ["" if v is None else str(v).strip() for v in row[:MAX_COLS]]
                if not any(cells):
                    continue
                used += 1
                rows_total += 1
                chunks.append(" | ".join(cells).rstrip(" |"))
    finally:
        try:
            book.close()
        except Exception:  # noqa: BLE001
            pass
    meta = {"kind": "excel", "sheets": sheets, "rows": rows_total}
    return _clip("\n".join(chunks)), meta


# --------------------------------------------------------- قراءة PowerPoint

def _pptx_text(path: str | Path) -> tuple[str, dict]:
    if Presentation is None:
        raise RuntimeError(NO_PPTX)
    deck = Presentation(str(path))
    chunks: list[str] = []
    count = 0
    for index, slide in enumerate(deck.slides, 1):
        if index > MAX_SLIDES:
            chunks.append(f"(فيه سلايدات أكتر من {MAX_SLIDES} — الباقي مش مرفوع.)")
            break
        count += 1
        chunks.append(f"\n[سلايد {index}]")
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            for para in shape.text_frame.paragraphs:
                text = "".join(run.text for run in para.runs).strip() or (para.text or "").strip()
                if text:
                    chunks.append(text)
        notes = getattr(slide, "notes_slide", None)
        if notes is not None:
            try:
                note_text = (notes.notes_text_frame.text or "").strip()
            except Exception:  # noqa: BLE001
                note_text = ""
            if note_text:
                chunks.append(f"(ملاحظات: {' '.join(note_text.split())[:400]})")
    meta = {"kind": "slides", "slides": count}
    return _clip("\n".join(chunks)), meta


# ------------------------------------------------------------------- الواجهة

def extract(path: str | Path, ext: str = "") -> tuple[str, dict]:
    """نص الملف + معلومات عنه. بيرفع RuntimeError برسالة عربية لو المكتبة ناقصة."""
    suffix = _ext(path, ext)
    if suffix in WORD_EXT:
        return _docx_text(path)
    if suffix in EXCEL_EXT:
        return _xlsx_text(path)
    if suffix in SLIDES_EXT:
        return _pptx_text(path)
    raise ValueError(f"نوع مش مدعوم: {suffix or '?'}")


def label(ext: str) -> str:
    suffix = _ext("", ext)
    if suffix in WORD_EXT:
        return "Word"
    if suffix in EXCEL_EXT:
        return "Excel"
    if suffix in SLIDES_EXT:
        return "PowerPoint"
    return suffix.upper() or "ملف"


def search(path: str | Path, term: str, ext: str = "") -> list[tuple[str, str]]:
    """مقتطفات فيها المصطلح، مع مكانها (صفحة/شيت/سلايد)."""
    text, meta = extract(path, ext)
    needle = (term or "").strip().casefold()
    if not needle:
        return []
    kind = meta.get("kind")
    hits: list[tuple[str, str]] = []
    place = ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            place = stripped.strip("[]")
            continue
        low = stripped.casefold()
        if needle in low:
            at = low.index(needle)
            snippet = " ".join(stripped[max(0, at - 60):at + len(needle) + 60].split())
            hits.append((place or label(kind or ""), snippet))
            if len(hits) >= 20:
                break
    return hits


def text_bytes(text: str) -> bytes:
    return (text or "").encode("utf-8")


# ------------------------------------------------------------ تكوين ملف وورد

HEADING_ONE = re.compile(r"^#\s+(.*)$")
HEADING_TWO = re.compile(r"^##\s+(.*)$")
BULLET = re.compile(r"^[-*•]\s+(.*)$")
NUMBERED = re.compile(r"^(\d+)[.)]\s+(.*)$")


def _rtl(paragraph) -> None:
    """اتجاه عربي من اليمين للشمال للفقرة."""
    try:
        p_pr = paragraph._p.get_or_add_pPr()
        bidi = p_pr.makeelement(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}bidi", {})
        p_pr.append(bidi)
    except Exception:  # noqa: BLE001
        pass


def _set_font(document, name: str = "Arial", size: int = 12) -> None:
    try:
        style = document.styles["Normal"]
        style.font.name = name
        style.font.size = _Pt(size)
    except Exception:  # noqa: BLE001
        pass


def make_docx(text: str, title: str = "") -> tuple[bytes, dict]:
    """يبني ملف Word من نص بسيط: # عنوان، ## عنوان فرعي، - نقطة، والباقي فقرة."""
    if docx is None:
        raise RuntimeError(NO_DOCX)
    document = docx.Document()
    _set_font(document)
    clean_title = " ".join((title or "").split())[:120]
    if clean_title:
        document.add_heading(clean_title, level=0)
    paragraphs = 0
    bullets = 0
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        one = HEADING_ONE.match(stripped)
        two = HEADING_TWO.match(stripped)
        bullet = BULLET.match(stripped)
        numbered = NUMBERED.match(stripped)
        if one:
            heading = document.add_heading(one.group(1).strip(), level=1)
            _rtl(heading)
        elif two:
            heading = document.add_heading(two.group(1).strip(), level=2)
            _rtl(heading)
        elif bullet:
            para = document.add_paragraph(bullet.group(1).strip(), style="List Bullet")
            _rtl(para)
            bullets += 1
        elif numbered:
            para = document.add_paragraph(numbered.group(2).strip(), style="List Number")
            _rtl(para)
            bullets += 1
        else:
            para = document.add_paragraph(stripped)
            _rtl(para)
        paragraphs += 1
    if paragraphs == 0:
        document.add_paragraph("(المستند فاضي)")
        paragraphs = 1
    buffer = io.BytesIO()
    document.save(buffer)
    meta = {"paragraphs": paragraphs, "bullets": bullets, "chars": len(text or ""),
            "bytes": len(buffer.getvalue())}
    return buffer.getvalue(), meta


def safe_name(title: str, fallback: str = "مستند") -> str:
    """اسم ملف آمن لمستخدم عربي: بيشيل الرموز اللي بتكسر أسماء الملفات."""
    base = " ".join((title or "").split())
    base = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", base).strip()
    base = base[:60].strip()
    return f"{base or fallback}.docx"
