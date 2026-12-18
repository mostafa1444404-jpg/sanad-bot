"""كل أوامر ورسايل البوت."""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, urlparse

from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import llm, media, persona, search, store, video
from config import Settings

log = logging.getLogger("sanad.handlers")

_last_seen: dict[int, float] = {}
_user_locks: dict[int, asyncio.Lock] = {}
_video_lock = asyncio.Lock()

MUSIC_HINTS = ("يوت", "اغني", "أغني", "موسيقى", "song", "انغامي", "أنغامي")
DOWNLOAD_HINTS = ("تنزيل", "تحميل", "نزّل", "حمّل", "download", "mp3", "mp4")
DOWNLOAD_REFUSAL = (
    "مش بعمل تنزيل ملفات صوت أو فيديو من أي منصة 🙏 "
    "لو الملف بتاعك انت، ابعتهولي هنا على طول وأنا أشتغل عليه."
)

MUSIC_DOMAINS = (
    "music.youtube.com", "youtube.com", "youtu.be",
    "open.spotify.com",
    "music.apple.com",
    "soundcloud.com",
    "anghami.com", "play.anghami.com",
)

LIVE_HINTS = (
    "اخبار", "أخبار", "اسعار", "أسعار", "سعر", "بكام", "بكام", "كام",
    "امتى", "إمتى", "امتي", "مباراه", "مباراة", "نتيجه", "نتيجة",
    "الطقس", "الجو", "دلوقتي", "النهارده", "النهاردة", "حاليا", "حالياً",
    "احدث", "أحدث", "اخر", "آخر", "2026", "2027",
)

WELCOME = """أهلاً بيك 👋
أنا *سند* — صاحبك اللي بيرد على أي حاجة.

ابعتلي:
• أي سؤال أو كلام عادي وأنا أرد عليك
• ملف PDF أو صورة أو Word/Excel/PowerPoint وأنا ألخّصهولك
• لينك وأنا أقراه وأقولك فيه إيه
• /search وبعدها كلمة وأنا أدور في النت
• /video (لو متفعل) وأنا أعملك فيديو شرح

عندك *{daily}* رسالة في اليوم. /help فيه كل حاجة.

رسايلك بتتبعت لمزوّد الذكاء الاصطناعي (Google Gemini) عشان يرد عليك. /privacy للتفاصيل."""

HELP = """*الأوامر:*
/start — البداية
/help — المساعدة
/reset — يمسح ذاكرة المحادثة بتاعتك
/id — رقمك على تيليجرام
/search كلمة — بحث في النت
/video — فيديو شرح قصير (لو متفعل)
/privacy — رسايلك بتروح فين

*تقدر تبعتلي:*
• كلام عادي وسؤال — أرد عليك بالعامية
• PDF / صورة / Word / PowerPoint / Excel — ألخصه
• لينك — أقراه وألخصه
• أي سؤال محتاج معلومة حديثة — اكتبه عادي وأنا أدور عليه لو حسيت إنه محتاج

*الحدود:*
• {daily} رسالة في اليوم
• {files} ملفات في اليوم
• {search} بحث في اليوم
• الملفات لحد {size} ميجا

أي حاجة تانية اكتبلي وأنا أشوف."""


# ------------------------------------------------------------------ أدوات صغيرة

def _settings(context: ContextTypes.DEFAULT_TYPE) -> Settings:
    return context.application.bot_data["settings"]


