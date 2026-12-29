"""Shared async client and safe error handling for the official `sarvamai` SDK.

All Sarvam calls live on the backend. This module centralises:
- client construction from `SARVAM_API_KEY` (never logged or returned),
- per-request timeouts,
- bounded retries with exponential backoff on rate limits (429), transient
  5xx responses and network timeouts,
- conversion of SDK / HTTP failures into `SarvamServiceError` with safe,
  non-secret messages that routes can surface honestly.
"""

from __future__ import annotations

import asyncio
import logging
import random
from dataclasses import dataclass
from typing import Any

from sarvamai import AsyncSarvamAI
from sarvamai.core.api_error import ApiError

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: AsyncSarvamAI | None = None
_http_client = None


class SarvamServiceError(RuntimeError):
    """A safe, user-displayable Sarvam failure (never contains credentials)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


def get_sarvam_client() -> AsyncSarvamAI:
    """Return a process-wide `AsyncSarvamAI` client built from settings."""
    global _client
    key = settings.sarvam_key
    if not key:
        raise SarvamServiceError(
            "SARVAM_API_KEY is not configured on the backend. Add it to backend/.env "
            "and restart the server to enable live Sarvam features.",
            status_code=None,
            retryable=False,
        )
    global _http_client
    if _client is None:
        import httpx

        _http_client = httpx.AsyncClient(timeout=settings.sarvam_timeout_seconds)
        _client = AsyncSarvamAI(
            api_subscription_key=key,
            timeout=settings.sarvam_timeout_seconds,
            httpx_client=_http_client,
        )
    return _client


async def close_sarvam_client() -> None:
    """Close the shared SDK HTTP client on application shutdown."""
    global _client, _http_client
    _client = None
    if _http_client is not None:
        http_client, _http_client = _http_client, None
        await http_client.aclose()


def _safe_api_message(exc: Exception, status: int | None) -> str:
    """Map HTTP/SDK failures to concise messages without leaking secrets."""
    if status in (401, 403):
        return (
            "Sarvam rejected the API key (authentication failed). Check "
            "SARVAM_API_KEY in backend/.env."
        )
    if status == 402:
        return "Sarvam account has insufficient credits for this request."
    if status == 429:
        return "Sarvam rate limit reached. Please try again in a few seconds."
    if status in (400, 422):
        # Only read the structured API body: `str(exc)` can include raw request
        # headers, which must never reach logs or the browser.
        body = getattr(exc, "body", None)
        detail = ""
        if isinstance(body, dict):
            for key in ("message", "error", "detail"):
                value = body.get(key)
                if isinstance(value, str) and value.strip():
                    detail = value.strip()
                    break
                if isinstance(value, dict) and isinstance(value.get("message"), str):
                    detail = value["message"].strip()
                    break
        if detail and "headers:" not in detail.lower() and "api-subscription-key" not in detail.lower():
            return f"Sarvam rejected the request parameters: {detail[:240]}"
        return (
            "Sarvam rejected the request parameters. Check the language, model, "
            "speaker and input length."
        )
    if status and status >= 500:
        return f"Sarvam service is temporarily unavailable (HTTP {status}). Please retry."
    return f"Sarvam request failed ({type(exc).__name__}). Please try again."


def _is_retryable_status(status: int | None) -> bool:
    return status in (408, 409, 429, 500, 502, 503, 504)


async def _with_retries(operation_name: str, factory):
    """Run an async SDK coroutine factory with bounded backoff retries."""
    max_attempts = max(1, settings.sarvam_max_retries + 1)
    last_error: SarvamServiceError | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            return await asyncio.wait_for(
                factory(), timeout=settings.sarvam_timeout_seconds + 5
            )
        except ApiError as exc:
            status = getattr(exc, "status_code", None)
            retryable = _is_retryable_status(status)
            last_error = SarvamServiceError(
                _safe_api_message(exc, status),
                status_code=status,
                retryable=retryable,
            )
            if not retryable or attempt == max_attempts:
                break
        except (asyncio.TimeoutError, TimeoutError) as exc:
            last_error = SarvamServiceError(
                f"Sarvam {operation_name} timed out. Please try again.",
                retryable=True,
            )
            if attempt == max_attempts:
                break
        except Exception as exc:  # noqa: BLE001 - network/transport errors
            name = type(exc).__name__
            transient = any(
                token in name.lower()
                for token in ("timeout", "connect", "transport", "network", "remoteprotocol")
            )
            last_error = SarvamServiceError(
                f"Sarvam {operation_name} network error ({name}). Please try again.",
                retryable=transient,
            )
            if not transient or attempt == max_attempts:
                break

        delay = min(8.0, (1.6 ** attempt)) + random.uniform(0, 0.4)
        logger.warning(
            "Sarvam %s failed (attempt %s/%s): %s. Retrying in %.1fs",
            operation_name,
            attempt,
            max_attempts,
            last_error,
            delay,
        )
        await asyncio.sleep(delay)

    assert last_error is not None
    logger.warning("Sarvam %s gave up: %s", operation_name, last_error)
    raise last_error


@dataclass
class ChatCompletionResult:
    content: str
    model: str
    finish_reason: str | None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    request_id: str | None = None


async def chat_completion(
    messages: list[dict[str, str]],
    *,
    model: str | None = None,
    temperature: float = 0.4,
    top_p: float = 0.95,
    max_tokens: int = 4096,
    reasoning_effort: str | None = "none",
    response_format: dict[str, Any] | None = None,
) -> ChatCompletionResult:
    """Run one non-streaming chat completion on Sarvam (`/v2/chat/completions`)."""
    client = get_sarvam_client()
    chosen_model = (model or settings.sarvam_model or "sarvam-105b").strip()
    kwargs: dict[str, Any] = {
        "messages": messages,
        "model": chosen_model,
        "temperature": temperature,
        "top_p": top_p,
        "max_tokens": max_tokens,
        "stream": False,
        "request_options": {"timeout_in_seconds": settings.sarvam_timeout_seconds},
    }
    if reasoning_effort is not None and chosen_model == "sarvam-105b":
        kwargs["reasoning_effort"] = reasoning_effort
    if response_format is not None:
        kwargs["response_format"] = response_format

    response = await _with_retries(
        "chat completion", lambda: client.chat.completions_v2(**kwargs)
    )

    choices = getattr(response, "choices", None) or []
    if not choices:
        raise SarvamServiceError("Sarvam returned no completion choices.", retryable=True)
    choice = choices[0]
    message = getattr(choice, "message", None)
    content = (getattr(message, "content", None) or "").strip()
    if not content:
        raise SarvamServiceError(
            "Sarvam returned an empty message. Please retry.",
            retryable=True,
        )

    usage = getattr(response, "usage", None)
    return ChatCompletionResult(
        content=content,
        model=getattr(response, "model", None) or chosen_model,
        finish_reason=getattr(choice, "finish_reason", None),
        prompt_tokens=getattr(usage, "prompt_tokens", None) if usage else None,
        completion_tokens=getattr(usage, "completion_tokens", None) if usage else None,
        request_id=getattr(response, "request_id", None),
    )


@dataclass
class TranslationResult:
    translated_text: str
    source_language_code: str | None
    model: str


async def translate_text(
    text: str,
    *,
    target_language_code: str,
    source_language_code: str = "auto",
    model: str | None = None,
    mode: str | None = None,
) -> TranslationResult:
    """Translate text with Mayura (`/text/translate`).

    Note: `output_script` is deliberately omitted so `mode="code-mixed"` keeps
    English technical keywords (e.g. "cross-validation", "L2 regularization")
    in Latin script while rendering the surrounding explanation in native
    Indic script — verified live on all 11 supported languages.
    """
    client = get_sarvam_client()
    chosen_model = (model or settings.sarvam_translate_model or "mayura:v1").strip()
    kwargs: dict[str, Any] = {
        "input": text,
        "source_language_code": source_language_code,
        "target_language_code": target_language_code,
        "model": chosen_model,
        "numerals_format": "international",
        "request_options": {"timeout_in_seconds": settings.sarvam_timeout_seconds},
    }
    if mode and chosen_model == "mayura:v1" and source_language_code != target_language_code:
        kwargs["mode"] = mode

    response = await _with_retries(
        "translation", lambda: client.text.translate(**kwargs)
    )
    translated = (getattr(response, "translated_text", None) or "").strip()
    if not translated:
        raise SarvamServiceError("Sarvam returned an empty translation.", retryable=True)
    return TranslationResult(
        translated_text=translated,
        source_language_code=getattr(response, "source_language_code", None),
        model=chosen_model,
    )


async def synthesize_speech_chunk(
    text: str,
    *,
    language_code: str,
    model: str,
    speaker: str,
    pace: float = 1.0,
) -> bytes:
    """Synthesize one <=2,500 character chunk into WAV bytes via Bulbul."""
    import base64

    client = get_sarvam_client()
    kwargs: dict[str, Any] = {
        "text": text,
        "language_code": language_code,
        "model": model,
        "speaker": speaker,
        "output_audio_codec": "wav",
        "pace": pace,
        "enable_preprocessing": True,
        "speech_sample_rate": 22050,
        "enable_cached_responses": True,
        "request_options": {"timeout_in_seconds": settings.sarvam_timeout_seconds},
    }
    response = await _with_retries(
        "speech synthesis", lambda: client.text_to_speech.convert(**kwargs)
    )
    audios = getattr(response, "audios", None) or []
    if not audios:
        raise SarvamServiceError(
            "Sarvam returned no audio for this text.", retryable=True
        )
    return b"".join(base64.b64decode(a) for a in audios)
