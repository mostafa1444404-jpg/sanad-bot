"""Cloudflare Workers AI adapter (Gemma 4), staged and mocked.

Rules this module encodes, all of them deliberate:
- One stateless request per call: no conversation id, no stored prompt, no follow-up state.
- No prompt or completion content in any log line; only counts, status and duration.
- No file, image or audio input: text only.
- Fail closed on quota: the free allowance is 10,000 Neurons per day, and Cloudflare
  says further operations fail with an error past it. That error must stop the reply,
  never fall through to a paid plan and never be retried in a loop.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

log = logging.getLogger("sanad.cfai")

DEFAULT_MODEL = "@cf/google/gemma-4-26b-a4b-it"
API_ROOT = "https://api.cloudflare.com/client/v4/accounts"


class QuotaExhausted(RuntimeError):
    """Free allowance used up. The caller must stop, not retry and not pay."""


class ProviderUnavailable(RuntimeError):
    """Transport, auth or shape problem. Also a stop, not a retry storm."""


@dataclass(frozen=True)
class Reply:
    text: str
    prompt_tokens: int
    completion_tokens: int


class CloudflareGemma:
    name = "cloudflare-gemma"

    def __init__(self, account_id: str, api_token: str, model: str = DEFAULT_MODEL,
                 client=None, timeout: float = 30.0, max_output_tokens: int = 600):
        if not account_id or not api_token:
            raise ProviderUnavailable("Cloudflare account id and token are required")
        self.account_id = account_id
        self.api_token = api_token
        self.model = model
        self.timeout = timeout
        self.max_output_tokens = max_output_tokens
        self._client = client  # injectable for tests; None means build an httpx client per call

    def _client_or_new(self):
        if self._client is not None:
            return self._client, False
        import httpx
        return httpx.AsyncClient(timeout=self.timeout), True

    async def reply(self, system: str, user_text: str) -> Reply:
        if not user_text or len(user_text) > 4000:
            raise ValueError("text only, 1..4000 characters")
        payload = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_text},
            ],
            "max_tokens": self.max_output_tokens,
            "stream": False,
        }
        url = f"{API_ROOT}/{self.account_id}/ai/run/{self.model}"
        client, owned = self._client_or_new()
        started = time.monotonic()
        try:
            response = await client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {self.api_token}"},
            )
        except Exception as exc:
            log.warning("cfai_failed kind=transport error=%s", type(exc).__name__)
            raise ProviderUnavailable(type(exc).__name__) from None
        finally:
            if owned:
                await client.aclose()
        status = getattr(response, "status_code", 0)
        body = {}
        try:
            body = response.json() or {}
        except Exception:
            body = {}
        errors = body.get("errors") or []
        codes = {str(e.get("code", "")) for e in errors if isinstance(e, dict)}
        # Cloudflare returns 429 when a rate or quota limit is hit.
        if status == 429 or "429" in codes or any("neurons" in str(e).lower() or "quota" in str(e).lower() for e in errors):
            log.warning("cfai_failed kind=quota status=%s elapsed_ms=%d", status, int((time.monotonic() - started) * 1000))
            raise QuotaExhausted("free allowance exhausted")
        if status != 200 or not body.get("success", True):
            log.warning("cfai_failed kind=http status=%s elapsed_ms=%d", status, int((time.monotonic() - started) * 1000))
            raise ProviderUnavailable(f"status {status}")
        result = body.get("result") or {}
        # Two shapes come back from Workers AI: {"response": ...} for the classic
        # text models, and OpenAI-style {"choices":[{"message":{"content": ...}}]}
        # for the newer chat models. Accept both, prefer the chat shape.
        text = ""
        choices = result.get("choices") or []
        if choices:
            message = (choices[0] or {}).get("message") or {}
            text = (message.get("content") or "").strip()
        if not text:
            text = (result.get("response") or "").strip()
        usage = result.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        # Counts only. No content, ever.
        log.warning("cfai_ok prompt_tokens=%d completion_tokens=%d chars=%d elapsed_ms=%d",
                    prompt_tokens, completion_tokens, len(text), int((time.monotonic() - started) * 1000))
        if not text:
            raise ProviderUnavailable("empty completion")
        return Reply(text=text, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
