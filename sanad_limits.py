"""عدّاد يومي لكل مستخدم + طابور مهام في الداتابيز بدل الـworkers المدفوعة.

العدّاد في Postgres لو موجود، وإلا في الذاكرة (يكفي نسخة واحدة على Render).
الطابور في Postgres بس — من غيره بيرجع None وبيتكمل البوت عادي.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone

log = logging.getLogger("sanad.limits")

DEFAULT_DAILY = int(os.getenv("SANAD_DAILY_LIMIT", "200"))
MEMORY: dict[tuple[int, str], int] = {}
PG_READY: bool | None = None
PG_FAIL_UNTIL = 0.0


def _dsn() -> str:
    return os.getenv("DATABASE_URL", "").strip()


def _connect():
    import psycopg
    return psycopg.connect(_dsn(), connect_timeout=8)


def _ready() -> bool:
    global PG_READY, PG_FAIL_UNTIL
    if PG_READY:
        return True
    if not _dsn() or time.time() < PG_FAIL_UNTIL:
        return False
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS sanad_daily_usage ("
                    " user_id BIGINT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL,"
                    " used INTEGER NOT NULL DEFAULT 0, updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
                    " PRIMARY KEY (user_id, day, kind))")
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS sanad_jobs ("
                    " id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL,"
                    " kind TEXT NOT NULL, payload TEXT NOT NULL DEFAULT '{}',"
                    " status TEXT NOT NULL DEFAULT 'queued', created_at TIMESTAMPTZ NOT NULL DEFAULT now(),"
                    " started_at TIMESTAMPTZ, finished_at TIMESTAMPTZ, error TEXT NOT NULL DEFAULT '')")
            conn.commit()
        PG_READY = True
        return True
    except Exception as exc:  # noqa: BLE001
        PG_FAIL_UNTIL = time.time() + 300
        log.warning("SANAD_LIMITS pg unavailable: %s", type(exc).__name__)
        return False


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def used(user_id: int, kind: str = "requests") -> int:
    key = (int(user_id), kind)
    day = today()
    if _ready():
        try:
            with _connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT used FROM sanad_daily_usage"
                                " WHERE user_id=%s AND day=%s AND kind=%s",
                                (int(user_id), day, kind))
                    row = cur.fetchone()
            value = int(row[0]) if row else 0
            MEMORY[key] = value
            return value
        except Exception as exc:  # noqa: BLE001
            log.warning("SANAD_LIMITS read failed: %s", type(exc).__name__)
    return MEMORY.get(key, 0)


def bump(user_id: int, kind: str = "requests", amount: int = 1) -> int:
    key = (int(user_id), kind)
    day = today()
    MEMORY[key] = MEMORY.get(key, 0) + amount
    if _ready():
        try:
            with _connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO sanad_daily_usage(user_id, day, kind, used)"
                        " VALUES (%s,%s,%s,%s)"
                        " ON CONFLICT (user_id, day, kind) DO UPDATE"
                        " SET used = sanad_daily_usage.used + EXCLUDED.used, updated_at=now()",
                        (int(user_id), day, kind, int(amount)))
                conn.commit()
        except Exception as exc:  # noqa: BLE001
            log.warning("SANAD_LIMITS write failed: %s", type(exc).__name__)
    return MEMORY[key]


def allow(user_id: int, limit: int | None = None, kind: str = "requests") -> tuple[bool, int, int]:
    """هل المستخدم لسه تحت الحد النهارده؟ (ok, used, limit)"""
    cap = DEFAULT_DAILY if limit is None else int(limit)
    count = used(user_id, kind)
    return count < cap, count, cap


LIMIT_LINE = ("وصلت لحد الطلبات النهارده ({used}/{limit}). الحد بيرجع تاني بعد منتصف الليل UTC. "
              "الأدوات السريعة (حاسبة، وحدات، وقت، QR، باسورد، طقس، عملة، مؤقت) شغالة عادي من غير حد.")


# ------------------------------------------------------------------ الطابور

def enqueue(user_id: int, kind: str, payload: dict | None = None) -> int | None:
    if not _ready():
        return None
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO sanad_jobs(user_id, kind, payload) VALUES (%s,%s,%s)"
                            " RETURNING id",
                            (int(user_id), kind, json.dumps(payload or {}, ensure_ascii=False)))
                job_id = int(cur.fetchone()[0])
            conn.commit()
        log.info("SANAD_JOB queued id=%s kind=%s", job_id, kind)
        return job_id
    except Exception as exc:  # noqa: BLE001
        log.warning("SANAD_JOB enqueue failed: %s", type(exc).__name__)
        return None


def claim_next() -> dict | None:
    """ياخد أقدم مهمة في الطابور ويعلّمها running — من غير ما اتنين ياخدوا نفس المهمة."""
    if not _ready():
        return None
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE sanad_jobs SET status='running', started_at=now()"
                    " WHERE id = (SELECT id FROM sanad_jobs WHERE status='queued'"
                    "             ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)"
                    " RETURNING id, user_id, kind, payload")
                row = cur.fetchone()
            conn.commit()
        if not row:
            return None
        return {"id": int(row[0]), "user_id": int(row[1]), "kind": row[2],
                "payload": json.loads(row[3] or "{}")}
    except Exception as exc:  # noqa: BLE001
        log.warning("SANAD_JOB claim failed: %s", type(exc).__name__)
        return None


def finish(job_id: int, error: str = "") -> None:
    if not _ready():
        return
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE sanad_jobs SET status=%s, finished_at=now(), error=%s"
                            " WHERE id=%s",
                            ("failed" if error else "done", error[:300], int(job_id)))
            conn.commit()
    except Exception as exc:  # noqa: BLE001
        log.warning("SANAD_JOB finish failed: %s", type(exc).__name__)


def queue_depth() -> int:
    if not _ready():
        return 0
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM sanad_jobs WHERE status IN ('queued','running')")
                return int(cur.fetchone()[0])
    except Exception:  # noqa: BLE001
        return 0
