"""Offline test of the Cloudflare Workers AI adapter. No network, no account, no key."""
import asyncio, io, json, logging, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from cf_ai import CloudflareGemma, QuotaExhausted, ProviderUnavailable, DEFAULT_MODEL

class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body
    def json(self):
        return self._body

class FakeClient:
    def __init__(self, response):
        self.response = response
        self.calls = []
    async def post(self, url, json=None, headers=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        return self.response
    async def aclose(self):
        pass

def run(coro):
    return asyncio.run(coro)

# 1. success: correct request shape, counts logged, content never logged
ok_body = {"success": True, "result": {"response": "أهلًا يا مصطفى", "usage": {"prompt_tokens": 612, "completion_tokens": 240}}}
client = FakeClient(FakeResponse(200, ok_body))
adapter = CloudflareGemma("acct-123", "token-not-real", client=client)
buf = io.StringIO(); handler = logging.StreamHandler(buf)
logging.getLogger("sanad.cfai").addHandler(handler); logging.getLogger("sanad.cfai").setLevel(logging.WARNING)
reply = run(adapter.reply("انت سند، مساعد بالمصري.", "ازيك يا سند"))
assert reply.text == "أهلًا يا مصطفى"
assert (reply.prompt_tokens, reply.completion_tokens) == (612, 240)
call = client.calls[0]
assert call["url"].endswith(f"/accounts/acct-123/ai/run/{DEFAULT_MODEL}"), call["url"]
assert call["json"]["messages"][1] == {"role": "user", "content": "ازيك يا سند"}
assert call["json"]["stream"] is False and call["json"]["max_tokens"] == 600
assert call["headers"]["Authorization"].startswith("Bearer ")
# stateless: exactly the system + one user turn, nothing else
assert len(call["json"]["messages"]) == 2
logs = buf.getvalue()
assert "أهلًا يا مصطفى" not in logs and "ازيك يا سند" not in logs, "content leaked into logs"
assert "cfai_ok" in logs and "prompt_tokens=612" in logs

# 2. quota: 429 stops with QuotaExhausted, no retry
client = FakeClient(FakeResponse(429, {"success": False, "errors": [{"code": 429, "message": "neurons limit reached"}]}))
adapter = CloudflareGemma("acct-123", "token-not-real", client=client)
try:
    run(adapter.reply("sys", "hi")); raise AssertionError("quota must raise")
except QuotaExhausted:
    pass
assert len(client.calls) == 1, "must not retry after quota"

# 3. quota expressed as an error code in a 200 body also stops
client = FakeClient(FakeResponse(200, {"success": False, "errors": [{"code": 10000, "message": "quota exceeded"}]}))
adapter = CloudflareGemma("acct-123", "token-not-real", client=client)
try:
    run(adapter.reply("sys", "hi")); raise AssertionError("quota must raise")
except QuotaExhausted:
    pass

# 4. other failures stop, no retry, and do not echo content
client = FakeClient(FakeResponse(500, {"success": False, "errors": [{"code": 500, "message": "boom"}]}))
adapter = CloudflareGemma("acct-123", "token-not-real", client=client)
try:
    run(adapter.reply("sys", "hi")); raise AssertionError("500 must raise")
except ProviderUnavailable:
    pass
assert len(client.calls) == 1

# 5. missing credentials fail before any request; oversized input refused (text-only path)
for bad in (("", "t"), ("a", "")):
    try:
        CloudflareGemma(bad[0], bad[1]); raise AssertionError("must refuse empty credentials")
    except ProviderUnavailable:
        pass
client = FakeClient(FakeResponse(200, ok_body))
adapter = CloudflareGemma("acct-123", "token-not-real", client=client)
try:
    run(adapter.reply("sys", "x" * 4001)); raise AssertionError("oversized input must be refused")
except ValueError:
    pass
assert client.calls == []

# 6. the chat-completions shape (choices[].message.content) is parsed too
chat_body = {"success": True, "result": {"choices": [{"message": {"role": "assistant", "content": "١٢", "reasoning_content": "5+7=12"}}], "usage": {"prompt_tokens": 26, "completion_tokens": 161}}}
client = FakeClient(FakeResponse(200, chat_body))
adapter = CloudflareGemma("acct-123", "token-not-real", client=client)
r = run(adapter.reply("sys", "٥ + ٧ كام؟"))
assert r.text == "١٢", r.text
assert r.completion_tokens == 161

# 7. empty content is a failure, not an empty reply
client = FakeClient(FakeResponse(200, {"success": True, "result": {"choices": [{"message": {"content": ""}}], "usage": {}}}))
adapter = CloudflareGemma("acct-123", "token-not-real", client=client)
try:
    run(adapter.reply("sys", "hi")); raise AssertionError("empty content must raise")
except ProviderUnavailable:
    pass

print("PASS: cloudflare adapter is stateless, text-only, content-free in logs, fails closed on quota with no retry")
