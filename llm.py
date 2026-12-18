"""الكلام مع موديلات الذكاء الاصطناعي.

الفكرة: سلسلة مزوّدين. أول واحد يرد بنجاح هو اللي بيتم استخدامه،
ولو الأول خلصت حصته (429) أو وقع، بنروح للي بعده أوتوماتيك.
الترتيب الافتراضي: Gemini Flash-Lite ثم Gemini الأقدم ثم Groq ثم OpenRouter.
"""

from __future__ import annotations

import base64
import json
import logging
import re
from dataclasses import dataclass, field

import httpx

import persona
from config import Settings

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

async def _gemini(client: httpx.AsyncClient, settings: Settings, model: str,
                  system: str, contents: list[dict], max_tokens: int) -> tuple[str, int]:
    gen: dict = {"maxOutputTokens": max_tokens}
    if settings.thinking_budget >= 0:
        gen["thinkingConfig"] = {"thinkingBudget": settings.thinking_budget}
    payload: dict = {"contents": contents, "generationConfig": gen}
    if system:
        payload["system_instruction"] = {"parts": [{"text": system}]}

    url = GEMINI_URL.format(model=model)
    headers = {"x-goog-api-key": settings.gemini_api_key}

    resp = await client.post(url, json=payload, headers=headers)
    # بعض الموديلات مش بتقبل thinkingConfig — بنجرب تاني من غيره مع أي 400
    if resp.status_code == 400 and "thinkingConfig" in gen:
        log.info("gemini/%s: 400 — بعيد المحاولة من غير thinkingConfig", model)
        gen.pop("thinkingConfig", None)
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
        system=persona.video_system(min_slides, max_slides),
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
