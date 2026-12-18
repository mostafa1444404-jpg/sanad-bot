"""تحويل نص لفيديو شرح قصير: شرايح مصوّرة + تعليق صوتي + مونتاج.

محتاج مكتبتين اختياريتين: edge-tts (صوت مجاني) و imageio-ffmpeg (برنامج المونتاج).
لو مش موجودين، البوت بيقول للمستخدم إن الفيديو مش متاح ومش بيقع.
"""

from __future__ import annotations

import asyncio
import logging
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

log = logging.getLogger("sanad.video")

W, H = 1280, 720
FONT_DIR = Path(__file__).resolve().parent / "fonts"
BG_TOP = (13, 20, 38)
BG_BOTTOM = (24, 38, 66)
ACCENT = (56, 189, 248)
TEXT = (240, 245, 255)
MUTED = (148, 163, 184)


class VideoError(RuntimeError):
    pass


# ------------------------------------------------------------------ نصوص عربي

def _shape(text: str) -> str:
    """يرتب الحروف العربية عشان تطلع متصلة وصح من اليمين للشمال."""
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(text))


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [FONT_DIR / name, Path(__file__).resolve().parent / name]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    raise VideoError("ملف الخط مش موجود (محتاج مجلد fonts أو الملف جنب الكود)")


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(_shape(trial), font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _tts_clean(text: str) -> str:
    text = re.sub(r"[•*_#`>]+", " ", text)
    text = "".join(ch for ch in text if unicodedata.category(ch)[0] != "S")
    return re.sub(r"\s+", " ", text).strip()


# -------------------------------------------------------------------- الشرائح

def render_slide(heading: str, lines: list[str], index: int, total: int, out_path: Path) -> None:
    img = Image.new("RGB", (W, H), BG_TOP)
    draw = ImageDraw.Draw(img)

    for y in range(H):
        ratio = y / H
        color = tuple(int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * ratio) for i in range(3))
        draw.line([(0, y), (W, y)], fill=color)

    draw.rectangle([0, 0, W, 10], fill=ACCENT)

    heading_font = _font("Tajawal-Bold.ttf", 62)
    body_font = _font("Tajawal-Regular.ttf", 40)
    small_font = _font("Tajawal-Regular.ttf", 26)

    margin = 90
    max_width = W - margin * 2

    head_lines = _wrap(draw, heading, heading_font, max_width)[:2]
    if len(head_lines) == 2 and draw.textlength(_shape(head_lines[0]), font=heading_font) > max_width:
        heading_font = _font("Tajawal-Bold.ttf", 52)
        head_lines = _wrap(draw, heading, heading_font, max_width)[:2]

    y = 120
    for line in head_lines:
        text = _shape(line)
        w = draw.textlength(text, font=heading_font)
        draw.text((W - margin - w, y), text, font=heading_font, fill=TEXT)
        y += int(heading_font.size * 1.35)

    y += 24
    draw.line([(W - margin - 140, y), (W - margin, y)], fill=ACCENT, width=5)
    y += 46

    body_lines: list[str] = []
    for line in lines:
        body_lines.extend(_wrap(draw, "• " + line, body_font, max_width))
    if len(body_lines) > 8:
        body_font = _font("Tajawal-Regular.ttf", 34)
        body_lines = []
        for line in lines:
            body_lines.extend(_wrap(draw, "• " + line, body_font, max_width))

    for line in body_lines[:9]:
        text = _shape(line)
        w = draw.textlength(text, font=body_font)
        draw.text((W - margin - w, y), text, font=body_font, fill=TEXT)
        y += int(body_font.size * 1.6)

    draw.text((margin, H - 60), f"{index}/{total}", font=small_font, fill=MUTED)
    brand = _shape("سند")
    draw.text((W - margin - draw.textlength(brand, font=small_font), H - 60),
              brand, font=small_font, fill=MUTED)

    img.save(out_path, "PNG")


# --------------------------------------------------------------------- الصوت

async def speak(text: str, voice: str, out_path: Path, attempts: int = 3) -> None:
    try:
        import edge_tts
    except ImportError as exc:
        raise VideoError("مكتبة edge-tts مش متسطبة") from exc

    clean = _tts_clean(text) or "."
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            communicate = edge_tts.Communicate(clean, voice)
            await communicate.save(str(out_path))
            if out_path.exists() and out_path.stat().st_size > 0:
                return
        except Exception as exc:  # noqa: BLE001 — خدمة الصوت بتفصل أحيانًا
            last_error = exc
            log.warning("tts attempt %s/%s failed: %s", attempt, attempts, exc)
            await asyncio.sleep(1.5 * attempt)
    raise VideoError(f"الصوت مش راضي يتسجل: {last_error}")


def _silence(path: Path, seconds: float = 6.0) -> None:
    """ملف صوت فاضي — بيستخدم لو خدمة الصوت مش متاحة."""
    import struct
    import wave

    frames = int(44100 * seconds)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(44100)
        handle.writeframes(struct.pack("<" + "h" * frames, *([0] * frames)))


def _ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise VideoError(f"ffmpeg فشل: {proc.stderr[-400:]}")


def _segment(image: Path, audio: Path, out: Path) -> None:
    _run([
        _ffmpeg(), "-y",
        "-loop", "1", "-framerate", "25", "-i", str(image),
        "-i", str(audio),
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
        "-pix_fmt", "yuv420p", "-r", "25",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
        "-shortest", str(out),
    ])


def _concat(segments: list[Path], out: Path) -> None:
    list_file = out.parent / "segments.txt"
    list_file.write_text("".join(f"file '{seg.as_posix()}'\n" for seg in segments), encoding="utf-8")
    _run([
        _ffmpeg(), "-y", "-f", "concat", "-safe", "0",
        "-i", str(list_file), "-c", "copy", "-movflags", "+faststart", str(out),
    ])


@dataclass
class VideoResult:
    path: Path
    voiced: bool


async def build_video(script: dict, workdir: Path,
                      voice: str = "ar-EG-ShakirNeural") -> VideoResult:
    """يبني الفيديو ويرجع مساره (ومعاه: فيه صوت ولا لأ)."""
    slides = script.get("slides") or []
    if not slides:
        raise VideoError("مفيش شرايح")

    workdir.mkdir(parents=True, exist_ok=True)
    total = len(slides)
    segments: list[Path] = []
    voiced = True

    for i, slide in enumerate(slides, 1):
        image = workdir / f"slide_{i}.png"
        segment = workdir / f"seg_{i}.mp4"

        render_slide(slide.get("heading", ""), slide.get("lines", []), i, total, image)

        spoken = " . ".join([slide.get("heading", "")] + list(slide.get("lines", [])))
        audio = workdir / f"voice_{i}.mp3"
        if voiced:
            try:
                await speak(spoken, voice, audio)
            except VideoError as exc:
                log.warning("TTS مش شغال، هكمل من غير صوت: %s", exc)
                voiced = False
                audio = workdir / f"silence_{i}.wav"
                _silence(audio, 6.0)
        else:
            audio = workdir / f"silence_{i}.wav"
            _silence(audio, 6.0)

        await asyncio.to_thread(_segment, image, audio, segment)
        segments.append(segment)

    out = workdir / "video.mp4"
    await asyncio.to_thread(_concat, segments, out)
    return VideoResult(path=out, voiced=voiced)
