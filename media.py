"""تنزيل الملفات من تيليجرام وقراءة صفحات الويب."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

log = logging.getLogger("sanad.media")

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

URL_RE = re.compile(r"https?://[^\s<>\"']+")

ALLOWED_DOC_MIME = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/msword": "doc",
    "application/vnd.ms-powerpoint": "ppt",
    "text/plain": "txt",
    "text/csv": "csv",
    "text/markdown": "md",
    "application/json": "json",
}


class MediaError(RuntimeError):
    pass


@dataclass
class Page:
    title: str
    text: str
    url: str
    pdf: bytes | None = None


def first_url(text: str) -> str | None:
    match = URL_RE.search(text or "")
    return match.group(0).rstrip(").,،؛") if match else None


def only_url(text: str) -> str | None:
    """لو الرسالة عبارة عن لينك لوحده (أو مع كلمة صغيرة زي «لخص»)."""
    if not text:
        return None
    stripped = URL_RE.sub("", text).strip(" \n\t:،.-—")
    if len(stripped) > 40:
        return None
    return first_url(text)


def guess_mime(file_name: str | None, fallback: str = "application/octet-stream") -> str:
    if not file_name or "." not in file_name:
        return fallback
    ext = file_name.rsplit(".", 1)[-1].lower()
    mapping = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "txt": "text/plain",
        "csv": "text/csv",
        "md": "text/markdown",
        "json": "application/json",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    return mapping.get(ext, fallback)


def is_supported_document(mime: str, file_name: str | None) -> bool:
    if mime in ALLOWED_DOC_MIME:
        return True
    guessed = guess_mime(file_name)
    return guessed in ALLOWED_DOC_MIME


def extract_text(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav",
                     "aside", "form", "iframe", "svg", "button"]):
        tag.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    node = soup.find("article") or soup.find("main") or soup.body or soup
    chunks: list[str] = []
    for el in node.find_all(["h1", "h2", "h3", "p", "li"]):
        piece = el.get_text(" ", strip=True)
        if len(piece) >= 40:
            chunks.append(piece)
    text = "\n".join(chunks)
    if len(text) < 200:
        text = node.get_text("\n", strip=True)
    return title, re.sub(r"\n{3,}", "\n\n", text).strip()


async def fetch_page(url: str, max_chars: int = 12000, max_bytes: int = 8_000_000) -> Page:
    timeout = httpx.Timeout(30.0, connect=10.0)
    headers = {"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"}
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            async with client.stream("GET", url, headers=headers) as resp:
                if resp.status_code >= 400:
                    raise MediaError(f"الصفحة ردت بـ {resp.status_code}")
                ctype = (resp.headers.get("content-type") or "").lower()
                chunks, total = [], 0
                async for chunk in resp.aiter_bytes():
                    chunks.append(chunk)
                    total += len(chunk)
                    if total >= max_bytes:
                        break
                body = b"".join(chunks)
    except httpx.HTTPError as exc:
        raise MediaError(f"مش قادر أفتح اللينك: {exc}") from exc

    if "application/pdf" in ctype or url.lower().endswith(".pdf"):
        return Page(title=url.rsplit("/", 1)[-1], text="", url=url, pdf=body)

    if "text/html" not in ctype and "text/plain" not in ctype and ctype:
        raise MediaError(f"نوع المحتوى مش مدعوم: {ctype.split(';')[0]}")

    html = body.decode("utf-8", errors="ignore")
    title, text = extract_text(html)
    if len(text) < 120:
        raise MediaError("الصفحة مفيهاش كلام يتقري (ممكن تكون محتاجة تسجيل دخول).")
    return Page(title=title or url, text=text[:max_chars], url=url)
