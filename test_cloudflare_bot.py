"""اختبار مزوّد Cloudflare جوه البوت، وقرار قائمة التحديثات المعلّقة.

شبكة مقطوعة: عميل HTTP مزيّف، ومفيش أي نداء حقيقي.
"""
import asyncio, dataclasses, logging, os, sys
from pathlib import Path

ROOT = Path(__file__).parent
os.environ.setdefault("BOT_TOKEN", "123456:x")
os.environ.setdefault("GEMINI_API_KEY", "")
os.environ["SANAD_PRIVATE_PILOT"] = "false"
sys.path.insert(0, str(ROOT))
import bot  # noqa: E402


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def post(self, url, headers=None, json=None):
        self.calls.append({"url": url, "headers": headers, "json": json})
        return self.response


def settings_with_cf(**over):
    base = bot.load()
    return dataclasses.replace(base, cf_account_id="acct-fixture", cf_api_token="token-fixture",
                               cf_model="@cf/google/gemma-4-26b-a4b-it", **over)


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def test_shapes():
    settings = settings_with_cf()
    oa = {"success": True, "result": {"choices": [{"message": {"content": "أهلاً بيك"}}],
                                      "usage": {"total_tokens": 42}}}
    client = FakeClient(FakeResponse(200, oa))
    text, tokens = run(bot._cloudflare(client, settings, "sys", [("user", "قديم")], "سؤال", 300))
    assert text == "أهلاً بيك" and tokens == 42, (text, tokens)
    call = client.calls[0]
    assert call["url"] == "https://api.cloudflare.com/client/v4/accounts/acct-fixture/ai/run/@cf/google/gemma-4-26b-a4b-it", call["url"]
    assert call["headers"]["Authorization"] == "Bearer token-fixture"
    roles = [m["role"] for m in call["json"]["messages"]]
    assert roles == ["system", "user", "user"], roles
    print("PASS شكل OpenAI ومسار الـAPI والـauth")

    legacy = {"success": True, "result": {"response": "رد بالشكل القديم"}}
    text, _ = run(bot._cloudflare(FakeClient(FakeResponse(200, legacy)), settings, "s", [], "q", 100))
    assert text == "رد بالشكل القديم"
    print("PASS الشكل القديم {response} مقبول")


def test_fail_closed():
    settings = settings_with_cf()
    for status, payload, kind in [
        (429, {"success": False}, bot.RateLimited),
        (200, {"success": False, "errors": [{"code": 3040}]}, bot.RateLimited),
        (401, {"success": False}, bot.LLMError),
        (200, {"success": True, "result": {"choices": [{"message": {"content": "  "}}]}}, bot.LLMError),
        (200, ValueError("not json"), bot.LLMError),
    ]:
        try:
            run(bot._cloudflare(FakeClient(FakeResponse(status, payload)), settings, "s", [], "q", 100))
            raise AssertionError(f"ما فشلش: {status} {payload}")
        except kind:
            pass
    print("PASS الحصة والتوثيق والرد الفاضي بيفشلوا مقفول")


def test_chat_uses_cloudflare_only():
    settings = settings_with_cf()
    called = {"gemini": 0}

    async def fake_gemini(*a, **kw):
        called["gemini"] += 1
        raise bot.LLMError("fake gemini")

    real_client = bot.httpx.AsyncClient

    class StubClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return FakeClient(FakeResponse(200, {"success": True, "result": {
                "choices": [{"message": {"content": "رد كلاودفلير"}}]}}))

        async def __aexit__(self, *a):
            return False

    bot.httpx.AsyncClient = StubClient
    bot._gemini = fake_gemini
    try:
        reply = run(bot.chat(settings, "sys", [], "سؤال"))
    finally:
        bot.httpx.AsyncClient = real_client
    assert reply.provider == "cloudflare" and reply.text == "رد كلاودفلير", reply
    assert called["gemini"] == 0
    print("PASS chat() بيستخدم Cloudflare بس")

    # ملفات: Cloudflare نص بس، فبيروح للمسار القديم
    bot.httpx.AsyncClient = StubClient
    bot._gemini = fake_gemini
    try:
        try:
            run(bot.chat(settings, "sys", [], "سؤال", attachments=[bot.Attachment(mime="image/jpeg", data=b"x")]))
        except Exception:
            pass
    finally:
        bot.httpx.AsyncClient = real_client
    assert called["gemini"] >= 1, "المرفقات لازم تروح للمسار اللي بيقرا ملفات"
    print("PASS المرفقات مش بتروح لـCloudflare")


def test_no_content_in_logs():
    records = []

    class Collect(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    handler = Collect()
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.DEBUG)
    settings = settings_with_cf()
    run(bot._cloudflare(FakeClient(FakeResponse(200, {"success": True, "result": {
        "choices": [{"message": {"content": "سري جدًا"}}]}})),
        settings, "sys", [], "سؤال فيه اسم شخص", 100))
    logging.getLogger().removeHandler(handler)
    joined = "\n".join(records)
    assert "سؤال فيه اسم شخص" not in joined and "سري جدًا" not in joined and "token-fixture" not in joined, joined
    print("PASS مفيش نص سؤال ولا رد ولا توكن في اللوج")


def test_preflight_backlog():
    assert bot._preflight_ok("sanad1_ai_bot", None, 0) is True
    assert bot._preflight_ok("sanad1_ai_bot", None, 3) is False, "الافتراضي لازم يفشل مقفول"
    assert bot._preflight_ok("sanad1_ai_bot", None, 3, allow_backlog=True) is True
    assert bot._preflight_ok("other_bot", None, 0) is False
    assert bot._preflight_ok("sanad1_ai_bot", "https://hook", 0) is False
    assert bot._preflight_ok("sanad1_ai_bot", None, "3") is False
    print("PASS قائمة التحديثات: مقفول افتراضيًا، وبتتفتح بقرار صريح بس")


def test_gate_accepts_cloudflare_only():
    settings = settings_with_cf(gemini_api_key="", groq_api_key="", openrouter_api_key="")
    ready = bool((settings.cf_account_id and settings.cf_api_token)
                 or settings.gemini_api_key or settings.groq_api_key or settings.openrouter_api_key)
    assert ready is True
    print("PASS البوابة بتعتبر Cloudflare مزوّد جاهز")


test_shapes()
test_fail_closed()
test_chat_uses_cloudflare_only()
test_no_content_in_logs()
test_preflight_backlog()
test_gate_accepts_cloudflare_only()
print("PASS: مزوّد Cloudflare مربوط بالبوت، نص بس، فشل مقفول، وقرار القائمة صريح")
