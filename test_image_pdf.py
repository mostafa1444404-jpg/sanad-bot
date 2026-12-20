"""صور → PDF: ملف واحد، ترتيب محفوظ، اتجاه صح، ومن غير قص.

أوفلاين بالكامل: صور بنولّدها هنا، ومفيش أي شبكة أو تيليجرام حقيقي.
"""
from __future__ import annotations

import asyncio
import io
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("BOT_TOKEN", "123456:fixture-not-a-real-token")
os.environ.setdefault("GEMINI_API_KEY", "fixture-not-a-real-key")
os.environ.pop("DATABASE_URL", None)
os.environ["SANAD_PRIVATE_PILOT"] = "false"

sys.path.insert(0, str(Path(__file__).parent))
import bot  # noqa: E402
from PIL import Image  # noqa: E402
from pypdf import PdfReader  # noqa: E402

bot.init(tempfile.mkdtemp())
WORK = Path(tempfile.mkdtemp(prefix="sanad-imgpdf-"))


def _img(width: int, height: int, color=(200, 40, 40), fmt: str = "JPEG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format=fmt)
    return buf.getvalue()


def _pages(pdf_bytes: bytes):
    reader = PdfReader(io.BytesIO(pdf_bytes))
    out = []
    for page in reader.pages:
        box = page.mediabox
        out.append((float(box.width), float(box.height)))
    return out


# ---------------------------------------------------------------- 1) ملف واحد
wide, tall, square = _img(600, 300, (200, 40, 40)), _img(300, 600, (40, 160, 60)), _img(400, 400, (40, 60, 200))
pdf = bot.images_to_pdf([wide, tall, square])
pages = _pages(pdf)
assert len(pages) == 3, pages
# كل صفحة بنفس نسبة أبعاد صورتها → مفيش قص ولا تمديد
for (w, h), (iw, ih) in zip(pages, [(600, 300), (300, 600), (400, 400)]):
    assert abs((w / h) - (iw / ih)) < 0.02, ((w, h), (iw, ih))
print("PASS: ٣ صور في PDF واحد، صفحة لكل صورة، ونسبة الأبعاد محفوظة")

# الترتيب: أول صفحة أعرض من تانية (٦٠٠×٣٠٠) وتالت صفحة مربعة
assert pages[0][0] > pages[0][1], pages
assert pages[1][1] > pages[1][0], pages
assert abs(pages[2][0] - pages[2][1]) < 2, pages
print("PASS: ترتيب الصفحات زي ترتيب الصور")

# ---------------------------------------------------------------- 2) الاتجاه
portrait = Image.new("RGB", (200, 100), (10, 10, 10))
exif = portrait.getexif()
exif[274] = 6          # Orientation: rotate 90 CW عند العرض
raw = io.BytesIO()
portrait.save(raw, format="JPEG", exif=exif)
page = _image_page_size = _pages(bot.images_to_pdf([raw.getvalue()]))[0]
assert page[1] > page[0], ("الصورة ما اتعدلتش لاتجاهها الصح", page)
print("PASS: اتجاه EXIF بيتصلّح (الصورة بتنزل زي ما اتاخدت)")

# ---------------------------------------------------------------- 3) شفافية
alpha = Image.new("RGBA", (120, 80), (255, 0, 0, 0))
buf = io.BytesIO()
alpha.save(buf, format="PNG")
page = _pages(bot.images_to_pdf([buf.getvalue()]))[0]
assert abs((page[0] / page[1]) - (120 / 80)) < 0.02, page
print("PASS: صورة PNG بشفافية بتتحول من غير ما تبقى سودة")

# ---------------------------------------------------------------- 4) أخطاء واضحة
for bad, why in (([], "فاضي"), ([wide] * (bot.IMAGE_PDF_MAX_PAGES + 1), "زيادة عن الحد")):
    try:
        bot.images_to_pdf(bad)
    except ValueError:
        continue
    raise AssertionError("مفيش رفض للحالة: " + why)
try:
    bot.images_to_pdf([b"not an image"])
except Exception as exc:  # noqa: BLE001
    assert type(exc).__name__ in {"UnidentifiedImageError", "OSError", "ValueError"}, exc
print("PASS: الحالات الغلط بترفض")

# ---------------------------------------------------------------- 5) الألبوم
class Sent:
    def __init__(self) -> None:
        self.texts: list[str] = []
        self.docs: list[tuple[str, bytes, str]] = []

    async def reply_text(self, text, **kwargs):
        self.texts.append(text)
        return type("M", (), {"message_id": 1})()

    async def reply_document(self, document=None, filename=None, caption=None, **kwargs):
        data = document.read() if hasattr(document, "read") else bytes(document)
        self.docs.append((filename or "", data, caption or ""))
        return type("M", (), {"message_id": 2})()

    async def reply_photo(self, photo=None, caption=None, **kwargs):
        self.texts.append(caption or "")
        return type("M", (), {"message_id": 3})()


class FakeChat:
    id = 5550001
    type = "private"


class FakeUser:
    id = 5550001
    username = "fixture_user"
    first_name = "مصطفى"


class FakeUpdate:
    def __init__(self) -> None:
        self.effective_message = Sent()
        self.effective_chat = FakeChat()
        self.effective_user = FakeUser()


class FakeApp:
    def __init__(self, settings) -> None:
        self.bot_data = {"settings": settings}


class FakeContext:
    def __init__(self, settings) -> None:
        self.application = FakeApp(settings)


settings = bot.load()

# الرد العادي بيتسجّل بدل ما يروح للموديل (مفيش شبكة في الاختبار)
answered: list[str] = []


async def _fake_answer(update, context, system, prompt, **kwargs):
    answered.append(prompt)


_real_answer = bot._answer
bot._answer = _fake_answer


class AlbumMsg(Sent):
    def __init__(self, caption: str, group: str) -> None:
        super().__init__()
        self.caption = caption
        self.media_group_id = group
        self.document = None
        self.chat_id = FakeChat.id
        self.photo = []


def _album_run(captions: list[str], group: str):
    """بيبعت صور الألبوم بالترتيب، الكابشن بيتحط على الصور اللي في القايمة بس."""
    updates = []
    ctx = FakeContext(settings)
    for caption, data in zip(captions, (wide, tall, square)):
        upd = FakeUpdate()
        upd.effective_message = AlbumMsg(caption, group)
        updates.append(upd)
        asyncio.run(bot._album_collect(upd, ctx, group, data, caption, 5550001, settings))
    key = (FakeChat.id, group)
    task = bot._IMAGE_PDF_TASKS.pop(key, None)
    if task is not None:
        task.cancel()
    asyncio.run(bot._album_flush(key, delay=0))
    return updates


# (أ) الكابشن على الصورة الأولى — الحالة اللي المستخدم بيشوفها
ups = _album_run(["حوّل الصور دي PDF", "", ""], "album-first")
docs = [d for d in (u.effective_message.docs for u in ups) for d in d]
assert len(docs) == 1, ("لازم ملف واحد", docs)
name, data, caption = docs[0]
pages = _pages(data)
assert len(pages) == 3, ("الصفحات ناقصة", pages)
assert pages[0][0] > pages[0][1] and pages[1][1] > pages[1][0] and abs(pages[2][0] - pages[2][1]) < 2
assert name.endswith(".pdf") and "٣ صفحة" in caption
print("PASS: ٣ صور بكابشن على الأولى → PDF واحد بثلاث صفحات بالترتيب")

# (ب) الكابشن على الصورة الوسطى — الحالة اللي فشلت عند المراجع
ups = _album_run(["", "حوّلها PDF", ""], "album-middle")
docs = [d for u in ups for d in u.effective_message.docs]
assert len(docs) == 1 and len(_pages(docs[0][1])) == 3, docs
print("PASS: الكابشن على الصورة الوسطى برضه بيجمع الألبوم كله")

# (ج) الكابشن على الأخيرة
ups = _album_run(["", "", "حوّل الصور دي PDF"], "album-last")
docs = [d for u in ups for d in u.effective_message.docs]
assert len(docs) == 1 and len(_pages(docs[0][1])) == 3, docs
print("PASS: الكابشن على آخر صورة بيجمع الألبوم كله")

# (د) ألبوم من غير طلب PDF: مفيش ملف، وكل صورة بتاخد مسارها الأصلي بالكابشن بتاعها
answered.clear()
edited: list[str] = []


class FakeStudio:
    @staticmethod
    def available() -> bool:
        return True

    @staticmethod
    def wants_edit(caption: str) -> bool:
        return "عدّل" in caption or "عدل" in caption


async def _fake_edit(update, context, data, caption):
    edited.append(caption)
    return True


_real_studio, _real_edit = bot.image_studio, bot._image_studio
bot.image_studio, bot._image_studio = FakeStudio(), _fake_edit
try:
    ups = _album_run(["استخرج النص من الصورة", "عدّل الصورة وخليها أبيض وأسود", ""], "album-plain")
finally:
    bot.image_studio, bot._image_studio = _real_studio, _real_edit

docs = [d for u in ups for d in u.effective_message.docs]
assert not docs, ("مفيش PDF من غير طلب", docs)
assert any("استخرج كل النص" in prompt for prompt in answered), answered
assert edited and "أبيض وأسود" in edited[0], edited
assert len(answered) >= 2, ("الصور التانية لازم تتعالج", answered)
print("PASS: ألبوم عادي — استخراج النص وتعديل الصورة بيوصلوا لمساراتهم الأصلية")

bot._answer = _real_answer

# (هـ) من on_file نفسه: صورة من غير كابشن في ألبوم لازم تتجمّع مش تتعالج لوحدها
class FakeBot:
    async def get_file(self, file_id):
        class F:
            async def download_as_bytearray(self_inner):
                return bytearray(wide if file_id == "f1" else tall)
        return F()

    async def send_chat_action(self, **kwargs):
        return None


class PhotoMsg(Sent):
    def __init__(self, caption: str) -> None:
        super().__init__()
        self.caption = caption
        self.media_group_id = "album-onfile"
        self.document = None
        self.chat_id = FakeChat.id
        self.photo = [type("P", (), {"file_id": "f1", "file_size": 40000})()]


class OnFileUpdate(FakeUpdate):
    def __init__(self, caption: str) -> None:
        super().__init__()
        self.effective_message = PhotoMsg(caption)
        self.effective_user = type("U", (), {"id": 5550002, "username": "album_user",
                                             "first_name": "مصطفى"})()


class OnFileContext(FakeContext):
    def __init__(self, settings) -> None:
        super().__init__(settings)
        self.bot = FakeBot()


import dataclasses  # noqa: E402

bot._last_seen.clear()                       # الاختبار مش عن الـcooldown
ctx = OnFileContext(dataclasses.replace(settings, cooldown_seconds=0, daily_file_limit=50))
u1 = OnFileUpdate("")                    # الصورة الأولى من غير كابشن
u2 = OnFileUpdate("حوّل الصور دي PDF")   # الصورة التانية عليها الطلب
asyncio.run(bot.on_file(u1, ctx))
asyncio.run(bot.on_file(u2, ctx))
key = (FakeChat.id, "album-onfile")
assert key in bot._IMAGE_PDF_ALBUMS, "on_file ماجمّعش صورة الألبوم من غير كابشن"
assert len(bot._IMAGE_PDF_ALBUMS[key]["images"]) == 2, bot._IMAGE_PDF_ALBUMS[key]["images"]
assert bot._IMAGE_PDF_ALBUMS[key]["wants_pdf"] is True
bot._IMAGE_PDF_TASKS.pop(key).cancel()
asyncio.run(bot._album_flush(key, delay=0))
# الرد بيروح على أول رسالة في الألبوم (زي ما تيليجرام بيعرضه)
docs = u1.effective_message.docs + u2.effective_message.docs
assert len(docs) == 1 and len(_pages(docs[0][1])) == 2, docs
print("PASS: on_file بيجمّع صورة الألبوم حتى لو الكابشن على صورة تانية")

# صورة مبعوتة كملف (document) بتتقبل
assert bot.is_supported_document("image/png", "scan.png")
assert bot.is_supported_document("image/jpeg", "photo.jpg")
print("PASS: الصور المبعوتة كملف بتتقبل")

# نحفظ عيّنة للمعاينة البصرية
(WORK / "sample.pdf").write_bytes(pdf)
print("sample:", WORK / "sample.pdf")
print("PASS: كل اختبارات صور → PDF نجحت")
