"""التخزين: ذاكرة كل مستخدم + عدّاد الاستخدام اليومي.

بيستخدم SQLite (ملف واحد) — بسيط ومش محتاج أي خدمة تانية.
لو الاستضافة بتمسح الملفات عند كل نشر، الذاكرة بتبدأ من الأول،
والكود شغال عادي.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")
KEEP_ROWS_PER_USER = 60  # نسيب آخر 60 سطر ونمسح الأقدم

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

            CREATE TABLE IF NOT EXISTS global_usage (
                day   TEXT PRIMARY KEY,
                calls INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        _conn.commit()


def _db() -> sqlite3.Connection:
    if _conn is None:
        raise RuntimeError("store.init() مطلبش قبل الاستخدام")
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
        db.execute(
            """DELETE FROM messages
               WHERE user_id = ? AND id NOT IN (
                   SELECT id FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT ?
               )""",
            (user_id, user_id, KEEP_ROWS_PER_USER),
        )
        db.commit()


def history(user_id: int, limit: int) -> list[tuple[str, str]]:
    with _lock:
        rows = _db().execute(
            "SELECT role, content FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [(r["role"], r["content"]) for r in reversed(rows)]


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
