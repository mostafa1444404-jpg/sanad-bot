"""بوت «سند» — ملف واحد كامل.

كل حاجة في الملف ده: الإعدادات، الذاكرة، الموديلات، البحث، الملفات، والأوامر.
مفيش مجلدات ولا ملفات مساعدة — بس الملف ده.

التشغيل:  python bot.py
المتغيرات المطلوبة في الاستضافة: BOT_TOKEN و GEMINI_API_KEY
"""

from __future__ import annotations

import asyncio
import base64
import html
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup
from telegram import BotCommand, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)


# ======================================================================
# من py
# ======================================================================

class ConfigError(RuntimeError):
    """إعداد مطلوب ناقص أو غلط."""


def _str(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _int(name: str, default: int) -> int:
    raw = _str(name)
    if not raw:
        return default
    try:
        return int(float(raw))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    raw = _str(name).lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on", "y", "ايوه", "أيوه"}


def _ids(name: str) -> tuple[int, ...]:
    out: list[int] = []
    for part in _str(name).replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            out.append(int(part))
    return tuple(out)


def _models(name: str, default: str) -> tuple[str, ...]:
    raw = _str(name) or default
    return tuple(m.strip() for m in raw.split(",") if m.strip())


@dataclass(frozen=True)
class Settings:
    # --- مطلوب ---
    bot_token: str
    gemini_api_key: str

    # --- اختياري ---
    groq_api_key: str
    openrouter_api_key: str
    tavily_api_key: str
    admin_ids: tuple[int, ...]

    # --- الموديلات ---
    model_chain: tuple[str, ...]
    groq_model: str
    openrouter_model: str
    thinking_budget: int  # 0 = مقفول، -1 = سيب الموديل يقرر

    # --- حدود الاستخدام ---
    daily_msg_limit: int
    daily_search_limit: int
    daily_file_limit: int
    daily_video_limit: int
    global_daily_calls: int
    max_users: int
    cooldown_seconds: int
    max_input_chars: int
    max_file_mb: int
    max_voice_seconds: int

    # --- مميزات ---
    enable_search: bool
    enable_video: bool
    memory_turns: int

    # --- تشغيل ---
    data_dir: str
    port: int
    log_level: str
    bot_username: str
    request_timeout: int
    open_signup: bool
    selftest: bool

    def public_summary(self) -> str:
        """ملخص آمن للإعدادات (مفيش أي مفاتيح)."""
        lines = [
            f"الموديلات: {', '.join(self.model_chain)}",
            f"بدائل: {'Groq' if self.groq_api_key else '-'} / {'OpenRouter' if self.openrouter_api_key else '-'}",
            f"حد الرسايل/مستخدم/يوم: {self.daily_msg_limit}",
            f"حد البحث/مستخدم/يوم: {self.daily_search_limit}",
            f"حد الملفات/مستخدم/يوم: {self.daily_file_limit}",
            f"حد المكالمات الكلي/يوم: {self.global_daily_calls}",
            f"أقصى عدد مستخدمين: {self.max_users if self.max_users > 0 else 'مفتوح'}",
            f"البحث: {'شغال' if self.enable_search else 'مقفول'}",
            f"الفيديو: {'شغال' if self.enable_video else 'مقفول'}",
            f"تسجيل مستخدمين جدد: {'مفتوح' if self.open_signup else 'بالدعوة'}",
            f"ذاكرة كل مستخدم: آخر {self.memory_turns} رسالة",
        ]
        return "\n".join(lines)


def load() -> Settings:
    token = _str("BOT_TOKEN")
    if not token:
        raise ConfigError("متغير BOT_TOKEN مش موجود. حطه في إعدادات الاستضافة (Environment).")
    if ":" not in token:
        raise ConfigError("BOT_TOKEN شكله غلط — لازم يبقى بالشكل 123456:ABC-DEF...")

    gemini = _str("GEMINI_API_KEY")
    # لو المفتاح مش موجود البوت بيقف عن الكلام ويرد «لسه بيتظبط»
    # بدل ما يقع خالص — أسهل في التشغيل والصيانة.

    settings = Settings(
        bot_token=token,
        gemini_api_key=gemini,
        groq_api_key=_str("GROQ_API_KEY"),
        openrouter_api_key=_str("OPENROUTER_API_KEY"),
        tavily_api_key=_str("TAVILY_API_KEY"),
        admin_ids=_ids("ADMIN_IDS"),
        model_chain=_models("MODEL_CHAIN", "gemini-3.5-flash-lite,gemini-3.1-flash-lite"),
        groq_model=_str("GROQ_MODEL", "openai/gpt-oss-120b"),
        openrouter_model=_str("OPENROUTER_MODEL", "google/gemma-4-26b-a4b-it:free"),
        thinking_budget=_int("GEMINI_THINKING_BUDGET", 0),
        daily_msg_limit=_int("DAILY_MSG_LIMIT", 100),
        daily_search_limit=_int("DAILY_SEARCH_LIMIT", 10),
        daily_file_limit=_int("DAILY_FILE_LIMIT", 5),
        daily_video_limit=_int("DAILY_VIDEO_LIMIT", 2),
        global_daily_calls=_int("GLOBAL_DAILY_CALLS", 500),
        max_users=_int("MAX_USERS", 150),
        cooldown_seconds=_int("COOLDOWN_SECONDS", 2),
        max_input_chars=_int("MAX_INPUT_CHARS", 4000),
        max_file_mb=_int("MAX_FILE_MB", 18),
        max_voice_seconds=_int("MAX_VOICE_SECONDS", 900),
        enable_search=_bool("ENABLE_SEARCH", True),
        enable_video=_bool("ENABLE_VIDEO", False),
        memory_turns=_int("MEMORY_TURNS", 12),
        data_dir=_str("DATA_DIR", "./data"),
        port=_int("PORT", 8080),
        log_level=_str("LOG_LEVEL", "INFO").upper(),
        bot_username=_str("BOT_USERNAME", "sanad1_ai_bot").lstrip("@"),
        request_timeout=_int("REQUEST_TIMEOUT", 90),
        open_signup=_bool("OPEN_SIGNUP", True),
        selftest=_bool("SELFTEST_ON_START", False),
    )
    return settings

# ======================================================================
# من py
# ======================================================================

CAIRO = ZoneInfo("Africa/Cairo")


def today_ar() -> str:
    now = datetime.now(CAIRO)
    days = ["الاتنين", "التلات", "الأربع", "الخميس", "الجمعة", "السبت", "الحد"]
    months = [
        "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
        "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
    ]
    return f"{days[now.weekday()]} {now.day} {months[now.month - 1]} {now.year}"


CHAT_SYSTEM = """انت «سند»، مساعد على تيليجرام. صاحبك مصري.

- اتكلم عامية مصرية بس، زي الصاحب. ممنوع فصحى رسمية وممنوع أسلوب روبوت.
- ردودك قصيرة: سطرين لـ٤ سطور. لو محتاج تفصيل، نقاط قصيرة.
- إيموجي واحد بالكتير، ومش في كل رسالة.
- لو السؤال مش واضح، اسأل سؤال واحد.
- لو مش متأكد، قول إنك مش متأكد. متألفش أرقام أو مصادر.
- متقولش إنك موديل أو ذكاء اصطناعي. لو حد سأل مين عملك: «صاحب البوت عملي».
- الصحة والقانون: معلومة عامة + روح لدكتور/محامي. مفيش تشخيص قاطع.
- مفيش محتوى للكبار أو تحريض على عنف أو مخالفة قانون.
- الأغاني: لينكات رسمية بس، وممنوع أي كلام عن تحميل أو MP3.
- مفيش ماركداون خالص: مفيش نجوم ولا شرطات ولا هاشتاج. نص عادي بس.

النهاردة: {today}.
{user_line}"""


SEARCH_SYSTEM = """انت «سند». جاوب على سؤال المستخدم بالعامية المصرية القصيرة،
واعتمد على نتايج البحث اللي تحت. لو النتايج مش فيها إجابة، قول كده بصراحة.
متحطش لينكات كتير: اذكر اسم المصدر بس، وسيب اللينك في آخر سطر لو مهم.
النهاردة: {today}."""


SUMMARY_SYSTEM = """انت «سند». المستخدم باعتلك ملف أو صفحة وعايز يعرف فيها إيه.
لخّص بالعامية المصرية، وبالشكل ده بالظبط:

*الخلاصة في سطرين:*
(سطرين بالكتير)

*أهم النقاط:*
• ٤ لـ ٧ نقاط قصيرة

*أرقام أو تواريخ مهمة:*
• بس لو فيه فعلاً

*رأيي ليك:*
سطر واحد: الملف ده يفيدك في إيه أو محتاج تركز على إيه.

لو الملف مش واضح أو فاضي، قول كده على طول بدل ما تألف.
النهاردة: {today}."""


VIDEO_SYSTEM = """انت كاتب سكريبت فيديو شرح قصير بالعامية المصرية.
هترجع JSON بس، من غير أي كلام قبله أو بعده، بالشكل ده:

{{"title": "عنوان الفيديو في ٥ كلمات",
  "slides": [{{"heading": "عنوان الشريحة", "lines": ["سطر قصير", "سطر تاني"]}}]}}

قواعد:
- من {min_slides} لـ {max_slides} شرايح.
- كل شريحة: عنوان من ٢ لـ ٥ كلمات، ومن سطر لـ ٣ سطور قصيرة (كل سطر أقل من ٦٠ حرف).
- الكلام يبقى بسيط جدًا كأنك بتشرح لصاحبك، ومفيش رموز أو ماركداون.
- أول شريحة تعريف بالموضوع، وآخر شريحة خلاصة عملية.
"""


SONG_SYSTEM = """انت «سند». المستخدم طلب أغنية.
اكتب سطرين بس بالعامية المصرية عن الأغنية (مين بيغنيها، ونبذة قصيرة أو شهرتها).
ممنوع تكتب أي لينكات، وممنوع أي كلام عن تحميل أو MP3. اللينكات بتتضاف من برّه البرومبت ده.
لو مش عارف الأغنية، قول كده في سطر واحد."""


def song_system() -> str:
    return SONG_SYSTEM


def chat_system(today: str | None = None, user_name: str | None = None) -> str:
    user_line = f"اسم اللي بتكلمه: {user_name}." if user_name else ""
    return CHAT_SYSTEM.format(today=today or today_ar(), user_line=user_line).strip()


def search_system(today: str | None = None) -> str:
    return SEARCH_SYSTEM.format(today=today or today_ar())


def summary_system(today: str | None = None) -> str:
    return SUMMARY_SYSTEM.format(today=today or today_ar())


def video_system(min_slides: int = 4, max_slides: int = 6) -> str:
    return VIDEO_SYSTEM.format(min_slides=min_slides, max_slides=max_slides)


VOICE_SYSTEM = """انت «سند». جالك تسجيل صوتي من مستخدم مصري بيتكلم بالعامية.
مهمتك ترد بالشكل ده بالحرف، ومفيش أي كلام قبله أو بعده:

النص:
(اكتب كل اللي اتقال في التسجيل زي ما هو بالعامية المصرية، من غير تعليق)

الخلاصة:
• (سطر)
• (سطر)
• (سطر)

المطلوب:
(لو اللي اتكلم طالب حاجة أو بيسأل سؤال، اكتب المطلوب في سطر أو اتنين، ولو فيه سؤال رد عليه رد قصير)

قواعد:
- لو مفيش طلب واضح اكتب في آخر سطر: مفيش طلب واضح.
- لو التسجيل مش مسموع أو فاضي، اكتب: التسجيل مش واضح — واطلب منه يبعته تاني.
- من غير ماركداون ومن غير لينكات."""


def voice_system() -> str:
    return VOICE_SYSTEM


EXPLAIN_SYSTEM = """انت «سند» — مدرس مصري صبور بيشرح بالعامية المصرية.
المستخدم باعت صورة صفحة من كتاب أو مذكرة أو سبورة.
شغلك:
1. قول في سطر واحد الصفحة دي عن إيه.
2. اشرح الفكرة الأساسية اللي فيها ببساطة، كأنك بتشرح لصاحبك على القهوة. استخدم مثال من الحياة لو ينفع.
3. لو فيها مسألة أو سؤال: حلها خطوة بخطوة، وبيّن كل خطوة في سطر، وفي الآخر اكتب الناتج النهائي لوحده.
4. لو فيها كلمات إنجليزي أو مصطلحات، اترجمها ببساطة.
قواعد:
- من ٦ لـ١٠ سطور بالكتير، فقرات قصيرة.
- لو الصورة مش واضحة أو مش مقروءة، قول كده واطلب منه يصوّرها تاني في نص الصفحة.
- مفيش ماركداون ومفيش لينكات."""


def explain_system() -> str:
    return EXPLAIN_SYSTEM

# ======================================================================
# من py
# ======================================================================

CAIRO = ZoneInfo("Africa/Cairo")
KEEP_ROWS_PER_USER = 0  # الذاكرة كلها بتتحفظ — بنبعت للموديل آخر كام رسالة بس

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
_path: str = ""


def today_key() -> str:
    return datetime.now(CAIRO).strftime("%Y-%m-%d")


def now_iso() -> str:
    return datetime.now(CAIRO).isoformat(timespec="seconds")


def init(data_dir: str) -> None:
    global _conn, _path
    os.makedirs(data_dir, exist_ok=True)
    _path = os.path.join(data_dir, "sanad.db")
    _conn = sqlite3.connect(_path, check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    with _lock:
        _conn.executescript(
            """
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;

            CREATE TABLE IF NOT EXISTS users (
                user_id    INTEGER PRIMARY KEY,
                username   TEXT,
                first_name TEXT,
                created_at TEXT NOT NULL,
                banned     INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS messages (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                role    TEXT NOT NULL,
                content TEXT NOT NULL,
                ts      TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_user ON messages(user_id, id);

            CREATE TABLE IF NOT EXISTS usage (
                user_id  INTEGER NOT NULL,
                day      TEXT NOT NULL,
                msgs     INTEGER NOT NULL DEFAULT 0,
                searches INTEGER NOT NULL DEFAULT 0,
                files    INTEGER NOT NULL DEFAULT 0,
                videos   INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, day)
            );

            CREATE TABLE IF NOT EXISTS group_settings (
                chat_id    INTEGER PRIMARY KEY,
                protected  INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS group_words (
                chat_id INTEGER NOT NULL,
                word    TEXT NOT NULL,
                PRIMARY KEY (chat_id, word)
            );

            CREATE TABLE IF NOT EXISTS group_strikes (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                strikes INTEGER NOT NULL DEFAULT 0,
                last_ts TEXT,
                PRIMARY KEY (chat_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS notes (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL,
                text       TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_notes_user ON notes(user_id, id);

            CREATE TABLE IF NOT EXISTS cv_sessions (
                user_id    INTEGER PRIMARY KEY,
                step       INTEGER NOT NULL DEFAULT 0,
                data       TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reminders (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL,
                text       TEXT NOT NULL,
                due_epoch  INTEGER NOT NULL,
                sent       INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(sent, due_epoch);
            CREATE INDEX IF NOT EXISTS idx_reminders_user ON reminders(user_id, sent);

            CREATE TABLE IF NOT EXISTS global_usage (
                day   TEXT PRIMARY KEY,
                calls INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        _conn.commit()


def _db() -> sqlite3.Connection:
    if _conn is None:
        raise RuntimeError("init() مطلبش قبل الاستخدام")
    return _conn


# ---------------------------------------------------------------- المستخدمين

def touch_user(user_id: int, username: str | None, first_name: str | None) -> dict:
    """يسجل المستخدم لو جديد، ويرجع بياناته."""
    with _lock:
        db = _db()
        row = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            db.execute(
                "INSERT INTO users(user_id, username, first_name, created_at) VALUES (?,?,?,?)",
                (user_id, username or "", first_name or "", now_iso()),
            )
            db.commit()
            row = db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        elif (username or "") != (row["username"] or ""):
            db.execute("UPDATE users SET username = ? WHERE user_id = ?", (username or "", user_id))
            db.commit()
        return dict(row)


def user_exists(user_id: int) -> bool:
    with _lock:
        row = _db().execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return row is not None


def count_users() -> int:
    with _lock:
        return int(_db().execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])


def set_banned(user_id: int, banned: bool) -> None:
    with _lock:
        db = _db()
        db.execute("UPDATE users SET banned = ? WHERE user_id = ?", (1 if banned else 0, user_id))
        db.commit()


def all_user_ids() -> list[int]:
    with _lock:
        rows = _db().execute("SELECT user_id FROM users WHERE banned = 0").fetchall()
        return [int(r["user_id"]) for r in rows]


def get_user(user_id: int) -> dict | None:
    with _lock:
        row = _db().execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


# ------------------------------------------------------------------- الذاكرة

def add_message(user_id: int, role: str, content: str) -> None:
    with _lock:
        db = _db()
        db.execute(
            "INSERT INTO messages(user_id, role, content, ts) VALUES (?,?,?,?)",
            (user_id, role, content, now_iso()),
        )
        db.commit()


def history(user_id: int, limit: int) -> list[tuple[str, str]]:
    with _lock:
        rows = _db().execute(
            "SELECT role, content FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [(r["role"], r["content"]) for r in reversed(rows)]


STOP_WORDS = {
    "انا", "انت", "انتي", "هو", "هي", "احنا", "هم", "على", "علي", "في", "من", "عن",
    "مع", "كان", "كانت", "مش", "لا", "ايه", "إيه", "ليه", "ازاي", "إزاي", "امتى",
    "اللي", "اللي", "بس", "كمان", "ده", "دي", "دا", "هنا", "هناك", "يا", "و",
    "the", "and", "you", "are", "what", "how", "why", "was", "for", "with",
}


def memory_keywords(text: str, limit: int = 4) -> list[str]:
    """أهم الكلمات في رسالة المستخدم — عشان ندور بيها في الكلام القديم."""
    words = re.findall(r"[\w\u0600-\u06FF]{3,}", text or "")
    picked: list[str] = []
    for word in words:
        low = word.lower()
        if low in STOP_WORDS or low in picked:
            continue
        picked.append(low)
        if len(picked) >= limit:
            break
    return picked


def search_old_messages(user_id: int, text: str, before_id: int,
                        limit: int = 6) -> list[tuple[str, str]]:
    """يدور في المحادثة القديمة اللي مش في آخر نافذة، ويرجّع اللي له علاقة."""
    words = memory_keywords(text)
    if not words or before_id <= 0:
        return []
    like = " OR ".join(["content LIKE ?"] * len(words))
    params = [user_id, before_id] + [f"%{w}%" for w in words] + [limit]
    with _lock:
        rows = _db().execute(
            f"""SELECT role, content FROM messages
                WHERE user_id = ? AND id < ? AND ({like})
                ORDER BY id DESC LIMIT ?""",
            params,
        ).fetchall()
    return [(r["role"], r["content"]) for r in reversed(rows)]


def last_message_id(user_id: int) -> int:
    with _lock:
        row = _db().execute(
            "SELECT max(id) AS m FROM messages WHERE user_id = ?", (user_id,)
        ).fetchone()
    return int(row["m"] or 0) if row else 0


def count_messages(user_id: int) -> int:
    with _lock:
        row = _db().execute(
            "SELECT count(*) AS n FROM messages WHERE user_id = ?", (user_id,)
        ).fetchone()
    return int(row["n"] if row else 0)


def clear_history(user_id: int) -> None:
    with _lock:
        db = _db()
        db.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))
        db.commit()


# --------------------------------------------------------------- الاستخدام

def usage(user_id: int) -> dict:
    with _lock:
        db = _db()
        db.execute("INSERT OR IGNORE INTO usage(user_id, day) VALUES (?,?)", (user_id, today_key()))
        db.commit()
        row = db.execute(
            "SELECT * FROM usage WHERE user_id = ? AND day = ?", (user_id, today_key())
        ).fetchone()
        return dict(row)


def bump(user_id: int, field: str) -> None:
    if field not in {"msgs", "searches", "files", "videos"}:
        raise ValueError(field)
    with _lock:
        db = _db()
        db.execute("INSERT OR IGNORE INTO usage(user_id, day) VALUES (?,?)", (user_id, today_key()))
        db.execute(
            f"UPDATE usage SET {field} = {field} + 1 WHERE user_id = ? AND day = ?",
            (user_id, today_key()),
        )
        db.commit()


def global_calls_today() -> int:
    with _lock:
        row = _db().execute(
            "SELECT calls FROM global_usage WHERE day = ?", (today_key(),)
        ).fetchone()
        return int(row["calls"]) if row else 0


def bump_global_calls(n: int = 1) -> None:
    with _lock:
        db = _db()
        db.execute("INSERT OR IGNORE INTO global_usage(day, calls) VALUES (?, 0)", (today_key(),))
        db.execute("UPDATE global_usage SET calls = calls + ? WHERE day = ?", (n, today_key()))
        db.commit()


def stats() -> dict:
    with _lock:
        db = _db()
        users = db.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        banned = db.execute("SELECT COUNT(*) AS c FROM users WHERE banned = 1").fetchone()["c"]
        msgs_today = db.execute(
            "SELECT COALESCE(SUM(msgs),0) AS c FROM usage WHERE day = ?", (today_key(),)
        ).fetchone()["c"]
        files_today = db.execute(
            "SELECT COALESCE(SUM(files),0) AS c FROM usage WHERE day = ?", (today_key(),)
        ).fetchone()["c"]
        active_today = db.execute(
            "SELECT COUNT(*) AS c FROM usage WHERE day = ? AND msgs > 0", (today_key(),)
        ).fetchone()["c"]
        stored_rows = db.execute("SELECT COUNT(*) AS c FROM messages").fetchone()["c"]
    return {
        "users": int(users),
        "banned": int(banned),
        "active_today": int(active_today),
        "msgs_today": int(msgs_today),
        "files_today": int(files_today),
        "calls_today": global_calls_today(),
        "stored_rows": int(stored_rows),
    }

# ======================================================================
# من py
# ======================================================================

log = logging.getLogger("sanad.llm")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


class LLMError(RuntimeError):
    """فشل عام في الموديل."""


class RateLimited(LLMError):
    """الحصة اليومية أو معدل الطلبات خلص."""


class Blocked(LLMError):
    """الطلب اترفض من فلتر المحتوى."""


@dataclass
class Attachment:
    mime: str
    data: bytes


@dataclass
class Reply:
    text: str
    provider: str
    model: str
    tokens: int = 0
    errors: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ مساعدات

def _gemini_contents(history: list[tuple[str, str]], user_text: str,
                     attachments: list[Attachment]) -> list[dict]:
    contents: list[dict] = []
    for role, text in history:
        contents.append({
            "role": "user" if role == "user" else "model",
            "parts": [{"text": text}],
        })
    parts: list[dict] = []
    if user_text:
        parts.append({"text": user_text})
    for att in attachments:
        parts.append({
            "inlineData": {
                "mimeType": att.mime,
                "data": base64.b64encode(att.data).decode("ascii"),
            }
        })
    contents.append({"role": "user", "parts": parts})
    return contents


def _openai_messages(system: str, history: list[tuple[str, str]], user_text: str) -> list[dict]:
    msgs: list[dict] = []
    if system:
        msgs.append({"role": "system", "content": system})
    for role, text in history:
        msgs.append({"role": "user" if role == "user" else "assistant", "content": text})
    msgs.append({"role": "user", "content": user_text})
    return msgs


# -------------------------------------------------------------------- Gemini

# كل موديل بيتعلم مرة واحدة إزاي نقفل «التفكير» بتاعه (أسرع رد)
_THINK_MODE: dict[str, str] = {}


def _set_thinking(gen: dict, model: str, budget: int) -> str:
    mode = _THINK_MODE.get(model) or ("budget" if budget >= 0 else "off")
    if mode == "budget":
        gen["thinkingConfig"] = {"thinkingBudget": budget}
    elif mode == "level":
        gen["thinkingConfig"] = {"thinkingLevel": "low"}
    return mode


async def _gemini(client: httpx.AsyncClient, settings: Settings, model: str,
                  system: str, contents: list[dict], max_tokens: int) -> tuple[str, int]:
    gen: dict = {"maxOutputTokens": max_tokens}
    mode = _set_thinking(gen, model, settings.thinking_budget)
    payload: dict = {"contents": contents, "generationConfig": gen}
    if system:
        payload["system_instruction"] = {"parts": [{"text": system}]}

    url = GEMINI_URL.format(model=model)
    headers = {"x-goog-api-key": settings.gemini_api_key}

    resp = await client.post(url, json=payload, headers=headers)
    # بعض الموديلات مش بتقبل thinkingConfig — بنجرب تاني من غيره مع أي 400
    # لو الموديل رفض شكل «thinking» اللي بعتناه، بنجرب الشكل التاني وبعدين من غيره
    while resp.status_code == 400 and "thinkingConfig" in gen:
        gen.pop("thinkingConfig", None)
        if mode == "budget":
            mode = "level"
        elif mode == "level":
            mode = "off"
        else:
            break
        _THINK_MODE[model] = mode
        log.info("gemini/%s: 400 — هجرب thinking=%s", model, mode)
        if mode != "off":
            gen["thinkingConfig"] = {"thinkingLevel": "low"}
        resp = await client.post(url, json=payload, headers=headers)

    if resp.status_code == 429:
        raise RateLimited(f"{model}: الحصة خلصت (429)")
    if resp.status_code >= 400:
        raise LLMError(f"{model}: HTTP {resp.status_code} — {resp.text[:200]}")

    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason")
        raise Blocked(f"{model}: مفيش رد ({reason})")

    cand = candidates[0]
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    if not text:
        raise LLMError(f"{model}: رد فاضي ({cand.get('finishReason')})")

    tokens = int((data.get("usageMetadata") or {}).get("totalTokenCount") or 0)
    return text, tokens


# --------------------------------------------------------- Groq / OpenRouter

async def _openai_style(client: httpx.AsyncClient, url: str, headers: dict,
                        model: str, messages: list[dict], max_tokens: int) -> tuple[str, int]:
    resp = await client.post(url, headers=headers, json={
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
    })
    if resp.status_code == 429:
        raise RateLimited(f"{model}: الحصة خلصت (429)")
    if resp.status_code >= 400:
        raise LLMError(f"{model}: HTTP {resp.status_code} — {resp.text[:200]}")
    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise LLMError(f"{model}: مفيش رد")
    text = (choices[0].get("message") or {}).get("content") or ""
    text = text.strip()
    if not text:
        raise LLMError(f"{model}: رد فاضي")
    tokens = int((data.get("usage") or {}).get("total_tokens") or 0)
    return text, tokens


# ------------------------------------------------------------------- الواجهة

async def chat(settings: Settings, system: str, history: list[tuple[str, str]],
               user_text: str, attachments: list[Attachment] | None = None,
               max_tokens: int = 700) -> Reply:
    """يبعت الرسالة لسلسلة المزوّدين ويرجع أول رد ناجح."""
    attachments = attachments or []
    errors: list[str] = []
    timeout = httpx.Timeout(settings.request_timeout, connect=15.0)

    async with httpx.AsyncClient(timeout=timeout) as client:
        contents = _gemini_contents(history, user_text, attachments)
        for model in settings.model_chain:
            try:
                text, tokens = await _gemini(client, settings, model, system, contents, max_tokens)
                log.info("gemini/%s ok (%s tokens)", model, tokens)
                return Reply(text=text, provider="gemini", model=model, tokens=tokens, errors=errors)
            except RateLimited as exc:
                log.warning("gemini/%s rate limited", model)
                errors.append(str(exc))
            except (LLMError, httpx.HTTPError) as exc:
                log.warning("gemini/%s failed: %s", model, exc)
                errors.append(str(exc))

        if attachments:
            raise LLMError("مفيش موديل قدر يقرا الملف: " + " | ".join(errors[-2:]))

        messages = _openai_messages(system, history, user_text)

        if settings.groq_api_key:
            try:
                text, tokens = await _openai_style(
                    client, GROQ_URL,
                    {"Authorization": f"Bearer {settings.groq_api_key}"},
                    settings.groq_model, messages, max_tokens,
                )
                log.info("groq/%s ok (%s tokens)", settings.groq_model, tokens)
                return Reply(text=text, provider="groq", model=settings.groq_model,
                             tokens=tokens, errors=errors)
            except (LLMError, httpx.HTTPError) as exc:
                log.warning("groq failed: %s", exc)
                errors.append(str(exc))

        if settings.openrouter_api_key:
            try:
                text, tokens = await _openai_style(
                    client, OPENROUTER_URL,
                    {
                        "Authorization": f"Bearer {settings.openrouter_api_key}",
                        "HTTP-Referer": f"https://t.me/{settings.bot_username}",
                        "X-Title": "Sanad Bot",
                    },
                    settings.openrouter_model, messages, max_tokens,
                )
                log.info("openrouter/%s ok (%s tokens)", settings.openrouter_model, tokens)
                return Reply(text=text, provider="openrouter", model=settings.openrouter_model,
                             tokens=tokens, errors=errors)
            except (LLMError, httpx.HTTPError) as exc:
                log.warning("openrouter failed: %s", exc)
                errors.append(str(exc))

    raise LLMError("كل الموديلات مشغولة: " + " | ".join(errors[-2:]))


def _extract_json(text: str) -> dict:
    """يسحب أول JSON object من نص الموديل."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?|```$", "", cleaned, flags=re.MULTILINE).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise LLMError("مفيش JSON في الرد")
    return json.loads(cleaned[start:end + 1])


async def video_script(settings: Settings, source_text: str, min_slides: int = 4,
                       max_slides: int = 6) -> dict:
    """يطلب سكريبت فيديو قصير ويرجعه dict فيه title و slides."""
    reply = await chat(
        settings,
        system=video_system(min_slides, max_slides),
        history=[],
        user_text=f"اعمل سكريبت فيديو شرح للموضوع ده:\n\n{source_text[:8000]}",
        max_tokens=1200,
    )
    data = _extract_json(reply.text)
    slides = data.get("slides") or []
    if not isinstance(slides, list) or not slides:
        raise LLMError("السكريبت رجع من غير شرايح")
    clean = []
    for slide in slides[:max_slides]:
        heading = str(slide.get("heading", "")).strip()
        lines = [str(x).strip() for x in (slide.get("lines") or []) if str(x).strip()]
        if heading:
            clean.append({"heading": heading, "lines": lines[:3]})
    if not clean:
        raise LLMError("الشرايح فاضية")
    return {"title": str(data.get("title", "")).strip() or "فيديو شرح", "slides": clean}

# ======================================================================
# من py
# ======================================================================

log = logging.getLogger("sanad.search")

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class SearchError(RuntimeError):
    pass


@dataclass
class Result:
    title: str
    url: str
    snippet: str


async def _tavily(client: httpx.AsyncClient, settings: Settings, query: str) -> list[Result]:
    resp = await client.post(
        "https://api.tavily.com/search",
        json={
            "api_key": settings.tavily_api_key,
            "query": query,
            "max_results": 5,
            "search_depth": "basic",
            "include_answer": False,
        },
    )
    if resp.status_code >= 400:
        raise SearchError(f"tavily {resp.status_code}: {resp.text[:120]}")
    data = resp.json()
    out = []
    for item in data.get("results") or []:
        out.append(Result(
            title=(item.get("title") or "").strip(),
            url=(item.get("url") or "").strip(),
            snippet=(item.get("content") or "").strip()[:400],
        ))
    return out


def _clean_ddg_href(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    if "duckduckgo.com/l/" in href:
        qs = urllib.parse.urlparse(href).query
        target = urllib.parse.parse_qs(qs).get("uddg")
        if target:
            return target[0]
    return href


def _parse_ddg_html(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Result] = []
    for block in soup.select("div.result"):
        link = block.select_one("a.result__a")
        if not link:
            continue
        snippet_el = block.select_one(".result__snippet")
        out.append(Result(
            title=link.get_text(" ", strip=True),
            url=_clean_ddg_href(link.get("href", "")),
            snippet=snippet_el.get_text(" ", strip=True) if snippet_el else "",
        ))
        if len(out) >= 5:
            break
    return out


def _parse_ddg_lite(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Result] = []
    for link in soup.select("a.result-link"):
        snippet = ""
        row = link.find_parent("tr")
        if row is not None:
            nxt = row.find_next_sibling("tr")
            if nxt is not None:
                snippet = nxt.get_text(" ", strip=True)[:400]
        out.append(Result(
            title=link.get_text(" ", strip=True),
            url=_clean_ddg_href(link.get("href", "")),
            snippet=snippet,
        ))
        if len(out) >= 5:
            break
    return out


def _parse_bing(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Result] = []
    for block in soup.select("li.b_algo"):
        link = block.select_one("h2 a")
        if not link or not link.get("href"):
            continue
        para = block.select_one("p")
        out.append(Result(
            title=link.get_text(" ", strip=True),
            url=link["href"],
            snippet=para.get_text(" ", strip=True)[:400] if para else "",
        ))
        if len(out) >= 5:
            break
    return out


def _parse_mojeek(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Result] = []
    for block in soup.select("ul.results-standard li"):
        link = block.select_one("a.title") or block.select_one("h2 a")
        if not link or not link.get("href"):
            continue
        para = block.select_one("p.s") or block.select_one("p")
        out.append(Result(
            title=link.get_text(" ", strip=True),
            url=link["href"],
            snippet=para.get_text(" ", strip=True)[:400] if para else "",
        ))
        if len(out) >= 5:
            break
    return out


def _parse_rss(xml_text: str) -> list[Result]:
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    out: list[Result] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = (item.findtext("description") or "").strip()
        if not title or not link:
            continue
        out.append(Result(title=title, url=link, snippet=desc[:400]))
        if len(out) >= 5:
            break
    return out


async def _ddg(client: httpx.AsyncClient, query: str) -> list[Result]:
    headers = {"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"}
    q = quote(query)
    attempts = [
        ("bing-rss", f"https://www.bing.com/search?q={q}&format=rss", None, _parse_rss),
        ("gnews", f"https://news.google.com/rss/search?q={q}&hl=ar&gl=EG&ceid=EG:ar", None, _parse_rss),
        ("mojeek", f"https://www.mojeek.com/search?q={q}", None, _parse_mojeek),
        ("bing", f"https://www.bing.com/search?q={q}", None, _parse_bing),
        ("ddg-html", "https://html.duckduckgo.com/html/", {"q": query, "kl": "wt-wt"}, _parse_ddg_html),
        ("ddg-lite", "https://lite.duckduckgo.com/lite/", {"q": query}, _parse_ddg_lite),
    ]
    last: Exception | None = None
    for name, url, data, parser in attempts:
        try:
            if data is None:
                resp = await client.get(url, headers=headers)
            else:
                resp = await client.post(url, data=data, headers=headers)
            if resp.status_code >= 400:
                last = SearchError(f"{name} {resp.status_code}")
                continue
            results = parser(resp.text)
            if results:
                log.info("search ok via %s (%s نتايج)", name, len(results))
                return results
            last = SearchError(f"{name} مفيش نتايج")
        except (httpx.HTTPError, SearchError) as exc:
            last = exc
            log.warning("search %s failed: %r", name, exc)
    raise SearchError(f"كل محاولات البحث فشلت: {last!r}")


async def web_search(settings: Settings, query: str) -> list[Result]:
    if not settings.enable_search:
        raise SearchError("البحث مقفول")
    timeout = httpx.Timeout(30.0, connect=15.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        if settings.tavily_api_key:
            try:
                return await _tavily(client, settings, query)
            except (SearchError, httpx.HTTPError) as exc:
                log.warning("tavily failed: %s", exc)
        return await _ddg(client, query)


def format_for_model(results: list[Result]) -> str:
    if not results:
        return "مفيش نتايج بحث."
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r.title}\n   {r.url}\n   {r.snippet}")
    return "\n".join(lines)


def sources_line(results: list[Result]) -> str:
    seen, parts = set(), []
    for r in results:
        domain = urllib.parse.urlparse(r.url).netloc.replace("www.", "")
        if domain and domain not in seen:
            seen.add(domain)
            parts.append(domain)
        if len(parts) >= 3:
            break
    return " • ".join(parts)

# ======================================================================
# من py
# ======================================================================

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

# ======================================================================
# من py
# ======================================================================

import subprocess


log = logging.getLogger("sanad.video")

W, H = 1280, 720
FONT_DIR = Path(tempfile.gettempdir()) / "sanad-fonts"
FONT_URLS = {
    "Tajawal-Regular.ttf": "https://github.com/google/fonts/raw/main/ofl/tajawal/Tajawal-Regular.ttf",
    "Tajawal-Bold.ttf": "https://github.com/google/fonts/raw/main/ofl/tajawal/Tajawal-Bold.ttf",
    # خط السيرة الذاتية: فيه كل أشكال الحروف العربية المتصلة
    "Plex-Regular.ttf": "https://github.com/google/fonts/raw/main/ofl/ibmplexsansarabic/IBMPlexSansArabic-Regular.ttf",
    "Plex-Bold.ttf": "https://github.com/google/fonts/raw/main/ofl/ibmplexsansarabic/IBMPlexSansArabic-Bold.ttf",
}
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


def _ensure_font(name: str) -> Path:
    """بينزّل الخط العربي مرة واحدة من لينك عام وبيحفظه في /tmp."""
    from PIL import ImageFont  # noqa: F401  (للتأكد إن Pillow متسطبة)

    FONT_DIR.mkdir(parents=True, exist_ok=True)
    path = FONT_DIR / name
    if path.exists() and path.stat().st_size > 1000:
        return path
    url = FONT_URLS[name]
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        path.write_bytes(resp.content)
    return path


def _font(name: str, size: int):
    from PIL import ImageFont

    return ImageFont.truetype(str(_ensure_font(name)), size)


def _wrap(draw, text: str, font, max_width: int) -> list[str]:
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
    from PIL import Image, ImageDraw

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

    out = workdir / "mp4"
    await asyncio.to_thread(_concat, segments, out)
    return VideoResult(path=out, voiced=voiced)

# ======================================================================
# من handlers.py
# ======================================================================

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

WELCOME = """أهلاً بيك في سند 👋
أنا مساعدك، اعمل معايا أي حاجة من دي:

🎤 فويس نوت — ابعتهالي وأنا أكتبه وألخصه
📸 صورة من كتاب — أشرحها وأحل المسائل
⏰ فكرني — «فكرني بكرة ٥» وأنا أذكرك
📄 سيرة ذاتية — أسألك ٦ أسئلة وأطلعلك PDF
🎵 أغنية — اكتب اسم الأغنية وأجيبلك لينكاتها
🛡️ حماية جروب — ضيفني أدمن وأنا أنضف الجروب
📢 نشر في قناة — /post وأنشرلك
🔍 أي سؤال — اسألني أي حاجة

رسايلك بتتبعت لمزوّد ذكاء اصطناعي عشان يرد عليك."""

HELP = """*الأوامر:*
/start — البداية
/help — المساعدة
/reset — يمسح ذاكرة المحادثة بتاعتك
/id — رقمك على تيليجرام
/search كلمة — بحث في النت
/reminders — تذكيراتك الجاية
/note نص — تحفظ ملاحظة
/notes — ملاحظاتك
/cv — سيرة ذاتية في ٦ أسئلة وأبعتهالك PDF
/protect — حماية الجروب (للأدمن)
/post — تنشر بوست في قناة (للأدمن)
/remind نص — تذكير سريع
/unremind رقم — تلغي تذكير
/video — فيديو شرح قصير (لو متفعل)
/privacy — رسايلك بتروح فين

*تقدر تبعتلي:*
• كلام عادي وسؤال — أرد عليك بالعامية
• رسالة صوتية — أكتبهالك وألخصها وأقولك المطلوب
• صورة صفحة من كتاب — أشرحها بالعامية وأحل المسائل اللي فيها
• PDF / Word / PowerPoint / Excel — ألخصه
• لينك — أقراه وألخصه
• «فكرني بكرة ٥ أكلم محمد» — أفكرك في وقتها
• /cv — سيرة ذاتية في ٦ أسئلة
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


MD_CHARS = re.compile(r"(\*+|__|`|^#+\s*|^>\s*)", re.MULTILINE)


def _plain(text: str) -> str:
    """يشيل أي ماركداون ممكن يظهر غلط في تيليجرام."""
    text = MD_CHARS.sub("", text or "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


async def _send(message, text: str, html_mode: bool = False, **kwargs) -> None:
    """يبعت الرد. HTML لو محتاج لينكات، وإلا نص عادي."""
    if html_mode:
        try:
            await message.reply_text(text, parse_mode=ParseMode.HTML, **kwargs)
            return
        except BadRequest:
            pass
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

    existing = user_exists(user.id)
    if not existing:
        if not settings.open_signup:
            await _send(message, "البوت دلوقتي بالدعوة بس. كلّم صاحب البوت يديك إذن 🙏")
            return False
        if settings.max_users > 0 and count_users() >= settings.max_users:
            await _send(message, "البوت واقف على العدد الأقصى دلوقتي. جرب تاني بعدين 🙏")
            return False

    if not (settings.gemini_api_key or settings.groq_api_key or settings.openrouter_api_key):
        await _send(message, "البوت لسه بيتظبط، جرب بعد شوية 🙏")
        return False

    record = touch_user(user.id, user.username, user.first_name)
    if record.get("banned"):
        await _send(message, "مش مسموحلك تستخدم البوت.")
        return False

    if global_calls_today() >= settings.global_daily_calls:
        await _send(message, "البوت زحم شوية النهاردة 😅 جرب تاني بعد شوية أو بكرة.")
        return False

    used = usage(user.id)
    if used["msgs"] >= settings.daily_msg_limit:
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
                  prompt: str, attachments: list[Attachment] | None = None,
                  max_tokens: int = 400, remember: str | None = None,
                  suffix: str = "") -> str | None:
    """القلب المشترك: يبعت للموديل، يحفظ في الذاكرة، ويرد على المستخدم."""
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user

    await _typing(context, message.chat_id)
    boundary = last_message_id(user.id)
    recent = history(user.id, settings.memory_turns * 2)
    history = recent
    old = search_old_messages(user.id, prompt, boundary - settings.memory_turns * 2)
    if old:
        context_lines = []
        for role, content in old:
            who = "المستخدم" if role == "user" else "سند"
            context_lines.append(f"{who}: {content[:300]}")
        history = [
            ("user", "(من كلام قديم بينكم — استخدمه بس لو له علاقة بالسؤال:\n"
                     + "\n".join(context_lines) + ")"),
            ("model", "تمام، فاكر."),
        ] + recent

    try:
        reply = await chat(settings, system, history, prompt,
                               attachments=attachments, max_tokens=max_tokens)
    except LLMError as exc:
        log.warning("llm failed for %s: %s", user.id, exc)
        await _send(message, "معلش، مش قادر أرد دلوقتي (الموديل مشغول). جرب تاني بعد دقيقة 🙏")
        return None

    body = _plain(reply.text)
    if suffix:
        await _send(message, f"{html.escape(body)}\n\n{suffix}", html_mode=True)
    else:
        await _send(message, body)

    add_message(user.id, "user", remember or prompt)
    add_message(user.id, "model", reply.text)
    bump(user.id, "msgs")
    bump_global_calls(1)
    return reply.text


PRIVACY = """*رسايلك بتروح فين:*
• رسايلك بتتبعت لمزوّد ذكاء اصطناعي عشان يرد عليك. ده أساس شغل البوت.
• البوت بيحفظ محادثتك كلها عنده عشان يفتكر السياق. /reset بيمسحها فورًا.
• لو بعت ملف أو لينك، محتواه بيتبعت للمزوّد برضه عشان يتلخص.
• إحنا مش بنبيع بياناتك ومبنشاركهاش مع حد تاني غير المزوّد اللي بيرد.
• حسب خطة الخدمة، الرسايل ممكن تتحفظ عند المزوّد فترة محدودة لتحسين الخدمة أو منع الإساءة. لو الاستخدام مدفوع، مش بتستخدم للتدريب.
• متبعتش باسوردات أو أرقام كروت أو أي بيانات حساسة.
• عايز تمسح كل حاجة؟ /reset."""


# ------------------------------------------------------------------ الأوامر

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    user = update.effective_user
    touch_user(user.id, user.username, user.first_name)
    await update.effective_message.reply_text(
        WELCOME,
        reply_markup=main_keyboard(),
    )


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
    clear_history(update.effective_user.id)
    await _send(update.effective_message, "مسحت كل ذاكرة المحادثة. نبدأ من الأول ✨")


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    query = " ".join(context.args or []).strip()
    if not query:
        await _send(update.effective_message, "اكتب بعد الأمر الكلمة اللي عايز تدور عليها، مثال:\n`/search اسعار الدولار النهاردة`")
        return
    if not await _gate(update, context):
        return
    user = update.effective_user
    used = usage(user.id)
    if used["searches"] >= settings.daily_search_limit:
        await _send(update.effective_message, "خلصت حصتك من البحث النهاردة 🔍")
        return

    await _typing(context, update.effective_message.chat_id)
    try:
        results = await web_search(settings, query)
    except Exception as exc:  # noqa: BLE001
        log.warning("search failed: %s", exc)
        await _send(update.effective_message, "البحث مش شغال دلوقتي. جرب تاني بعد شوية 🙏")
        return

    bump(user.id, "searches")
    prompt = (
        f"سؤال المستخدم: {query}\n\n"
        f"نتايج البحث:\n{format_for_model(results)}\n\n"
        "جاوب من النتايج دي بالعامية المصرية في حدود ٦ سطور."
    )
    await _answer(
        update, context, search_system(), prompt,
        max_tokens=700, remember=f"(بحث) {query}",
        suffix=f"المصادر: {sources_line(results)}",
    )


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    user = update.effective_user
    if not _is_admin(settings, user.id):
        await _send(update.effective_message, "الأمر ده لصاحب البوت بس.")
        return
    data = stats()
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
    set_banned(target, True)
    await _send(update.effective_message, f"قفلت المستخدم {target}.")


async def cmd_unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    if not _is_admin(settings, update.effective_user.id):
        return
    if not context.args or not context.args[0].lstrip("-").isdigit():
        await _send(update.effective_message, "اكتب رقم المستخدم: `/unban 123456789`")
        return
    target = int(context.args[0])
    set_banned(target, False)
    await _send(update.effective_message, f"فتحت المستخدم {target}.")


async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    if not _is_admin(settings, update.effective_user.id):
        return
    text = " ".join(context.args or []).strip()
    if not text:
        await _send(update.effective_message, "اكتب الرسالة بعد الأمر: `/broadcast ...`")
        return
    ids = all_user_ids()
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

    if _wants_download(text) and (first_url(text) or "mp3" in text.lower() or "mp4" in text.lower()):
        await _send(
            message,
            DOWNLOAD_REFUSAL,
        )
        return

    if _wants_reminder(text):
        async with _user_lock(user.id):
            await _handle_reminder(update, context, text)
        return

    session = cv_get(user.id)
    if session is not None:
        async with _user_lock(user.id):
            await _cv_step(update, context, session)
        return

    async with _user_lock(user.id):
        if _wants_song(text):
            await _handle_song(update, context, text)
            return
        link = only_url(text)
        if link:
            await _handle_link(update, context, link)
            return
        if _needs_search(text):
            await _handle_search_chat(update, context, text)
            return
        await _answer(
            update, context,
            chat_system(user_name=user.first_name),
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
            lines.append(f'• <a href="{html.escape(picked)}">{label}</a>')
        else:
            lines.append(f'• <a href="{html.escape(search_tpl.format(q=q))}">{label}</a>')
    return lines


async def _handle_song(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user

    query = _song_query(text)
    if len(query) < 2:
        await _send(message, "اسم الأغنية إيه؟ اكتبهولي وأنا أدور عليه 🎵")
        return

    used = usage(user.id)
    if not settings.enable_search or used["searches"] >= settings.daily_search_limit:
        await _answer(update, context, chat_system(user_name=user.first_name), text)
        return

    await _typing(context, message.chat_id)
    results = []
    try:
        results = await web_search(settings, f"{query} أغنية")
    except Exception as exc:  # noqa: BLE001
        log.info("song search failed: %r", exc)

    # لو مفيش لينكات من منصات الأغاني، بندور جوه المنصتين الأهم
    if not _music_links(results):
        for domain in ("music.youtube.com", "open.spotify.com"):
            try:
                extra = await web_search(settings, f"site:{domain} {query}")
                results.extend(extra)
                if _music_links(results):
                    break
            except Exception as exc:  # noqa: BLE001
                log.info("song site search failed (%s): %r", domain, exc)

    bump(user.id, "searches")
    suffix = "لينكات:\n" + "\n".join(_platform_links(query, results))

    prompt = (
        f"الأغنية: {query}\n\n"
        f"نتايج البحث:\n{format_for_model(results)}\n\n"
        "اكتب سطرين عنها بس، من غير أي لينكات."
    )
    await _answer(update, context, song_system(), prompt, max_tokens=400,
                  suffix=suffix, remember=text)


async def _handle_search_chat(update: Update, context: ContextTypes.DEFAULT_TYPE,
                              text: str) -> None:
    settings = _settings(context)
    user = update.effective_user
    used = usage(user.id)
    if not settings.enable_search or used["searches"] >= settings.daily_search_limit:
        await _answer(update, context, chat_system(user_name=user.first_name), text)
        return

    await _typing(context, update.effective_message.chat_id)
    try:
        results = await web_search(settings, text)
    except Exception as exc:  # noqa: BLE001
        log.info("search skipped: %s", exc)
        await _answer(update, context, chat_system(user_name=user.first_name), text)
        return

    bump(user.id, "searches")
    prompt = (
        f"سؤال المستخدم: {text}\n\n"
        f"نتايج بحث حديثة من النت:\n{format_for_model(results)}\n\n"
        "جاوب من النتايج دي بالعامية المصرية، وقول لو النتايج مش كفاية."
    )
    await _answer(update, context, search_system(), prompt, max_tokens=700,
                  suffix=f"المصادر: {sources_line(results)}")


async def _handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE, url: str) -> None:
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user
    used = usage(user.id)
    if used["files"] >= settings.daily_file_limit:
        await _send(message, "خلصت حصتك من الملفات واللينكات النهاردة 📄")
        return

    await _typing(context, message.chat_id)
    try:
        page = await fetch_page(url)
    except MediaError as exc:
        await _send(message, f"معلش، مش قادر أفتح اللينك ده 🙏\n({exc})")
        return

    bump(user.id, "files")

    if page.pdf:
        if len(page.pdf) > settings.max_file_mb * 1024 * 1024:
            await _send(message, f"الملف اللي في اللينك كبير أوي (أكتر من {settings.max_file_mb} ميجا).")
            return
        await _answer(
            update, context, summary_system(),
            f"ده ملف PDF من لينك. لخّصهولي: {url}",
            attachments=[Attachment("application/pdf", page.pdf)],
            max_tokens=1400, remember=f"(لينك) {url}",
        )
        return

    await _answer(
        update, context, summary_system(),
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
        used = usage(user.id)
        if used["files"] >= settings.daily_file_limit:
            await _send(message, "خلصت حصتك من الملفات النهاردة 📄")
            return

        document = message.document
        if document is not None:
            size = document.file_size or 0
            if size > settings.max_file_mb * 1024 * 1024:
                await _send(message, f"الملف كبير أوي (أكتر من {settings.max_file_mb} ميجا). قلل حجمه وجرب تاني.")
                return
            mime = document.mime_type or guess_mime(document.file_name)
            if not is_supported_document(mime, document.file_name):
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

        bump(user.id, "files")
        caption = (message.caption or "").strip()

        if mime.startswith("image/"):
            wants_summary = any(h in caption for h in ("لخص", "تلخيص", "ملخص", "لخّص"))
            if wants_summary:
                system = summary_system()
                prompt = "لخّص اللي في الصورة دي بالعامية المصرية في نقاط قصيرة."
            else:
                system = explain_system()
                prompt = (
                    "دي صورة صفحة من كتاب أو مذكرة. اشرحها زي ما اتفقنا: "
                    "الصفحة عن إيه، وبعدين الشرح المبسط، ولو فيها مسألة حلها خطوة بخطوة."
                )
            if caption:
                prompt += f"\nالمستخدم كتب معاها: {caption}"
            await _answer(
                update, context, system, prompt,
                attachments=[Attachment(mime, data)],
                max_tokens=1500, remember="(صورة من كتاب)",
            )
            return

        prompt = (
            f"المستخدم باعتلك ملف اسمه: {name}\n"
            "لخّصهولي بالعامية المصرية، ولو فيه أرقام أو تواريخ مهمة اذكرها."
        )
        if caption:
            prompt += f"\nوكتب معاه: {caption}"
        await _answer(
            update, context, summary_system(), prompt,
            attachments=[Attachment(mime, data)],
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



# ------------------------------------------------------------------ ملاحظات

def add_note(user_id: int, text: str) -> int:
    with _lock:
        cur = _db().execute(
            "INSERT INTO notes(user_id, text, created_at) VALUES(?,?,?)",
            (user_id, text[:1000], now_iso()),
        )
        _db().commit()
        return int(cur.lastrowid)


def list_notes(user_id: int, limit: int = 30) -> list[sqlite3.Row]:
    return list(_db().execute(
        "SELECT * FROM notes WHERE user_id = ? ORDER BY id DESC LIMIT ?", (user_id, limit)
    ).fetchall())


def delete_note(user_id: int, note_id: int) -> bool:
    with _lock:
        cur = _db().execute("DELETE FROM notes WHERE id = ? AND user_id = ?", (note_id, user_id))
        _db().commit()
        return cur.rowcount > 0


def count_notes(user_id: int) -> int:
    row = _db().execute("SELECT count(*) AS n FROM notes WHERE user_id = ?", (user_id,)).fetchone()
    return int(row["n"] if row else 0)


async def cmd_note(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if not await _gate(update, context):
        return
    text = " ".join(context.args or []).strip()
    if not text:
        await _send(message, "اكتب الملاحظة بعد الأمر، مثال:\n/note فكرة فيديو عن تنظيم الوقت")
        return
    if count_notes(user.id) >= 200:
        await _send(message, "عندك ٢٠٠ ملاحظة، امسح شوية الأول (/notes) 🙏")
        return
    note_id = add_note(user.id, text)
    bump(user.id, "msgs")
    await _send(message, f"سجلتها ✅ (#{note_id})\n/notes بيوريك كل ملاحظاتك.")


async def cmd_notes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    rows = list_notes(user.id)
    if not rows:
        await _send(message, "مفيش ملاحظات لسه.\nاكتب: /note أي حاجة عايز تحفظها")
        return
    lines = ["ملاحظاتك:"]
    for row in rows:
        lines.append(f"#{row['id']} — {row['text']}")
    lines.append("\nلمسح واحدة: /delnote رقمها")
    body = "\n".join(lines)
    if len(body) > 3800:
        body = body[:3800] + "\n… (في ملاحظات كتير، امسح القديم)"
    await _send(message, body)


async def cmd_delnote(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    args = context.args or []
    if not args or not args[0].lstrip("#").isdigit():
        await _send(message, "اكتب رقم الملاحظة، مثال: /delnote 3")
        return
    if delete_note(user.id, int(args[0].lstrip("#"))):
        await _send(message, "مسحتها ✅")
    else:
        await _send(message, "مفيش ملاحظة بالرقم ده عندك. /notes بيوريك اللي موجود.")



# ======================================================================
# حماية الجروبات
# ======================================================================

LINK_PATTERNS = (
    "http://", "https://", "t.me/", "telegram.me/", "wa.me/", "whatsapp.com/",
    "www.", ".com/", ".net/", ".org/", ".link/", ".xyz/", ".info/",
)

ADMIN_STATUSES = ("administrator", "creator", "owner")


def group_protected(chat_id: int) -> dict | None:
    row = _db().execute(
        "SELECT * FROM group_settings WHERE chat_id = ? AND protected = 1", (chat_id,)
    ).fetchone()
    return dict(row) if row else None


def set_group_protected(chat_id: int, on: bool) -> None:
    with _lock:
        _db().execute(
            "INSERT INTO group_settings(chat_id, protected, updated_at) VALUES(?,?,?) "
            "ON CONFLICT(chat_id) DO UPDATE SET protected=excluded.protected, updated_at=excluded.updated_at",
            (chat_id, 1 if on else 0, now_iso()),
        )
        _db().commit()


def add_group_word(chat_id: int, word: str) -> None:
    with _lock:
        _db().execute(
            "INSERT OR IGNORE INTO group_words(chat_id, word) VALUES(?,?)",
            (chat_id, word.strip().lower()[:60]),
        )
        _db().commit()


def del_group_word(chat_id: int, word: str) -> bool:
    with _lock:
        cur = _db().execute(
            "DELETE FROM group_words WHERE chat_id = ? AND word = ?",
            (chat_id, word.strip().lower()[:60]),
        )
        _db().commit()
        return cur.rowcount > 0


def group_words(chat_id: int) -> list[str]:
    rows = _db().execute(
        "SELECT word FROM group_words WHERE chat_id = ? ORDER BY word", (chat_id,)
    ).fetchall()
    return [r["word"] for r in rows]


def add_strike(chat_id: int, user_id: int) -> int:
    with _lock:
        db = _db()
        db.execute(
            "INSERT INTO group_strikes(chat_id, user_id, strikes, last_ts) VALUES(?,?,1,?) "
            "ON CONFLICT(chat_id, user_id) DO UPDATE SET strikes = strikes + 1, last_ts = excluded.last_ts",
            (chat_id, user_id, now_iso()),
        )
        row = db.execute(
            "SELECT strikes FROM group_strikes WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        db.commit()
    return int(row["strikes"] if row else 1)


def reset_strikes(chat_id: int, user_id: int) -> None:
    with _lock:
        _db().execute(
            "DELETE FROM group_strikes WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
        )
        _db().commit()


def strikes_of(chat_id: int, user_id: int) -> int:
    row = _db().execute(
        "SELECT strikes FROM group_strikes WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
    ).fetchone()
    return int(row["strikes"] if row else 0)


async def is_chat_admin(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> bool:
    try:
        member = await context.bot.get_chat_member(chat_id, user_id)
    except TelegramError as exc:
        log.warning("get_chat_member failed: %s", exc)
        return False
    status = getattr(member, "status", "")
    return str(status).lower().split(".")[-1] in ADMIN_STATUSES


def _violation(message, words: list[str]) -> str | None:
    """بيرجع سبب المخالفة أو None."""
    text = ((message.text or "") + " " + (message.caption or "")).lower()
    if not text.strip():
        return None
    for pattern in LINK_PATTERNS:
        if pattern in text:
            return "لينك"
    for word in words:
        if word and word in text:
            return f"كلمة ممنوعة ({word})"
    entities = (message.entities or []) + (message.caption_entities or [])
    for entity in entities:
        kind = str(getattr(entity, "type", ""))
        if kind.endswith("url") or kind.endswith("text_link"):
            return "لينك"
    return None


_FLOOD: dict[tuple[int, int], list[float]] = {}


def _flooding(chat_id: int, user_id: int, window: float = 8.0, limit: int = 6) -> bool:
    now = time.monotonic()
    key = (chat_id, user_id)
    stamps = [t for t in _FLOOD.get(key, []) if now - t < window]
    stamps.append(now)
    _FLOOD[key] = stamps[-10:]
    return len(stamps) >= limit


async def on_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """أول هاندلر في الجروبات: يشيل اللينكات والسبام ويحاسب اللي بيخرب."""
    from telegram.ext import ApplicationHandlerStop

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if message is None or chat is None or user is None:
        return
    if user.is_bot:
        return

    settings = group_protected(chat.id)
    if not settings:
        return
    if await is_chat_admin(context, chat.id, user.id):
        return

    words = group_words(chat.id)
    reason = _violation(message, words)
    if reason is None and _flooding(chat.id, user.id):
        reason = "سبام"
    if reason is None:
        return

    try:
        await message.delete()
    except TelegramError as exc:
        log.warning("group delete failed (البوت أدمن؟): %s", exc)

    strikes = add_strike(chat.id, user.id)
    name = user.first_name or "صاحبنا"
    try:
        if strikes >= 5:
            await context.bot.ban_chat_member(chat.id, user.id)
            await context.bot.send_message(chat.id, f"اتطرد {name} بعد ٥ مخالفات 🚫")
        elif strikes >= 3:
            from telegram import ChatPermissions
            until = int(time.time()) + 3600
            await context.bot.restrict_chat_member(
                chat.id, user.id,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=until,
            )
            await context.bot.send_message(
                chat.id, f"اتكتم {name} ساعة — المخالفة رقم {strikes} ({reason})."
            )
        else:
            await context.bot.send_message(
                chat.id,
                f"ممنوع {reason} هنا يا {name} 🙏 (مخالفة {strikes} من ٣)",
            )
    except TelegramError as exc:
        log.warning("group action failed: %s", exc)

    raise ApplicationHandlerStop


async def cmd_protect(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if chat.type not in ("group", "supergroup"):
        await _send(message, "الأمر ده للجروبات بس.")
        return
    if not await is_chat_admin(context, chat.id, user.id):
        await _send(message, "الأمر ده لأدمن الجروب بس 🔒")
        return
    set_group_protected(chat.id, True)
    await _send(
        message,
        "الحماية شغالة ✅\n"
        "هشيل أي لينك أو كلمة ممنوعة، وأي حد يخالف ٣ مرات يتكتم ساعة، و٥ مرات يتطرد.\n"
        "لازم أكون أدمن هنا عشان أقدر أمسح الرسايل.\n"
        "كلمات ممنوعة: /block كلمة — تشوفهم: /blocked — توقف: /unprotect",
    )


async def cmd_unprotect(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if chat.type not in ("group", "supergroup"):
        await _send(message, "الأمر ده للجروبات بس.")
        return
    if not await is_chat_admin(context, chat.id, user.id):
        await _send(message, "الأمر ده لأدمن الجروب بس 🔒")
        return
    set_group_protected(chat.id, False)
    await _send(message, "قفلت الحماية. لو عايز ترجعها: /protect")


async def cmd_block(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if chat.type not in ("group", "supergroup"):
        await _send(message, "الأمر ده للجروبات بس.")
        return
    if not await is_chat_admin(context, chat.id, user.id):
        await _send(message, "الأمر ده لأدمن الجروب بس 🔒")
        return
    word = " ".join(context.args or []).strip()
    if not word:
        await _send(message, "اكتب الكلمة بعد الأمر، مثال: /block قرض")
        return
    add_group_word(chat.id, word)
    await _send(message, f"ضفت «{word}» للكلمات الممنوعة ✅")


async def cmd_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if chat.type not in ("group", "supergroup"):
        await _send(message, "الأمر ده للجروبات بس.")
        return
    if not await is_chat_admin(context, chat.id, user.id):
        await _send(message, "الأمر ده لأدمن الجروب بس 🔒")
        return
    word = " ".join(context.args or []).strip()
    if not word:
        await _send(message, "اكتب الكلمة بعد الأمر، مثال: /unblock قرض")
        return
    if del_group_word(chat.id, word):
        await _send(message, f"شلت «{word}» من القائمة ✅")
    else:
        await _send(message, "الكلمة دي مش في القائمة. /blocked بيوريك اللي موجود.")


async def cmd_blocked(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if chat.type not in ("group", "supergroup"):
        await _send(message, "الأمر ده للجروبات بس.")
        return
    if not await is_chat_admin(context, chat.id, user.id):
        await _send(message, "الأمر ده لأدمن الجروب بس 🔒")
        return
    words = group_words(chat.id)
    state = "شغالة ✅" if group_protected(chat.id) else "مقفولة ❌"
    if not words:
        await _send(message, f"الحماية {state}.\nمفيش كلمات ممنوعة لسه — ضيف بـ/block كلمة")
        return
    await _send(message, f"الحماية {state}.\nالكلمات الممنوعة:\n• " + "\n• ".join(words))


async def cmd_forgive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if chat.type not in ("group", "supergroup"):
        await _send(message, "الأمر ده للجروبات بس.")
        return
    if not await is_chat_admin(context, chat.id, user.id):
        await _send(message, "الأمر ده لأدمن الجروب بس 🔒")
        return
    target = message.reply_to_message
    if target is None or target.from_user is None:
        await _send(message, "ردّ على رسالة الشخص وهو هيتصفح.")
        return
    reset_strikes(chat.id, target.from_user.id)
    await _send(message, f"مسحت مخالفات {target.from_user.first_name} ✅")


# ======================================================================
# النشر في قناة
# ======================================================================

async def cmd_post(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if user is None or message is None:
        return

    args = list(context.args or [])
    target: int | str = chat.id
    if args and (args[0].startswith("@") or args[0].lstrip("-").isdigit()):
        raw = args.pop(0)
        target = raw if raw.startswith("@") else int(raw)

    text = " ".join(args).strip()
    source = message.reply_to_message
    if not text and source is not None:
        text = (source.text or source.caption or "").strip()
    if not text and source is None:
        await _send(message, "اكتب البوست بعد الأمر، مثال:\n/post @قناتي بوست جديد النهاردة")
        return

    if not await is_chat_admin(context, target, user.id):
        await _send(message, "مش مسموحلك تنشر هناك — لازم تكون أدمن في القناة 🔒")
        return
    bot_id = context.bot.id
    if not await is_chat_admin(context, target, bot_id):
        await _send(message, "أنا نفسي مش أدمن في القناة دي، فمش قادر أنشر. ضيفني أدمن الأول 🙏")
        return

    try:
        if source is not None and (source.photo or source.video or source.document):
            await context.bot.copy_message(
                chat_id=target,
                from_chat_id=source.chat_id,
                message_id=source.message_id,
                caption=text[:1000],
            )
        else:
            await context.bot.send_message(target, text[:4000])
    except TelegramError as exc:
        log.warning("post failed: %s", exc)
        await _send(message, f"مقدرتش أنشر: {exc}")
        return

    await _send(message, "اتنشر ✅")



# ------------------------------------------------------------------ أزرار الشات

BTN_VOICE = "🎤 فويس نوت"
BTN_PHOTO = "📸 صورة من كتاب"
BTN_REMIND = "⏰ فكرني"
BTN_CV = "📄 سيرة ذاتية"
BTN_ASK = "🔍 اسألني أي حاجة"
BTN_SONG = "🎵 أغنية"
BTN_GROUP = "🛡️ حماية جروب"
BTN_SETTINGS = "⚙️ الإعدادات"

KEYBOARD_ROWS = (
    (BTN_VOICE, BTN_PHOTO),
    (BTN_REMIND, BTN_CV),
    (BTN_ASK, BTN_SONG),
    (BTN_GROUP, BTN_SETTINGS),
)

BTN_HINTS = {
    BTN_VOICE: (
        "🎤 ابعتلي فويس نوت وأنا أعمل ٣ حاجات: أكتب اللي قلته، ألخصه في ٣ سطور، "
        "وأقولك إيه المطلوب منك. ابعت التسجيل دلوقتي 👇"
    ),
    BTN_PHOTO: (
        "📸 صوّر صفحة من كتاب أو مذكرة وابعتها، وأنا أشرحها بالعامية "
        "وأحل أي مسألة فيها خطوة بخطوة."
    ),
    BTN_REMIND: (
        "⏰ اكتب التذكير كده:\n"
        "فكرني بكرة ٥ أكلم محمد\n"
        "فكرني بعد ساعة\n"
        "فكرني الجمعة الصبح ٩ رياضة\n\n"
        "/reminders بيوريك تذكيراتك، و/unremind رقم بيلغي واحد."
    ),
    BTN_CV: "📄 تمام، هنسألك ٦ أسئلة قصيرة وبعدها أعملك سيرة ذاتية PDF. جاهز؟ اكتب /cv",
    BTN_ASK: "🔍 اكتب سؤالك أو أي حاجة في دماغك وأنا أرد عليك. وممكن تبعت ملف أو لينك كمان.",
    BTN_SONG: "🎵 اكتب اسم الأغنية والمطرب وأنا أدور عليها وأديك لينكات المنصات (يوتيوب، سبوتيفاي، أبل، ساوند كلاود، أنغامي).",
    BTN_GROUP: (
        "🛡️ أوامر حماية الجروب (للأدمن بس):\n"
        "/protect — تشغّل الحماية\n"
        "/unprotect — توقفها\n"
        "/block كلمة — تضيف كلمة ممنوعة\n"
        "/blocked — تشوف القائمة\n"
        "/forgive — تمسح مخالفات واحد (بالرد على رسالته)\n\n"
        "ضيفني أدمن في الجروب الأول عشان أقدر أمسح الرسايل."
    ),
}


def main_keyboard():
    from telegram import KeyboardButton, ReplyKeyboardMarkup

    rows = [[KeyboardButton(text) for text in row] for row in KEYBOARD_ROWS]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


async def _send_settings_hint(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings = _settings(context)
    user = update.effective_user
    used = usage(user.id)
    await _send(
        update.effective_message,
        "⚙️ حسابك عندي:\n"
        f"• رسايل النهاردة: {used['msgs']} من {settings.daily_msg_limit}\n"
        f"• ملفات النهاردة: {used['files']} من {settings.daily_file_limit}\n"
        f"• تذكيرات مفتوحة: {count_pending_reminders(user.id)} من ٢٠\n"
        f"• ملاحظات: {count_notes(user.id)}\n\n"
        "الأوامر: /help كل حاجة، /reset يمسح ذاكرة المحادثة، /privacy رسايلك بتروح فين.",
    )


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """أزرار الكيبورد تحت الشات — كل زرار بيقول للمستخدم يعمل إيه."""
    from telegram.ext import ApplicationHandlerStop

    message = update.effective_message
    text = (message.text or "").strip()
    user = update.effective_user

    if text == BTN_CV:
        await cmd_cv(update, context)
        raise ApplicationHandlerStop
    if text == BTN_SETTINGS:
        if not await _gate(update, context):
            raise ApplicationHandlerStop
        await _send_settings_hint(update, context)
        raise ApplicationHandlerStop
    if text in BTN_HINTS:
        if not await _gate(update, context):
            raise ApplicationHandlerStop
        await _send(message, BTN_HINTS[text])
        raise ApplicationHandlerStop


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """فويس نوت → نص مكتوب + ملخص ٣ سطور + المطلوب."""
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user
    voice = message.voice or message.audio or message.video_note
    if voice is None or user is None:
        return

    if not await _gate(update, context):
        return

    size = getattr(voice, "file_size", 0) or 0
    duration = getattr(voice, "duration", 0) or 0
    if duration > settings.max_voice_seconds:
        await _send(
            message,
            f"التسجيل طويل أوي ({duration // 60} دقيقة). خليه لحد "
            f"{settings.max_voice_seconds // 60} دقيقة أو قسّمه جزئين وأبعتهم 🙏",
        )
        return
    if size > settings.max_file_mb * 1024 * 1024:
        await _send(message, f"التسجيل كبير أوي (أكتر من {settings.max_file_mb} ميجا). جرب تسجيل أقصر 🙏")
        return

    async with _user_lock(user.id):
        await _typing(context, message.chat_id)
        try:
            tg_file = await context.bot.get_file(voice.file_id)
            data = bytes(await tg_file.download_as_bytearray())
        except TelegramError as exc:
            log.warning("voice download failed: %s", exc)
            await _send(message, "مش قادر أنزّل التسجيل. جرب تبعته تاني 🙏")
            return

        mime = getattr(voice, "mime_type", None) or "audio/ogg"
        caption = (message.caption or "").strip()
        prompt = "ده تسجيل صوتي من المستخدم. اعملي النص والخلاصة والمطلوب زي ما اتفقنا."
        if caption:
            prompt += f"\nوكتب معاه: {caption}"

        await _answer(
            update, context, voice_system(), prompt,
            attachments=[Attachment(mime, data)],
            max_tokens=1500, remember="(رسالة صوتية)",
        )


# -------------------------------------------------------------------- الفيديو

# ======================================================================
# التذكيرات
# ======================================================================

REMIND_HINTS = ("فكرني", "فكّرني", "فكرنى", "ذكرني", "ذكرنى", "فكرنى", "remind me", "remind")
REMIND_SYSTEM = """انت بتفهم أوامر التذكير بالعامية المصرية.
هتاخد الوقت الحالي بتوقيت القاهرة ورسالة المستخدم، وترجّع JSON بس:
{"due": "YYYY-MM-DDTHH:MM:SS", "text": "نص التذكير"}
قواعد:
- الوقت بتوقيت القاهرة (Africa/Cairo) ومن غير أي حرف زيادة في التاريخ.
- "بكرة" = اليوم اللي بعد النهاردة. "النهاردة" = نفس اليوم.
- "الساعة ٥" من غير صباح/مساء: لو الوقت الحالي قبل ٥ الفجر خليها ٥ العصر، ولو الوقت الحالي بعد ٥ الفجر وقبل ٥ العصر خليها ٥ العصر، ولو بعد ٥ العصر خليها ٥ بكرة الصبح.
- "بعد ساعة" / "بعد نص ساعة" / "بعد ٢٠ دقيقة" = من دلوقتي.
- "text" يبقى الحاجة اللي المفروض تفكّره بيها، قصيرة، من غير كلمة «فكرني» ولا الوقت.
- لو مفيش وقت مفهوم خالص رد: {"due": null, "text": null}
- ردك JSON بس، مفيش أي كلام قبله أو بعده."""


def add_reminder(user_id: int, text: str, due_epoch: int) -> int:
    with _lock:
        cur = _db().execute(
            "INSERT INTO reminders(user_id, text, due_epoch, sent, created_at) VALUES(?,?,?,0,?)",
            (user_id, text, due_epoch, now_iso()),
        )
        _db().commit()
        return int(cur.lastrowid)


def pending_reminders(user_id: int, limit: int = 10) -> list[sqlite3.Row]:
    return list(_db().execute(
        "SELECT * FROM reminders WHERE user_id = ? AND sent = 0 ORDER BY due_epoch LIMIT ?",
        (user_id, limit),
    ).fetchall())


def count_pending_reminders(user_id: int) -> int:
    row = _db().execute(
        "SELECT count(*) AS n FROM reminders WHERE user_id = ? AND sent = 0", (user_id,)
    ).fetchone()
    return int(row["n"] if row else 0)


def due_reminders(now_epoch: int, limit: int = 20) -> list[sqlite3.Row]:
    return list(_db().execute(
        "SELECT * FROM reminders WHERE sent = 0 AND due_epoch <= ? ORDER BY due_epoch LIMIT ?",
        (now_epoch, limit),
    ).fetchall())


def mark_reminder_sent(reminder_id: int) -> None:
    with _lock:
        _db().execute("UPDATE reminders SET sent = 1 WHERE id = ?", (reminder_id,))
        _db().commit()


def cancel_reminder(user_id: int, reminder_id: int) -> bool:
    with _lock:
        cur = _db().execute(
            "UPDATE reminders SET sent = 1 WHERE id = ? AND user_id = ? AND sent = 0",
            (reminder_id, user_id),
        )
        _db().commit()
        return cur.rowcount > 0


AR_DAYS = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
AR_MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
             "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر")


def human_when(dt: datetime) -> str:
    """«بكرة الساعة ٥ العصر» أو «الجمعة ١٩ ديسمبر الساعة ٩ الصبح»."""
    dt = dt.astimezone(CAIRO)
    now = datetime.now(CAIRO)
    days = (dt.date() - now.date()).days
    hour = dt.hour
    if hour < 12:
        part = "الصبح" if hour < 9 else "قبل الضهر"
    elif hour < 16:
        part = "الضهر"
    elif hour < 19:
        part = "العصر"
    else:
        part = "بالليل"
    hour12 = hour % 12 or 12
    clock = f"{hour12}:{dt.minute:02d} {part}" if dt.minute else f"{hour12} {part}"
    if days == 0:
        day = "النهاردة"
    elif days == 1:
        day = "بكرة"
    elif days == 2:
        day = "بعد بكرة"
    else:
        day = f"{AR_DAYS[dt.weekday()]} {dt.day} {AR_MONTHS[dt.month - 1]}"
    return f"{day} الساعة {clock}"


DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

WEEKDAYS = {
    "الاثنين": 0, "الاتنين": 0, "الثلاثاء": 1, "التلات": 1, "الثلاث": 1,
    "الأربعاء": 2, "الاربع": 2, "الخميس": 3, "الجمعة": 4, "الجمعه": 4,
    "السبت": 5, "الأحد": 6, "الاحد": 6,
}

AM_HINTS = ("صبح", "فجر", "صباح", "صباحا", "صباحًا", "ص")
PM_HINTS = ("ليل", "عصر", "ضهر", "ظهر", "مساء", "مساءً", "م")
HINT_WORDS = r"(?:ص|م|صبح|صباح|صباحا|صباحًا|ليل|مساء|مساءً|عصر|ضهر|ظهر|فجر)"


def _clean_note(text: str) -> str:
    note = re.sub(r"^(يا\s+)?(سند[،,]?\s*)?", "", text)
    note = re.sub(r"^(فكرني|فكّرني|فكرنى|ذكرني|ذكرنى|remind me|remind)\s*", "", note, flags=re.I)
    note = re.sub(r"^(الساعة|الساعه|الساعه|الساعة)\s*", "", note)
    note = re.sub(r"\b" + HINT_WORDS + r"\b", " ", note)
    note = re.sub(r"\s+", " ", note).strip(" .،,-:؛")
    return note[:200] if len(note) >= 2 else "تذكير"


def _parse_reminder_local(text: str) -> tuple[int, str] | None:
    """محلل بسيط من غير موديل — للأشكال الشائعة زي «بكرة ٥» و«بعد ساعة»."""
    body = (text or "").translate(DIGITS)
    # نوحّد كلمات الوقت عشان الشكلين «الصبح ٩» و«٩ الصبح» يتقروا زي بعض
    body = re.sub(r"بالصبح|الصبح|صباحًا|صباحا", " صبح ", body)
    body = re.sub(r"بالليل|الليل", " ليل ", body)
    body = re.sub(r"بالعصر|العصر", " عصر ", body)
    body = re.sub(r"بالضهر|بالظهر|الضهر|الظهر", " ضهر ", body)
    body = re.sub(r"بالفجر|الفجر", " فجر ", body)
    now = datetime.now(CAIRO)
    leftover = body
    target: datetime | None = None

    # --- بعد قد إيه؟ (وقت نسبي)
    offsets = (
        (r"بعد\s+ربع\s*(?:ساعة|ساعه)", 15),
        (r"بعد\s+(?:نص|نصف)\s*(?:ساعة|ساعه)", 30),
        (r"بعد\s+ساعتين", 120),
        (r"بعد\s+(?:ساعة|ساعه)(?!\s*\d)", 60),
    )
    for pattern, minutes in offsets:
        m = re.search(pattern, leftover)
        if m:
            target = now + timedelta(minutes=minutes)
            leftover = leftover.replace(m.group(0), " ")
            break
    if target is None:
        m = re.search(r"بعد\s+(\d{1,3})\s*(?:دقيقة|دقيقه|دقايق|دقائق|دق)\b", leftover)
        if m:
            target = now + timedelta(minutes=int(m.group(1)))
            leftover = leftover.replace(m.group(0), " ")
    if target is None:
        m = re.search(r"بعد\s+(\d{1,2})\s*(?:ساعة|ساعه|ساعات)\b", leftover)
        if m:
            target = now + timedelta(hours=int(m.group(1)))
            leftover = leftover.replace(m.group(0), " ")

    # --- أنهي يوم؟
    day_shift: int | None = None
    weekday: int | None = None
    for word, shift in (("بعد بكرة", 2), ("بعد بكره", 2), ("بكرة", 1), ("بكره", 1),
                        ("غدا", 1), ("غدًا", 1), ("النهاردة", 0), ("النهارده", 0), ("اليوم", 0)):
        if word in leftover:
            day_shift = shift
            leftover = leftover.replace(word, " ")
            break
    if day_shift is None:
        for word, index in WEEKDAYS.items():
            if word in leftover:
                weekday = index
                leftover = leftover.replace(word, " ")
                break

    # --- الساعة كام؟
    hour: int | None = None
    minute = 0
    m = re.search(r"(?:الساعة|الساعه|ساعة)\s*(\d{1,2})(?::(\d{2}))?", leftover)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        leftover = leftover.replace(m.group(0), " ")
    if hour is None:
        m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*" + HINT_WORDS + r"\b", leftover)
        if m:
            hour, minute = int(m.group(1)), int(m.group(2) or 0)
            marker = m.group(0)
            if any(h in marker for h in PM_HINTS) and hour < 12:
                hour += 12
            if "ص" in marker and hour == 12:
                hour = 0
            leftover = leftover.replace(m.group(0), " ")
    if hour is None:
        m = re.search(r"\b" + HINT_WORDS + r"\s*(\d{1,2})(?::(\d{2}))?\b", leftover)
        if m:
            hour, minute = int(m.group(2)), int(m.group(3) or 0)
            if m.group(1) in PM_HINTS and hour < 12:
                hour += 12
            leftover = leftover.replace(m.group(0), " ")
    if hour is None:
        m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\b", leftover)
        if m and 0 < int(m.group(1)) <= 12:
            hour, minute = int(m.group(1)), int(m.group(2) or 0)
            if 1 <= hour <= 11:
                hour += 12  # «بكرة ٥» = ٥ العصر
            leftover = leftover.replace(m.group(0), " ")

    # --- نجمّع اليوم والوقت
    if target is None:
        if hour is None:
            if day_shift is not None:
                target = now + timedelta(days=day_shift)
            elif weekday is not None:
                ahead = (weekday - now.weekday()) % 7 or 7
                target = now + timedelta(days=ahead)
            else:
                return None
        else:
            day = now.date()
            if day_shift:
                day = (now + timedelta(days=day_shift)).date()
            elif weekday is not None:
                ahead = (weekday - now.weekday()) % 7
                day = (now + timedelta(days=ahead)).date()
            candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=CAIRO)
            if candidate <= now:
                candidate += timedelta(days=1)
            target = candidate

    return int(target.timestamp()), _clean_note(leftover)


async def parse_reminder(settings: Settings, text: str) -> tuple[int, str] | None:
    """يفهم التذكير بالموديل، ولو الموديل وقع يرجع للمحلل البسيط."""
    now = datetime.now(CAIRO)
    prompt = (
        f"الوقت الحالي: {now.strftime('%Y-%m-%d %H:%M')} (توقيت القاهرة، "
        f"{AR_DAYS[now.weekday()]})\nرسالة المستخدم: {text}"
    )
    try:
        reply = await chat(settings, REMIND_SYSTEM, [], prompt, max_tokens=200)
        data = _extract_json(reply.text)
        due = data.get("due")
        note = (data.get("text") or "").strip()
        if due and note:
            when = datetime.fromisoformat(str(due).replace("Z", "")).replace(tzinfo=CAIRO)
            epoch = int(when.timestamp())
            if time.time() < epoch <= time.time() + 60 * 60 * 24 * 365:
                return epoch, note[:200]
    except (LLMError, ValueError, KeyError) as exc:
        log.warning("reminder parse failed: %s", exc)
    return _parse_reminder_local(text)


def _wants_reminder(text: str) -> bool:
    low = (text or "").lower().strip()
    if not low or len(low) > 300:
        return False
    return any(hint in low for hint in REMIND_HINTS)


async def _handle_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user

    if count_pending_reminders(user.id) >= 20:
        await _send(message, "عندك ٢٠ تذكير مفتوح. خلّص واحد منهم الأول (/reminders) 🙏")
        return

    await _typing(context, message.chat_id)
    parsed = await parse_reminder(settings, text)
    if parsed is None:
        await _send(
            message,
            "مش فاهم امتى أفكرك 😅 اكتبها كده:\n"
            "فكرني بكرة ٥\nفكرني بعد ساعة\nفكرني الجمعة الصبح ٩ أكلم محمد",
        )
        return

    epoch, note = parsed
    reminder_id = add_reminder(user.id, note, epoch)
    when = datetime.fromtimestamp(epoch, CAIRO)
    add_message(user.id, "user", text)
    add_message(user.id, "model", f"(اتسجل تذكير #{reminder_id}: {note} — {when.isoformat()})")
    bump(user.id, "msgs")
    bump_global_calls(1)
    await _send(
        message,
        f"تمام ✅ هفكرك: {note}\n{human_when(when)}\n\n"
        f"لو عايز تلغي التذكير اكتب /unremind {reminder_id}",
    )


async def cmd_remind(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not await _gate(update, context):
        return
    text = " ".join(context.args or []).strip()
    if not text:
        await _send(message, "اكتب التذكير بعد الأمر، مثال:\n/remind بكرة ٥ أكلم محمد")
        return
    await _handle_reminder(update, context, f"فكرني {text}")


async def cmd_reminders(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    rows = pending_reminders(user.id, 20)
    if not rows:
        await _send(message, "مفيش تذكيرات مفتوحة عندك.\nاكتب: فكرني بكرة ٥ أكلم محمد")
        return
    lines = ["تذكيراتك الجاية:"]
    for row in rows:
        when = datetime.fromtimestamp(int(row["due_epoch"]), CAIRO)
        lines.append(f"#{row['id']} — {human_when(when)}: {row['text']}")
    lines.append("\nلإلغاء واحد: /unremind رقمه")
    await _send(message, "\n".join(lines))


async def cmd_unremind(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    args = context.args or []
    if not args or not args[0].lstrip("#").isdigit():
        await _send(message, "اكتب رقم التذكير، مثال: /unremind 3\n(/reminders بيوريك الأرقام)")
        return
    if cancel_reminder(user.id, int(args[0].lstrip("#"))):
        await _send(message, "تمام، شلت التذكير ده ✅")
    else:
        await _send(message, "مفيش تذكير بالرقم ده عندك. /reminders بيوريك اللي موجود.")


async def reminder_loop(app: Application) -> None:
    """كل ٢٠ ثانية يشوف التذكيرات اللي وقتها جه ويبعتها."""
    await asyncio.sleep(8)
    while True:
        try:
            for row in due_reminders(int(time.time())):
                when = datetime.fromtimestamp(int(row["due_epoch"]), CAIRO)
                late = int(time.time()) - int(row["due_epoch"])
                body = f"⏰ تذكير: {row['text']}"
                if late > 15 * 60:
                    body += f"\n(كان المفروض أفكرك {human_when(when)} — الخدمة كانت نايمة، آسف على التأخير)"
                try:
                    await app.bot.send_message(int(row["user_id"]), body)
                except TelegramError as exc:
                    log.warning("reminder %s send failed: %s", row["id"], exc)
                mark_reminder_sent(int(row["id"]))
                log.info("reminder %s sent to %s", row["id"], row["user_id"])
        except Exception as exc:  # noqa: BLE001
            log.exception("reminder loop error: %s", exc)
        await asyncio.sleep(20)


# ======================================================================
# السيرة الذاتية
# ======================================================================

CV_QUESTIONS: tuple[tuple[str, str], ...] = (
    ("name", "١) اكتبلي اسمك بالكامل زي ما تحب يظهر في السيرة الذاتية."),
    ("job", "٢) بتشتغل إيه دلوقتي أو آخر شغلانة عملتها؟ ولو عندك سنين خبرة اكتبها."),
    ("edu", "٣) التعليم: المدرسة أو الجامعة، الكلية أو التخصص، وسنة التخرج."),
    ("skills", "٤) المهارات: اكتب اللي بتعرفه كله في سطر واحد، افصل بينهم بفاصلة."),
    ("langs", "٥) اللغات: اكتب اللغات اللي بتتكلمها ومستوى كل واحدة (مبتدئ / كويس / ممتاز)."),
    ("project", "٦) حاجة عملتها وبتفتخر بيها — مشروع أو إنجاز أو شغل تطوعي. لو مفيش اكتب «مفيش»."),
)

CV_BUILD_SYSTEM = """انت كاتب سير ذاتية محترف بتكتب بالعربي الفصيح البسيط.
هتاخد بيانات شخص في JSON وتطلع سيرة ذاتية منسقة.
ردّك لازم يبقى JSON بس، بالشكل ده بالحرف:
{"name": "الاسم", "headline": "جملة واحدة تعريفية بالشغل أو الهدف المهني", "sections": [{"title": "الخبرة", "items": ["سطر", "سطر"]}, {"title": "التعليم", "items": ["سطر"]}, {"title": "المهارات", "items": ["سطر"]}, {"title": "اللغات", "items": ["سطر"]}, {"title": "مشروع", "items": ["سطر"]}]}
قواعد:
- استخدم البيانات اللي اتقالت بس. ممنوع تخترع شغل أو شهادة أو رقم.
- لو حاجة ناقصة، سيبها برّه خالص.
- كل عنصر قصير (سطر واحد) ومكتوب بصيغة مهنية.
- رتّب الأقسام: الخبرة، التعليم، المهارات، اللغات، مشروع (اللي موجود بس).
- من غير أي كلام قبل أو بعد الـJSON."""


def cv_get(user_id: int) -> dict | None:
    row = _db().execute("SELECT step, data FROM cv_sessions WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    try:
        data = json.loads(row["data"] or "{}")
    except json.JSONDecodeError:
        data = {}
    return {"step": int(row["step"]), "data": data}


def cv_save(user_id: int, step: int, data: dict) -> None:
    with _lock:
        _db().execute(
            "INSERT INTO cv_sessions(user_id, step, data, updated_at) VALUES(?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET step=excluded.step, data=excluded.data, updated_at=excluded.updated_at",
            (user_id, step, json.dumps(data, ensure_ascii=False), now_iso()),
        )
        _db().commit()


def cv_clear(user_id: int) -> None:
    with _lock:
        _db().execute("DELETE FROM cv_sessions WHERE user_id = ?", (user_id,))
        _db().commit()


async def cv_content(settings: Settings, data: dict) -> dict:
    reply = await chat(
        settings, CV_BUILD_SYSTEM, [],
        "بيانات الشخص:\n" + json.dumps(data, ensure_ascii=False, indent=2),
        max_tokens=1200,
    )
    parsed = _extract_json(reply.text)
    name = str(parsed.get("name") or data.get("name") or "").strip()
    sections = []
    for sec in parsed.get("sections") or []:
        title = str(sec.get("title") or "").strip()
        items = [str(i).strip() for i in (sec.get("items") or []) if str(i).strip()]
        if title and items:
            sections.append({"title": title, "items": items})
    if not name or not sections:
        raise LLMError("السيرة مش كاملة")
    return {"name": name, "headline": str(parsed.get("headline") or "").strip(), "sections": sections}


def fallback_cv(data: dict) -> dict:
    """لو الموديل وقع: نبني السيرة من إجابات المستخدم زي ما هي."""
    sections = []
    pairs = (
        ("الخبرة", "job"),
        ("التعليم", "edu"),
        ("المهارات", "skills"),
        ("اللغات", "langs"),
        ("مشروع", "project"),
    )
    for title, key in pairs:
        value = (data.get(key) or "").strip()
        if value and value not in ("مفيش", "لا", "-"):
            sections.append({"title": title, "items": [value]})
    return {
        "name": (data.get("name") or "سيرة ذاتية").strip(),
        "headline": "",
        "sections": sections or [{"title": "بيانات", "items": ["لسه محتاج نكمل البيانات"]}],
    }


def cv_text(cv: dict) -> str:
    lines = [cv.get("name", ""), cv.get("headline", ""), ""]
    for sec in cv.get("sections") or []:
        lines.append(sec["title"])
        for item in sec["items"]:
            lines.append(f"• {item}")
        lines.append("")
    return "\n".join(lines).strip()


def _pdf_wrap(text: str, font_name: str, size: float, max_width: float) -> list[str]:
    """يرتب العربي مرة واحدة للفقرة كلها وبعدين يقسمها سطور — عشان الكلمات
    اللاتينية (HTML مثلاً) متتقلبش لما السطر يتقسم."""
    from reportlab.pdfbase import pdfmetrics

    shaped = _shape(str(text))
    words = shaped.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if pdfmetrics.stringWidth(trial, font_name, size) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def build_cv_pdf(cv: dict, out_path: Path) -> None:
    """سيرة ذاتية PDF بخط عربي حقيقي ومظبوط من اليمين للشمال."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    regular = _ensure_font("Plex-Regular.ttf")
    heavy = _ensure_font("Plex-Bold.ttf")
    if "CV-Reg" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("CV-Reg", str(regular)))
    if "CV-Bold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("CV-Bold", str(heavy)))

    width, height = A4
    left, right = 46.0, width - 46.0
    max_width = right - left

    pdf = canvas.Canvas(str(out_path), pagesize=A4)
    pdf.setTitle(cv.get("name") or "CV")
    y = height - 66.0

    def new_page() -> None:
        nonlocal y
        pdf.showPage()
        y = height - 66.0

    pdf.setFillColorRGB(0.08, 0.12, 0.24)
    pdf.setFont("CV-Bold", 22)
    pdf.drawRightString(right, y, _shape(cv.get("name") or ""))
    y -= 24

    headline = (cv.get("headline") or "").strip()
    if headline:
        pdf.setFont("CV-Reg", 11.5)
        pdf.setFillColorRGB(0.36, 0.42, 0.52)
        for line in _pdf_wrap(headline, "CV-Reg", 11.5, max_width):
            pdf.drawRightString(right, y, line)
            y -= 15
        y -= 4

    pdf.setStrokeColorRGB(0.22, 0.74, 0.97)
    pdf.setLineWidth(2.2)
    pdf.line(left, y, right, y)
    y -= 26

    for section in cv.get("sections") or []:
        if y < 100:
            new_page()
        pdf.setFillColorRGB(0.10, 0.16, 0.30)
        pdf.setFont("CV-Bold", 13.5)
        pdf.drawRightString(right, y, _shape(section.get("title") or ""))
        y -= 9
        pdf.setStrokeColorRGB(0.86, 0.89, 0.94)
        pdf.setLineWidth(0.8)
        pdf.line(left, y, right, y)
        y -= 18

        for item in section.get("items") or []:
            for line in _pdf_wrap(item, "CV-Reg", 11, max_width - 16):
                if y < 60:
                    new_page()
                pdf.setFont("CV-Reg", 11)
                pdf.setFillColorRGB(0.14, 0.18, 0.26)
                pdf.drawRightString(right - 16, y, line)
                pdf.setFillColorRGB(0.22, 0.74, 0.97)
                pdf.drawRightString(right, y, _shape("•"))
                y -= 16
            y -= 4
        y -= 12

    pdf.showPage()
    pdf.save()


async def cmd_cv(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if not await _gate(update, context):
        return
    cv_clear(user.id)
    cv_save(user.id, 0, {})
    await _send(
        message,
        "هنعمل سيرة ذاتية في ٦ أسئلة قصيرة، سؤال ورا سؤال.\n"
        "في أي وقت عايز تقف اكتب «الغاء».\n\n" + CV_QUESTIONS[0][1],
    )


async def _cv_step(update: Update, context: ContextTypes.DEFAULT_TYPE, session: dict) -> None:
    message = update.effective_message
    user = update.effective_user
    text = (message.text or "").strip()
    if text in ("الغاء", "إلغاء", "الغى", "ألغى", "cancel", "الغاء."):
        cv_clear(user.id)
        await _send(message, "تمام، وقفت. لو عايز تبدأ من الأول اكتب /cv")
        return

    step = session["step"]
    if step >= len(CV_QUESTIONS):
        cv_clear(user.id)
        await _cv_finish(update, context, session["data"])
        return

    key, _ = CV_QUESTIONS[step]
    data = dict(session["data"])
    data[key] = text[:500]
    bump(user.id, "msgs")
    step += 1
    if step < len(CV_QUESTIONS):
        cv_save(user.id, step, data)
        await _send(message, f"تمام ✅\n\n{CV_QUESTIONS[step][1]}")
        return

    cv_clear(user.id)
    await _cv_finish(update, context, data)


async def _cv_finish(update: Update, context: ContextTypes.DEFAULT_TYPE, data: dict) -> None:
    settings = _settings(context)
    message = update.effective_message
    user = update.effective_user

    status = await message.reply_text("تمام، بجهز السيرة الذاتية... ⏳")
    await _typing(context, message.chat_id)
    try:
        cv = await cv_content(settings, data)
    except (LLMError, ValueError, KeyError) as exc:
        log.warning("cv content failed: %s", exc)
        cv = fallback_cv(data)
    except Exception as exc:  # noqa: BLE001
        log.warning("cv content crashed: %s", exc)
        cv = fallback_cv(data)

    bump_global_calls(1)
    workdir = Path(tempfile.mkdtemp(prefix="sanad-cv-"))
    try:
        pdf_path = workdir / "CV.pdf"
        try:
            build_cv_pdf(cv, pdf_path)
            with open(pdf_path, "rb") as handle:
                await message.reply_document(
                    document=handle, filename="CV.pdf",
                    caption="دي سيرتك الذاتية ✅\nلو عايز تعدل حاجة اكتب /cv وابدأ من الأول.",
                )
        except Exception as exc:  # noqa: BLE001
            log.warning("cv pdf failed: %s", exc)
            txt_path = workdir / "CV.txt"
            txt_path.write_text(cv_text(cv), encoding="utf-8")
            with open(txt_path, "rb") as handle:
                await message.reply_document(
                    document=handle, filename="CV.txt",
                    caption="مقدرتش أطلع PDF دلوقتي — دي السيرة كنص منسق ✅",
                )
        await status.delete()
    except TelegramError as exc:
        log.warning("cv send failed: %s", exc)
        try:
            await status.edit_text("مش قادر أبعت الملف دلوقتي. جرب تاني 🙏")
        except TelegramError:
            pass
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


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

    used = usage(user.id)
    if used["videos"] >= settings.daily_video_limit:
        await _send(message, f"خلصت حصتك من الفيديوهات النهاردة ({settings.daily_video_limit}).")
        return

    async with _video_lock:
        status = await message.reply_text("بجهز السكريبت... ✍️")
        try:
            script = await video_script(settings, source)
        except LLMError as exc:
            log.warning("video script failed: %s", exc)
            await status.edit_text("معلش، مش قادر أجهز السكريبت دلوقتي. جرب تاني 🙏")
            return

        workdir = Path(tempfile.mkdtemp(prefix="sanad-video-"))
        try:
            total = len(script["slides"])
            await status.edit_text(f"برسم {total} شريحة وأسجل الصوت... 🎬")
            result = await build_video(script, workdir)
            bump(user.id, "videos")
            bump_global_calls(1)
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
        except VideoError as exc:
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
        reply = await chat(settings, chat_system(user_name="مصطفى"), [],
                               "ازيك، قولي حاجة لطيفة في سطر")
        log.info("SELFTEST-1-رد-عادي: %s", reply.text.replace("\n", " | ")[:400])
    except Exception as exc:  # noqa: BLE001
        log.error("SELFTEST-1 فشل: %r", exc)

    try:
        results = []
        try:
            results = await web_search(
                settings, "انت عمري ام كلثوم أغنية official YouTube Spotify Apple Music Anghami")
        except Exception as exc:  # noqa: BLE001
            log.error("SELFTEST-2 البحث فشل: %r", exc)
        links = _music_links(results)
        log.info("SELFTEST-2-بحث-أغنية: نتايج=%s لينكات=%s", len(results),
                 _platform_links("انت عمري ام كلثوم", results))
        reply = await chat(
            settings, song_system(), [],
            f"الأغنية: انت عمري\nنتايج البحث:\n{format_for_model(results)}\n\nسطرين بس من غير لينكات.",
            max_tokens=200)
        log.info("SELFTEST-2-وصف-أغنية: %s", reply.text.replace("\n", " | ")[:300])
    except Exception as exc:  # noqa: BLE001
        log.error("SELFTEST-2 فشل: %r", exc)

    if "_parse_reminder_local" in globals():
        try:
            parsed = _parse_reminder_local("فكرني بكرة 5 أكلم محمد")
            when = datetime.fromtimestamp(parsed[0], CAIRO).isoformat() if parsed else "مش فاهم الوقت"
            log.info("SELFTEST-4-تذكير: %s | %s", when, parsed[1] if parsed else "-")
        except Exception as exc:  # noqa: BLE001
            log.error("SELFTEST-4 فشل: %r", exc)

    if "build_cv_pdf" in globals():
        try:
            sample = {
                "name": "اختبار سند",
                "headline": "سيرة تجريبية للتأكد إن الـPDF بيطلع",
                "sections": [{"title": "الخبرة", "items": ["سطر تجريبي بيتأكد إن الخط العربي شغال"]}],
            }
            out = Path(tempfile.mkdtemp(prefix="selftest-cv-")) / "cv.pdf"
            build_cv_pdf(sample, out)
            log.info("SELFTEST-5-سيرة-PDF: %s بايت", out.stat().st_size)
        except Exception as exc:  # noqa: BLE001
            log.error("SELFTEST-5 فشل: %r", exc)

    log.info("SELFTEST-3-رفض-تنزيل: %s", DOWNLOAD_REFUSAL)
    if "_gate" in globals():
        probe = 999000111
        try:
            class _ProbeMsg:
                chat_id = 0

                async def reply_text(self, text, **kwargs):
                    return self

            class _ProbeUser:
                id = probe
                username = "selftest"
                first_name = "اختبار"

            class _ProbeUpdate:
                def __init__(self):
                    self.effective_user = _ProbeUser()
                    self.effective_message = _ProbeMsg()

            class _ProbeContext:
                class application:
                    bot_data = {"settings": settings}

                bot = None

            passed = await _gate(_ProbeUpdate(), _ProbeContext())
            log.info("SELFTEST-7-بوابة-الرسايل: %s", "شغالة" if passed else "مردتش")
        except Exception as exc:  # noqa: BLE001
            log.error("SELFTEST-7 فشل: %r", exc)
        finally:
            try:
                with _lock:
                    _db().execute("DELETE FROM users WHERE user_id = ?", (probe,))
                    _db().commit()
            except Exception:  # noqa: BLE001
                pass

    if "main_keyboard" in globals():
        try:
            kb = main_keyboard()
            log.info("SELFTEST-6-كيبورد: %s أزرار", sum(len(r) for r in kb.keyboard))
        except Exception as exc:  # noqa: BLE001
            log.error("SELFTEST-6 فشل: %r", exc)

    log.info("SELFTEST خلص")


async def post_init(app: Application) -> None:

    commands = [
        BotCommand("start", "ابدأ من هنا — كل المميزات"),
        BotCommand("help", "كل الأوامر والحدود"),
        BotCommand("remind", "فكرني بحاجة"),
        BotCommand("protect", "حماية الجروب (للأدمن)"),
        BotCommand("post", "انشر في قناة (للأدمن)"),
        BotCommand("search", "بحث في النت"),
        BotCommand("reminders", "تذكيراتي"),
        BotCommand("notes", "ملاحظاتي"),
        BotCommand("cv", "سيرة ذاتية في ٦ أسئلة"),
        BotCommand("video", "فيديو شرح قصير"),
        BotCommand("privacy", "رسايلك بتروح فين"),
        BotCommand("reset", "امسح ذاكرة المحادثة"),
        BotCommand("id", "رقمك على تيليجرام"),
    ]
    try:
        await app.bot.set_my_commands(commands)
    except TelegramError as exc:
        log.warning("set_my_commands failed: %s", exc)

    try:
        app.create_task(reminder_loop(app))
    except Exception as exc:  # noqa: BLE001
        log.warning("reminder loop not started: %s", exc)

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
    app.add_handler(CommandHandler("remind", cmd_remind))
    app.add_handler(CommandHandler("reminders", cmd_reminders))
    app.add_handler(CommandHandler("unremind", cmd_unremind))
    app.add_handler(CommandHandler("note", cmd_note))
    app.add_handler(CommandHandler("notes", cmd_notes))
    app.add_handler(CommandHandler("delnote", cmd_delnote))
    app.add_handler(CommandHandler("cv", cmd_cv))
    app.add_handler(CommandHandler("protect", cmd_protect))
    app.add_handler(CommandHandler("unprotect", cmd_unprotect))
    app.add_handler(CommandHandler("block", cmd_block))
    app.add_handler(CommandHandler("unblock", cmd_unblock))
    app.add_handler(CommandHandler("blocked", cmd_blocked))
    app.add_handler(CommandHandler("forgive", cmd_forgive))
    app.add_handler(CommandHandler("post", cmd_post))

    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_button), group=-1)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, on_group_message), group=-1)
    app.add_handler(MessageHandler(filters.Document.ALL | filters.PHOTO, on_file))
    app.add_handler(MessageHandler(filters.VIDEO | filters.VIDEO_NOTE, on_video))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    app.add_error_handler(on_error)

# ======================================================================
# من bot.py
# ======================================================================

class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = b"sanad ok"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self) -> None:  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()

    def log_message(self, fmt: str, *args) -> None:  # هدوء في اللوج
        return


def start_health_server(port: int) -> None:
    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="health")
    thread.start()
    logging.getLogger("sanad").info("health server شغال على البورت %s", port)


def main() -> None:
    settings = load()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # مكتبة الاتصال بتطبع رابط كل طلب، والرابط فيه التوكن — نقفلها
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    log = logging.getLogger("sanad")
    log.info("بدأت التشغيل — الموديلات: %s", ", ".join(settings.model_chain))

    init(settings.data_dir)
    start_health_server(settings.port)

    app = (
        Application.builder()
        .token(settings.bot_token)
        .concurrent_updates(True)
        .post_init(post_init)
        .build()
    )
    app.bot_data["settings"] = settings
    register(app)

    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
        poll_interval=1.0,
        timeout=30,
    )


if __name__ == "__main__":
    main()