async def _typing(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    try:
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
    except TelegramError:
        pass


async def _send(message, text: str, **kwargs) -> None:
    """يبعت النص، ولو الماركداون باظ يبعته خام."""
    try:
        await message.reply_text(text, parse_mode=ParseMode.MARKDOWN, **kwargs)
    except BadRequest:
        await message.reply_text(text, **kwargs)


def _is_admin(settings: Settings, user_id: int) -> bool:
    return user_id in settings.admin_ids


async def _gate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """يتأكد إن المستخدم مسموحله ولسه في حصته. بيرجع True لو يكمل."""
    settings = _settings(context)
    user = update.effective_user
    message = update.effective_message
    if user is None or message is None:
        return False

    existing = store.user_exists(user.id)
    if not existing:
        if not settings.open_signup:
            await _send(message, "البوت دلوقتي بالدعوة بس. كلّم صاحب البوت يديك إذن 🙏")
            return False
        if settings.max_users > 0 and store.count_users() >= settings.max_users:
            await _send(message, "البوت واقف على العدد الأقصى دلوقتي. جرب تاني بعدين 🙏")
            return False

    if not (settings.gemini_api_key or settings.groq_api_key or settings.openrouter_api_key):
        await _send(message, "البوت لسه بيتظبط، جرب بعد شوية 🙏")
        return False

    record = store.touch_user(user.id, user.username, user.first_name)
    if record.get("banned"):
        await _send(message, "مش مسموحلك تستخدم البوت.")
        return False

    if store.global_calls_today() >= settings.global_daily_calls:
        await _send(message, "البوت زحم شوية النهاردة 😅 جرب تاني بعد شوية أو بكرة.")
        return False

    usage = store.usage(user.id)
    if usage["msgs"] >= settings.daily_msg_limit:
        await _send(
            message,
            f"خلصت حصتك النهاردة ({settings.daily_msg_limit} رسالة) 😅\n"
            "الحصة بتتجدد بعد نص الليل بتوقيت القاهرة.",
        )
        return False

    now = time.monotonic()
    last = _last_seen.get(user.id, 0.0)
    if now - last < settings.cooldown_seconds:
        return False
    _last_seen[user.id] = now
    return True


def _user_lock(user_id: int) -> asyncio.Lock:
    lock = _user_locks.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        _user_locks[user_id] = lock
    return lock


def _wants_song(text: str) -> bool:
    t = (text or "").strip()
    if not t or len(t) > 200:
        return False
    low = t.lower()
    if any(hint in low for hint in MUSIC_HINTS):
        return True
    words = t.split()
    return low.startswith("بوت ") and len(words) <= 6 and "?" not in t and "؟" not in t


def _wants_download(text: str) -> bool:
    t = (text or "").lower()
    return any(hint in t for hint in DOWNLOAD_HINTS)


def _song_query(text: str) -> str:
    q = text
    for word in ("يوتيوب", "يوت", "أغنية", "اغنية", "أغاني", "اغاني", "موسيقى", "song",
                 "شغل", "هات", "عايز", "عاوز", "سمعني", "لي", "بتاعة", "بتاع"):
        q = q.replace(word, " ")
    return re.sub(r"\s+", " ", q).strip(" ؟?!.,،-")


def _music_links(results) -> list:
    out, seen = [], set()
    for r in results:
        host = urlparse(r.url).netloc.replace("www.", "")
        if host in MUSIC_DOMAINS and r.url not in seen:
            seen.add(r.url)
            out.append(r)
        if len(out) >= 3:
            break
    return out


def _needs_search(text: str) -> bool:
    stripped = text.strip()
    if "?" not in stripped and "؟" not in stripped:
        return False
    low = stripped.lower()
    return any(hint in low for hint in LIVE_HINTS)


async def _answer(update: Update, context: ContextTypes.DEFAULT_TYPE, system: str,
                  prompt: str, attachments: list[llm.Attachment] | None = None,
                  max_tokens: int = 700, remember: str | None = None,
                  suffix: str = "") -> str | None:
    """القلب المشترك: يبعت للموديل، يحفظ في الذاكرة، ويرد على المستخدم."""
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user

    await _typing(context, message.chat_id)
    history = store.history(user.id, settings.memory_turns * 2)

    try:
        reply = await llm.chat(settings, system, history, prompt,
                               attachments=attachments, max_tokens=max_tokens)
    except llm.LLMError as exc:
        log.warning("llm failed for %s: %s", user.id, exc)
        await _send(message, "معلش، مش قادر أرد دلوقتي (الموديل مشغول). جرب تاني بعد دقيقة 🙏")
        return None

    text = reply.text + (f"\n\n{suffix}" if suffix else "")
    await _send(message, text)

    store.add_message(user.id, "user", remember or prompt)
    store.add_message(user.id, "model", reply.text)
    store.bump(user.id, "msgs")
    store.bump_global_calls(1)
    return reply.text


PRIVACY = """*رسايلك بتروح فين:*
• كل رسالة بتتبعت لمزوّد الذكاء الاصطناعي (Google Gemini) عشان يرد عليك. ده أساس شغل البوت.
• البوت بيحفظ آخر {memory} رسالة من محادثتك عشان يفتكر السياق. /reset بيمسحهم فورًا.
• لو بعت ملف أو لينك، محتواه بيتبعت للمزوّد برضه عشان يتلخص.
• إحنا مش بنبيع بياناتك ومبنشاركهاش مع حد تاني غير المزوّد اللي بيرد.
• وقت الاستخدام المجاني، جوجل ممكن تستخدم الرسايل لتحسين موديلاتها. لو الاستخدام بقى مدفوع، جوجل مش بتستخدمها للتدريب.
• متبعتش باسوردات أو أرقام كروت أو أي بيانات حساسة.
• عايز تمسح كل حاجة؟ /reset."""


# ------------------------------------------------------------------ الأوامر

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    user = update.effective_user
    store.touch_user(user.id, user.username, user.first_name)
    await _send(update.effective_message, WELCOME.format(daily=settings.daily_msg_limit))


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    await _send(
        update.effective_message,
        HELP.format(daily=settings.daily_msg_limit, files=settings.daily_file_limit,
                    search=settings.daily_search_limit, size=settings.max_file_mb),
    )


async def cmd_privacy(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    await _send(update.effective_message, PRIVACY.format(memory=settings.memory_turns))


async def cmd_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    await _send(update.effective_message, f"رقمك على تيليجرام: `{user.id}`")


async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store.clear_history(update.effective_user.id)
    await _send(update.effective_message, "مسحت ذاكرة المحادثة. نبدأ من الأول ✨")


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    query = " ".join(context.args or []).strip()
    if not query:
        await _send(update.effective_message, "اكتب بعد الأمر الكلمة اللي عايز تدور عليها، مثال:\n`/search اسعار الدولار النهاردة`")
        return
    if not await _gate(update, context):
        return
    user = update.effective_user
    usage = store.usage(user.id)
    if usage["searches"] >= settings.daily_search_limit:
        await _send(update.effective_message, "خلصت حصتك من البحث النهاردة 🔍")
        return

    await _typing(context, update.effective_message.chat_id)
    try:
        results = await search.web_search(settings, query)
    except Exception as exc:  # noqa: BLE001
        log.warning("search failed: %s", exc)
        await _send(update.effective_message, "البحث مش شغال دلوقتي. جرب تاني بعد شوية 🙏")
        return

    store.bump(user.id, "searches")
    prompt = (
        f"سؤال المستخدم: {query}\n\n"
        f"نتايج البحث:\n{search.format_for_model(results)}\n\n"
        "جاوب من النتايج دي بالعامية المصرية في حدود ٦ سطور."
    )
    await _answer(
        update, context, persona.search_system(), prompt,
        max_tokens=700, remember=f"(بحث) {query}",
        suffix=f"المصادر: {search.sources_line(results)}",
    )


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    user = update.effective_user
    if not _is_admin(settings, user.id):
        await _send(update.effective_message, "الأمر ده لصاحب البوت بس.")
        return
    data = store.stats()
    text = (
        "*حالة البوت:*\n"
        f"• المستخدمين: {data['users']} (مقفول: {data['banned']})\n"
        f"• نشطين النهاردة: {data['active_today']}\n"
        f"• رسايل النهاردة: {data['msgs_today']}\n"
        f"• ملفات النهاردة: {data['files_today']}\n"
        f"• مكالمات الموديل النهاردة: {data['calls_today']} / {settings.global_daily_calls}\n"
        f"• رسايل متخزنة: {data['stored_rows']}"
    )
    await _send(update.effective_message, text)


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    if not _is_admin(settings, update.effective_user.id):
        await _send(update.effective_message, "الأمر ده لصاحب البوت بس.")
        return
    await _send(update.effective_message, f"*الإعدادات الحالية:*\n{settings.public_summary()}")


async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    if not _is_admin(settings, update.effective_user.id):
        return
    if not context.args or not context.args[0].lstrip("-").isdigit():
        await _send(update.effective_message, "اكتب رقم المستخدم: `/ban 123456789`")
        return
    target = int(context.args[0])
    store.set_banned(target, True)
    await _send(update.effective_message, f"قفلت المستخدم {target}.")


async def cmd_unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    if not _is_admin(settings, update.effective_user.id):
        return
    if not context.args or not context.args[0].lstrip("-").isdigit():
        await _send(update.effective_message, "اكتب رقم المستخدم: `/unban 123456789`")
        return
    target = int(context.args[0])
    store.set_banned(target, False)
    await _send(update.effective_message, f"فتحت المستخدم {target}.")


async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    if not _is_admin(settings, update.effective_user.id):
        return
    text = " ".join(context.args or []).strip()
    if not text:
        await _send(update.effective_message, "اكتب الرسالة بعد الأمر: `/broadcast ...`")
        return
    ids = store.all_user_ids()
    sent = failed = 0
    for uid in ids:
        try:
            await context.bot.send_message(chat_id=uid, text=text)
            sent += 1
        except TelegramError:
            failed += 1
        await asyncio.sleep(0.05)
    await _send(update.effective_message, f"اتبعتت لـ {sent}، فشلت مع {failed}.")


# ------------------------------------------------------------------- الرسايل

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    message = update.effective_message
    text = (message.text or "").strip()
    if not text:
        return
    if len(text) > settings.max_input_chars:
        await _send(message, f"الرسالة طويلة أوي. قسّمها وأبعتلي الجزء اللي محتاجه (لحد {settings.max_input_chars} حرف).")
        return
    if not await _gate(update, context):
        return

    user = update.effective_user

    if _wants_download(text) and (media.first_url(text) or "mp3" in text.lower() or "mp4" in text.lower()):
        await _send(
            message,
            DOWNLOAD_REFUSAL,
        )
        return

    async with _user_lock(user.id):
        if _wants_song(text):
            await _handle_song(update, context, text)
            return
        link = media.only_url(text)
        if link:
            await _handle_link(update, context, link)
            return
        if _needs_search(text):
            await _handle_search_chat(update, context, text)
            return
        await _answer(
            update, context,
            persona.chat_system(user_name=user.first_name),
            text,
        )


PLATFORMS = (
    ("يوتيوب", ("music.youtube.com", "youtube.com", "youtu.be"), "https://music.youtube.com/search?q={q}"),
    ("سبوتيفاي", ("open.spotify.com",), "https://open.spotify.com/search/{q}"),
    ("أبل ميوزيك", ("music.apple.com",), "https://music.apple.com/us/search?term={q}"),
    ("ساوند كلاود", ("soundcloud.com",), "https://soundcloud.com/search?q={q}"),
    ("أنغامي", ("anghami.com",), "https://play.anghami.com/search/{q}"),
)


def _platform_links(query: str, results) -> list[str]:
    """لكل منصة: أول لينك حقيقي لو موجود، وإلا لينك بحث على المنصة نفسها."""
    q = quote(query)
    lines: list[str] = []
    used: set[str] = set()
    for label, domains, search_tpl in PLATFORMS:
        picked = None
        for r in results:
            host = urlparse(r.url).netloc.replace("www.", "")
            if r.url in used:
                continue
            if any(host == d or host.endswith("." + d) for d in domains):
                picked = r.url
                break
        if picked:
            used.add(picked)
            lines.append(f"• [{label}]({picked})")
        else:
            lines.append(f"• [{label}]({search_tpl.format(q=q)})")
    return lines


async def _handle_song(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user

    query = _song_query(text)
    if len(query) < 2:
        await _send(message, "اسم الأغنية إيه؟ اكتبهولي وأنا أدور عليه 🎵")
        return

    usage = store.usage(user.id)
    if not settings.enable_search or usage["searches"] >= settings.daily_search_limit:
        await _answer(update, context, persona.chat_system(user_name=user.first_name), text)
        return

    await _typing(context, message.chat_id)
    results = []
    try:
        results = await search.web_search(settings, f"{query} أغنية")
    except Exception as exc:  # noqa: BLE001
        log.info("song search failed: %r", exc)

    # لو مفيش لينكات من منصات الأغاني، بندور جوه المنصتين الأهم
    if not _music_links(results):
        for domain in ("music.youtube.com", "open.spotify.com"):
            try:
                extra = await search.web_search(settings, f"site:{domain} {query}")
                results.extend(extra)
                if _music_links(results):
                    break
            except Exception as exc:  # noqa: BLE001
                log.info("song site search failed (%s): %r", domain, exc)

    store.bump(user.id, "searches")
    suffix = "لينكات:\n" + "\n".join(_platform_links(query, results))

    prompt = (
        f"الأغنية: {query}\n\n"
        f"نتايج البحث:\n{search.format_for_model(results)}\n\n"
        "اكتب سطرين عنها بس، من غير أي لينكات."
    )
    await _answer(update, context, persona.song_system(), prompt, max_tokens=400,
                  suffix=suffix, remember=text)


async def _handle_search_chat(update: Update, context: ContextTypes.DEFAULT_TYPE,
                              text: str) -> None:
    settings = _settings(context)
    user = update.effective_user
    usage = store.usage(user.id)
    if not settings.enable_search or usage["searches"] >= settings.daily_search_limit:
        await _answer(update, context, persona.chat_system(user_name=user.first_name), text)
        return

    await _typing(context, update.effective_message.chat_id)
    try:
        results = await search.web_search(settings, text)
    except Exception as exc:  # noqa: BLE001
        log.info("search skipped: %s", exc)
        await _answer(update, context, persona.chat_system(user_name=user.first_name), text)
        return

    store.bump(user.id, "searches")
    prompt = (
        f"سؤال المستخدم: {text}\n\n"
        f"نتايج بحث حديثة من النت:\n{search.format_for_model(results)}\n\n"
        "جاوب من النتايج دي بالعامية المصرية، وقول لو النتايج مش كفاية."
    )
    await _answer(update, context, persona.search_system(), prompt, max_tokens=700,
                  suffix=f"المصادر: {search.sources_line(results)}")


async def _handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE, url: str) -> None:
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user
    usage = store.usage(user.id)
    if usage["files"] >= settings.daily_file_limit:
        await _send(message, "خلصت حصتك من الملفات واللينكات النهاردة 📄")
        return

    await _typing(context, message.chat_id)
    try:
        page = await media.fetch_page(url)
    except media.MediaError as exc:
        await _send(message, f"معلش، مش قادر أفتح اللينك ده 🙏\n({exc})")
        return

    store.bump(user.id, "files")

    if page.pdf:
        if len(page.pdf) > settings.max_file_mb * 1024 * 1024:
            await _send(message, f"الملف اللي في اللينك كبير أوي (أكتر من {settings.max_file_mb} ميجا).")
            return
        await _answer(
            update, context, persona.summary_system(),
            f"ده ملف PDF من لينك. لخّصهولي: {url}",
            attachments=[llm.Attachment("application/pdf", page.pdf)],
            max_tokens=1400, remember=f"(لينك) {url}",
        )
        return

    await _answer(
        update, context, persona.summary_system(),
        f"اللينك: {url}\nالعنوان: {page.title}\n\nالمحتوى:\n{page.text}",
        max_tokens=1400, remember=f"(لينك) {url}",
    )


async def on_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user

    if not await _gate(update, context):
        return

    if _wants_download(message.caption or ""):
        await _send(
            message,
            DOWNLOAD_REFUSAL,
        )
        return

    async with _user_lock(user.id):
        usage = store.usage(user.id)
        if usage["files"] >= settings.daily_file_limit:
            await _send(message, "خلصت حصتك من الملفات النهاردة 📄")
            return

        document = message.document
        if document is not None:
            size = document.file_size or 0
            if size > settings.max_file_mb * 1024 * 1024:
                await _send(message, f"الملف كبير أوي (أكتر من {settings.max_file_mb} ميجا). قلل حجمه وجرب تاني.")
                return
            mime = document.mime_type or media.guess_mime(document.file_name)
            if not media.is_supported_document(mime, document.file_name):
                await _send(message, "النوع ده مش مدعوم. ابعتلي PDF أو صورة أو Word/PowerPoint/Excel أو ملف نصي.")
                return
            file_id = document.file_id
            name = document.file_name or "الملف"
        else:
            photos = message.photo or []
            if not photos:
                return
            size = photos[-1].file_size or 0
            if size > settings.max_file_mb * 1024 * 1024:
                await _send(message, "الصورة كبيرة أوي.")
                return
            file_id = photos[-1].file_id
            mime = "image/jpeg"
            name = "صورة"

        await _typing(context, message.chat_id)
        try:
            tg_file = await context.bot.get_file(file_id)
            data = bytes(await tg_file.download_as_bytearray())
        except TelegramError as exc:
            log.warning("download failed: %s", exc)
            await _send(message, "مش قادر أنزّل الملف. جرب تبعته تاني 🙏")
            return

        store.bump(user.id, "files")
        kind = "صورة" if mime.startswith("image/") else "ملف"
        prompt = (
            f"المستخدم باعتلك {kind} اسمه: {name}\n"
            "لخّصهولي بالعامية المصرية. لو صورة فيها كلام، اكتب أهم اللي فيها الأول."
        )
        await _answer(
            update, context, persona.summary_system(), prompt,
            attachments=[llm.Attachment(mime, data)],
            max_tokens=1500, remember=f"(ملف) {name}",
        )


async def on_video(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if _wants_download(message.caption or ""):
        await _send(
            message,
            DOWNLOAD_REFUSAL,
        )
        return
    await _send(message, "الفيديوهات مش مدعومة دلوقتي. ابعتهولي كملف أو اكتبلي اللي محتاجه 🙏")


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _send(update.effective_message, "الرسايل الصوتية مش مدعومة دلوقتي. اكتبلي أو ابعت ملف 🙏")


# -------------------------------------------------------------------- الفيديو

async def cmd_video(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user
    if not settings.enable_video:
        await _send(message, "الفيديو مش متفعل في البوت ده دلوقتي.")
        return
    if not await _gate(update, context):
        return

    source = " ".join(context.args or []).strip()
    if not source and message.reply_to_message is not None:
        source = (message.reply_to_message.text or message.reply_to_message.caption or "").strip()
    if not source:
        await _send(message, "ابعتلي الموضوع بعد الأمر، مثال:\n`/video ازاي توفر فلوس كل شهر`")
        return

    usage = store.usage(user.id)
    if usage["videos"] >= settings.daily_video_limit:
        await _send(message, f"خلصت حصتك من الفيديوهات النهاردة ({settings.daily_video_limit}).")
        return

    async with _video_lock:
        status = await message.reply_text("بجهز السكريبت... ✍️")
        try:
            script = await llm.video_script(settings, source)
        except llm.LLMError as exc:
            log.warning("video script failed: %s", exc)
            await status.edit_text("معلش، مش قادر أجهز السكريبت دلوقتي. جرب تاني 🙏")
            return

        workdir = Path(tempfile.mkdtemp(prefix="sanad-video-"))
        try:
            total = len(script["slides"])
            await status.edit_text(f"برسم {total} شريحة وأسجل الصوت... 🎬")
            result = await video.build_video(script, workdir)
            store.bump(user.id, "videos")
            store.bump_global_calls(1)
            await status.edit_text("خلص، ببعتهولك 📤")
            caption = f"🎬 {script.get('title', 'فيديو شرح')}"
            if not result.voiced:
                caption += "\n(من غير صوت — خدمة التعليق مش متاحة دلوقتي)"
            with open(result.path, "rb") as handle:
                await message.reply_video(
                    video=handle,
                    caption=caption,
                    supports_streaming=True,
                )
            await status.delete()
        except video.VideoError as exc:
            log.warning("video build failed: %s", exc)
            await status.edit_text("معلش، الفيديو مش طلع. جرب موضوع أقصر 🙏")
        finally:
            shutil.rmtree(workdir, ignore_errors=True)


# -------------------------------------------------------------------- التسجيل

async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.exception("unhandled error", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text("حصلت مشكلة عندي، جرب تاني بعد شوية 🙏")
        except TelegramError:
            pass


async def _selftest(settings: Settings) -> None:
    """اختبار سريع عند التشغيل (بيتفعل بمتغير SELFTEST_ON_START)."""
    log = logging.getLogger("sanad.selftest")
    log.info("SELFTEST بدأ")
    try:
        reply = await llm.chat(settings, persona.chat_system(user_name="مصطفى"), [],
                               "ازيك، قولي حاجة لطيفة في سطر")
        log.info("SELFTEST-1-رد-عادي: %s", reply.text.replace("\n", " | ")[:400])
    except Exception as exc:  # noqa: BLE001
        log.error("SELFTEST-1 فشل: %r", exc)

    try:
        results = []
        try:
            results = await search.web_search(
                settings, "انت عمري ام كلثوم أغنية official YouTube Spotify Apple Music Anghami")
        except Exception as exc:  # noqa: BLE001
            log.error("SELFTEST-2 البحث فشل: %r", exc)
        links = _music_links(results)
        log.info("SELFTEST-2-بحث-أغنية: نتايج=%s لينكات=%s", len(results),
                 _platform_links("انت عمري ام كلثوم", results))
        reply = await llm.chat(
            settings, persona.song_system(), [],
            f"الأغنية: انت عمري\nنتايج البحث:\n{search.format_for_model(results)}\n\nسطرين بس من غير لينكات.",
            max_tokens=200)
        log.info("SELFTEST-2-وصف-أغنية: %s", reply.text.replace("\n", " | ")[:300])
    except Exception as exc:  # noqa: BLE001
        log.error("SELFTEST-2 فشل: %r", exc)

    log.info("SELFTEST-3-رفض-تنزيل: %s", DOWNLOAD_REFUSAL)
    log.info("SELFTEST خلص")


async def post_init(app: Application) -> None:
    from telegram import BotCommand

    commands = [
        BotCommand("start", "ابدأ من هنا"),
        BotCommand("help", "كل الأوامر والحدود"),
        BotCommand("search", "بحث في النت"),
        BotCommand("video", "فيديو شرح قصير"),
        BotCommand("privacy", "رسايلك بتروح فين"),
        BotCommand("reset", "امسح ذاكرة المحادثة"),
        BotCommand("id", "رقمك على تيليجرام"),
    ]
    try:
        await app.bot.set_my_commands(commands)
    except TelegramError as exc:
        log.warning("set_my_commands failed: %s", exc)

    settings = app.bot_data.get("settings")
    if settings is not None and getattr(settings, "selftest", False):
        try:
            app.create_task(_selftest(settings))
        except Exception as exc:  # noqa: BLE001
            log.warning("selftest skipped: %s", exc)


def register(app: Application) -> None:
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("privacy", cmd_privacy))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CommandHandler("ban", cmd_ban))
    app.add_handler(CommandHandler("unban", cmd_unban))
    app.add_handler(CommandHandler("broadcast", cmd_broadcast))
    app.add_handler(CommandHandler("video", cmd_video))

    app.add_handler(MessageHandler(filters.Document.ALL | filters.PHOTO, on_file))
    app.add_handler(MessageHandler(filters.VIDEO | filters.VIDEO_NOTE, on_video))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    app.add_error_handler(on_error)
