"""إعدادات «سند» — كل حاجة بتتقرأ من متغيرات البيئة (Environment Variables).

مفيش أي مفتاح أو توكن مكتوب جوه الكود. لو الإعدادات الناقصة مطلوبة،
البوت بيقف ويقول السبب في اللوج بدل ما يشتغل ناقص.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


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
