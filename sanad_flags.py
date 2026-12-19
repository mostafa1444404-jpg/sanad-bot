"""مفاتيح تشغيل/إيقاف المميزات — تتغير من غير deploy.

المصدر: جدول `sanad_feature_flags` في Postgres (لو موجود)، وإلا متغيرات البيئة.
القراءة من كاش ٣٠ ثانية عشان ما نضربش القاعدة مع كل رسالة.

الاستخدام:
    import sanad_flags
    if not sanad_flags.is_on("video"):
        ...
"""
from __future__ import annotations

import logging
import os
import time

log = logging.getLogger("sanad.flags")

# كل ميزة وافتراضيّها لو مفيش صف في القاعدة ومفيش متغير بيئة
DEFAULTS: dict[str, bool] = {
    "chat": True,        # الرد بالموديل
    "search": True,      # البحث في النت
    "music": True,       # الأغاني واللينكات
    "video": True,       # مولد الفيديو
    "download": True,    # تنزيل الفيديو (للمالك)
    "files": True,       # الصور والملفات والفويس
    "tools": True,       # الأدوات اليومية (حاسبة، QR، إلخ)
    "reminders": True,   # التذكيرات
    "invites": True,     # الدعوات
    "broadcast": True,   # البث للمالك
}

_TTL_SECONDS = 30
_cache: dict[str, tuple[bool, float]] = {}
_pg_ready: bool | None = None
_pg_fail_until = 0.0


def _env_name(name: str) -> str:
    return "SANAD_FEATURE_" + name.upper().replace("-", "_")


def _env_value(name: str) -> bool | None:
    raw = os.getenv(_env_name(name), "").strip().lower()
    if raw in {"1", "on", "true", "yes"}:
        return True
    if raw in {"0", "off", "false", "no"}:
        return False
    return None


def _dsn() -> str:
    return os.getenv("DATABASE_URL", "").strip()


def _connect():
    import psycopg
    return psycopg.connect(_dsn(), connect_timeout=8)


def _ready() -> bool:
    """يتأكد من الجدول مرة واحدة، ولو القاعدة واقعة بيستنى ٥ دقايق قبل المحاولة تاني."""
    global _pg_ready, _pg_fail_until
    if _pg_ready:
        return True
    if not _dsn() or time.time() < _pg_fail_until:
        return False
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS sanad_feature_flags ("
                    " name TEXT PRIMARY KEY,"
                    " enabled BOOLEAN NOT NULL,"
                    " updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
                    " updated_by BIGINT NOT NULL DEFAULT 0)")
            conn.commit()
        _pg_ready = True
        return True
    except Exception as exc:  # noqa: BLE001
        _pg_fail_until = time.time() + 300
        log.warning("SANAD_FLAGS pg unavailable: %s", type(exc).__name__)
        return False


def _from_db(name: str) -> bool | None:
    if not _ready():
        return None
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT enabled FROM sanad_feature_flags WHERE name=%s", (name,))
                row = cur.fetchone()
        return bool(row[0]) if row else None
    except Exception as exc:  # noqa: BLE001
        log.warning("SANAD_FLAGS read failed: %s", type(exc).__name__)
        return None


def is_on(name: str, default: bool | None = None) -> bool:
    """هل الميزة شغالة؟ القاعدة الأول، وبعدها البيئة، وبعدها الافتراضي."""
    name = (name or "").strip().lower()
    if not name:
        return True
    now = time.monotonic()
    hit = _cache.get(name)
    if hit and now - hit[1] < _TTL_SECONDS:
        return hit[0]
    value = _from_db(name)
    if value is None:
        value = _env_value(name)
    if value is None:
        value = DEFAULTS.get(name, True if default is None else default)
    _cache[name] = (value, now)
    return value


def set_flag(name: str, enabled: bool, by: int = 0) -> bool:
    """يغيّر المفتاح فورًا في القاعدة والكاش. بيرجع True لو اتسجل."""
    name = (name or "").strip().lower()
    if not name:
        return False
    if not _ready():
        return False
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO sanad_feature_flags(name, enabled, updated_by)"
                    " VALUES (%s,%s,%s)"
                    " ON CONFLICT (name) DO UPDATE SET enabled=EXCLUDED.enabled,"
                    " updated_at=now(), updated_by=EXCLUDED.updated_by",
                    (name, bool(enabled), int(by)))
            conn.commit()
        _cache[name] = (bool(enabled), time.monotonic())
        log.info("SANAD_FLAG_SET name=%s enabled=%s by=%s", name, int(bool(enabled)), int(by))
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("SANAD_FLAGS write failed: %s", type(exc).__name__)
        return False


def snapshot() -> list[tuple[str, bool]]:
    """كل المفاتيح المعروفة وقيمتها الحالية — للعرض في /flags."""
    names = sorted(set(DEFAULTS) | set(_db_names()))
    return [(name, is_on(name)) for name in names]


def _db_names() -> list[str]:
    if not _ready():
        return []
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT name FROM sanad_feature_flags")
                return [str(r[0]) for r in cur.fetchall()]
    except Exception:  # noqa: BLE001
        return []


def clear_cache() -> None:
    _cache.clear()
