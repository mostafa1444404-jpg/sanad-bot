"""أدوات PDF محلية بدون أي مفتاح: استخراج نص، تقسيم، دمج، بحث جوه المستند، وتحويل لملف نصي.

بيستخدم pypdf (بيثون خالص، بيتثبت من requirements). لو المكتبة مش موجودة،
كل دالة بترجّع رسالة عربية واضحة بدل ما ترفع استثناء.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

try:
    from pypdf import PdfReader, PdfWriter
except Exception:  # noqa: BLE001
    PdfReader = PdfWriter = None

NO_LIB = "قراءة PDF محتاجة مكتبة pypdf مش متثبتة على النسخة دي. قول للمالك يضيفها."
MAX_PAGES = 400


def available() -> bool:
    return PdfReader is not None


def _reader(path: str | Path):
    if PdfReader is None:
        raise RuntimeError(NO_LIB)
    reader = PdfReader(str(path))
    if len(reader.pages) > MAX_PAGES:
        raise ValueError(f"الملف أكبر من {MAX_PAGES} صفحة. ابعت جزء أصغر.")
    return reader


def extract_text(path: str | Path) -> tuple[str, int]:
    """نص كل الصفحات + عدد الصفحات."""
    reader = _reader(path)
    parts = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001
            parts.append("")
    return "\n\n".join(parts).strip(), len(reader.pages)


def search(path: str | Path, term: str) -> list[tuple[int, str]]:
    """أرقام الصفحات اللي فيها المصطلح + مقتطف من كل واحدة."""
    reader = _reader(path)
    needle = (term or "").strip().casefold()
    if not needle:
        return []
    hits = []
    for number, page in enumerate(reader.pages, 1):
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            continue
        low = text.casefold()
        if needle in low:
            at = low.index(needle)
            snippet = " ".join(text[max(0, at - 60):at + len(needle) + 60].split())
            hits.append((number, snippet))
    return hits


def split(path: str | Path, ranges: str, out_dir: str | Path) -> list[Path]:
    """«1-3,5,7-9» -> ملفات منفصلة. بيرجّع المسارات."""
    reader = _reader(path)
    total = len(reader.pages)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    for chunk in [c.strip() for c in (ranges or "").split(",") if c.strip()]:
        if re.fullmatch(r"\d+-\d+", chunk):
            start, end = (int(x) for x in chunk.split("-"))
        elif chunk.isdigit():
            start = end = int(chunk)
        else:
            continue
        start, end = max(1, start), min(total, end)
        if start > end:
            continue
        writer = PdfWriter()
        for index in range(start - 1, end):
            writer.add_page(reader.pages[index])
        target = out_dir / f"pages-{start}-{end}.pdf"
        with open(target, "wb") as fh:
            writer.write(fh)
        files.append(target)
    return files


def merge(paths: list[str | Path], out_path: str | Path) -> Path:
    if PdfWriter is None:
        raise RuntimeError(NO_LIB)
    writer = PdfWriter()
    for path in paths:
        reader = _reader(path)
        for page in reader.pages:
            writer.add_page(page)
    out_path = Path(out_path)
    with open(out_path, "wb") as fh:
        writer.write(fh)
    return out_path


def text_bytes(text: str) -> bytes:
    return (text or "").encode("utf-8")


def summarize_locally(text: str, limit: int = 700) -> str:
    """ملخص بدون موديل: أول جملة من كل قسم + طول النص — للمعاينة السريعة بس."""
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return "الملف مفيهوش نص مقروء (ممكن يكون صور ممسوحة — ده محتاج OCR في جزء تالي)."
    sentences = re.split(r"(?<=[.!؟?])\s+", clean)
    picked = [s for s in sentences[:4] if s]
    head = " ".join(picked)[:limit]
    return f"{head}\n\n(النص الكامل: {len(clean)} حرف، {len(sentences)} جملة.)"
