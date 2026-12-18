"""نقطة التشغيل: python -m sanad.bot

بيشتغل بوضع polling (البوت بيسأل تيليجرام كل شوية)، ومعه سيرفر HTTP صغير
على البورت اللي الاستضافة بتحدده — الهدف منه إن الاستضافة المجانية
ما تعتبرش الخدمة «ساكتة» فتنيمها.
"""

from __future__ import annotations

import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from telegram import Update
from telegram.ext import Application

import asyncio

import config, handlers, llm, persona, search, store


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


async def _selftest(settings) -> None:
    """اختبار سريع عند التشغيل (بيتفعل بمتغير SELFTEST_ON_START)."""
    log = logging.getLogger("sanad.selftest")
    log.info("SELFTEST بدأ")
    try:
        reply = await llm.chat(settings, persona.chat_system(user_name="مصطفى"), [],
                               "ازيك، قولي حاجة لطيفة في سطر")
        log.info("SELFTEST-1-رد-عادي: %s", reply.text.replace("\n", " | ")[:400])
    except Exception as exc:  # noqa: BLE001
        log.error("SELFTEST-1 فشل: %s", exc)

    try:
        results = await search.web_search(
            settings, "انت عمري ام كلثوم أغنية official YouTube Spotify Apple Music Anghami")
        links = handlers._music_links(results)
        log.info("SELFTEST-2-بحث-أغنية: نتايج=%s لينكات=%s", len(results), [r.url for r in links])
        reply = await llm.chat(
            settings, persona.song_system(), [],
            f"الأغنية: انت عمري\nنتايج البحث:\n{search.format_for_model(results)}\n\nسطرين بس من غير لينكات.",
            max_tokens=200)
        log.info("SELFTEST-2-وصف-أغنية: %s", reply.text.replace("\n", " | ")[:300])
    except Exception as exc:  # noqa: BLE001
        log.error("SELFTEST-2 فشل: %s", exc)

    log.info("SELFTEST-3-رفض-تنزيل: %s", handlers.DOWNLOAD_REFUSAL)
    log.info("SELFTEST خلص")


def main() -> None:
    settings = config.load()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # مكتبة الاتصال بتطبع رابط كل طلب، والرابط فيه التوكن — نقفلها
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    log = logging.getLogger("sanad")
    log.info("بدأت التشغيل — الموديلات: %s", ", ".join(settings.model_chain))

    store.init(settings.data_dir)
    start_health_server(settings.port)

    app = (
        Application.builder()
        .token(settings.bot_token)
        .concurrent_updates(True)
        .post_init(handlers.post_init)
        .build()
    )
    app.bot_data["settings"] = settings
    handlers.register(app)

    if settings.selftest:
        app.create_task(_selftest(settings))

    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
        poll_interval=1.0,
        timeout=30,
    )


if __name__ == "__main__":
    main()
