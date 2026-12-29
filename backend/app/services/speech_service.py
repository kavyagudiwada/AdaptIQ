"""Bulbul text-to-speech service: clean prose -> WAV audio with caching.

Key properties:
- Never reads raw Markdown, code fences, URLs or LaTeX syntax aloud. Code
  blocks are omitted (surrounding explanation prose is kept), inline code is
  turned into readable words, and common LaTeX symbols are spoken naturally.
- Chunks text to <=2,400 characters (Bulbul REST hard limit is 2,500) and
  stitches multi-chunk PCM WAV responses into a single valid WAV file.
- Caches final WAV bytes in an in-memory LRU keyed by SHA-256 of (clean text,
  language, model, speaker, pace), and also enables Sarvam's server-side
  `enable_cached_responses`. Repeated Listen clicks never re-synthesize.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import struct
from collections import OrderedDict

from app.ai.sarvam_client import (
    SarvamServiceError,
    synthesize_speech_chunk,
)
from app.core.config import settings
from app.schemas.tutor import SpeechRequest, SpeechResponseOut
from app.utils.languages import DEFAULT_TTS_VOICES

logger = logging.getLogger(__name__)

TTS_SAFE_LIMIT = 2400  # Bulbul REST max is 2,500 characters.
_AUDIO_CACHE_MAX = 32

# key -> (wav_bytes, model_used, speaker_used, clean_char_count, chunk_count)
_AUDIO_CACHE: OrderedDict[str, tuple[bytes, str, str, int, int]] = OrderedDict()

_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```")
_DISPLAY_MATH_RE = re.compile(r"\$\$([\s\S]+?)\$\$")
_INLINE_MATH_RE = re.compile(r"\$(?!\s)([^$\n]+?)(?<!\s)\$")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_URL_RE = re.compile(r"https?://\S+")

_GREEK = {
    r"\alpha": "alpha",
    r"\beta": "beta",
    r"\gamma": "gamma",
    r"\delta": "delta",
    r"\epsilon": "epsilon",
    r"\theta": "theta",
    r"\lambda": "lambda",
    r"\mu": "mu",
    r"\pi": "pi",
    r"\sigma": "sigma",
    r"\tau": "tau",
    r"\phi": "phi",
    r"\omega": "omega",
    r"\Omega": "Omega",
}


def _latex_to_words(expr: str, *, is_display: bool = False) -> str:
    s = expr.strip()
    # Long multi-line display equations are distracting to hear token-by-token.
    if is_display and len(s) > 90:
        return " the equation shown on screen "
    for _ in range(3):
        s = re.sub(r"\\(?:text|mathrm|mathbf|mathit)\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"\1 over \2", s)
        s = re.sub(r"\\sqrt\{([^{}]*)\}", r"square root of \1", s)
    for cmd, word in _GREEK.items():
        s = s.replace(cmd, f" {word} ")
    s = s.replace(r"\hat{\beta}", " beta hat ")
    s = re.sub(r"\^\{?\s*2\s*\}?", " squared ", s)
    s = re.sub(r"\^\{?\s*3\s*\}?", " cubed ", s)
    s = re.sub(r"\^\{([^{}]*)\}", r" to the power of \1 ", s)
    s = s.replace(r"\times", " times ").replace(r"\cdot", " times ")
    s = s.replace(r"\approx", " approximately ").replace(r"\infty", " infinity ")
    s = re.sub(r"\\(?:leq|le)\b", " less than or equal to ", s)
    s = re.sub(r"\\(?:geq|ge)\b", " greater than or equal to ", s)
    s = re.sub(r"\\neq\b", " not equal to ", s)
    s = s.replace(r"\sum", " sum ").replace(r"\%", " percent")
    s = re.sub(r"\\[a-zA-Z]+", " ", s)  # remaining TeX commands
    s = s.replace("\\", " ").replace("{", "").replace("}", "").replace("$", "")
    s = s.replace("_", " ").replace("^", " ")
    return re.sub(r"\s+", " ", s).strip()


def _clean_code_span(code: str) -> str:
    c = code.strip().replace("_", " ")
    c = re.sub(r"[()\"'\[\]{}]", "", c)
    c = c.replace(".", " ")
    return re.sub(r"\s+", " ", c).strip()


def clean_for_speech(markdown_text: str) -> str:
    """Convert tutor markdown into clean, natural spoken prose."""
    if not markdown_text:
        return ""
    text = _FENCED_CODE_RE.sub(" ", markdown_text)
    text = _DISPLAY_MATH_RE.sub(lambda m: _latex_to_words(m.group(1), is_display=True), text)
    text = _INLINE_MATH_RE.sub(lambda m: " " + _latex_to_words(m.group(1)) + " ", text)
    text = _INLINE_CODE_RE.sub(lambda m: _clean_code_span(m.group(1)), text)
    text = _LINK_RE.sub(r"\1", text)
    text = _URL_RE.sub("", text)

    # Preserve list item boundaries as spoken sentence pauses.
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = re.sub(r"^[-*•]\s+", "", line)
        line = re.sub(r"^\d+[.)]\s+", "", line)
        line = line.replace("**", "").replace("__", "").replace("*", " ")
        line = line.replace("`", "").replace("#", " ")
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        if line[-1] not in ".!?।":
            line += "."
        lines.append(line)

    spoken = " ".join(lines)
    spoken = re.sub(r"\s+", " ", spoken).strip()
    # Avoid double punctuation like ".."
    spoken = re.sub(r"([.!?।])\1+", r"\1", spoken)
    return spoken


def build_speech_text(payload: SpeechRequest) -> str:
    if payload.text and payload.text.strip():
        return clean_for_speech(payload.text)

    parts: list[str] = []
    explanation = clean_for_speech(payload.explanation or "")
    if explanation:
        parts.append(explanation)
    example = clean_for_speech((payload.example or "")[:1800])
    if example and example.lower() not in explanation.lower():
        parts.append(example)
    follow_up = clean_for_speech(payload.follow_up_question or "")
    if follow_up:
        parts.append(follow_up)
    return " ".join(parts)


def chunk_for_tts(text: str, max_chars: int = TTS_SAFE_LIMIT) -> list[str]:
    """Split clean speech text on sentence boundaries into <=max_chars chunks."""
    if len(text) <= max_chars:
        return [text] if text else []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", text) if s.strip()]
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        while len(sentence) > max_chars:
            cut = sentence.rfind(" ", 0, max_chars)
            if cut < max_chars // 2:
                cut = max_chars
            piece = sentence[:cut].strip()
            sentence = sentence[cut:].strip()
            if current:
                chunks.append(current)
                current = ""
            chunks.append(piece)
        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= max_chars:
            current = f"{current} {sentence}"
        else:
            chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return chunks


def _parse_wav(raw: bytes) -> tuple[bytes, bytes]:
    """Extract (fmt_body, data_body) from a RIFF/WAVE byte string."""
    if len(raw) < 44 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise SarvamServiceError("Sarvam returned an invalid WAV audio header.")
    pos = 12
    fmt_body: bytes | None = None
    data_parts: list[bytes] = []
    while pos + 8 <= len(raw):
        cid = raw[pos : pos + 4]
        size = struct.unpack_from("<I", raw, pos + 4)[0]
        body_start = pos + 8
        body_end = min(len(raw), body_start + size)
        body = raw[body_start:body_end]
        if cid == b"fmt ":
            fmt_body = body
        elif cid == b"data":
            data_parts.append(body)
        pos = body_start + size + (size & 1)
    if fmt_body is None or not data_parts:
        raise SarvamServiceError("Sarvam WAV response is missing audio data.")
    return fmt_body, b"".join(data_parts)


def merge_wav_segments(segments: list[bytes]) -> bytes:
    """Concatenate PCM WAV segments with a short natural pause between them."""
    if not segments:
        raise SarvamServiceError("No audio segments to merge.")
    if len(segments) == 1:
        # Validate header anyway so callers always get a playable file.
        _parse_wav(segments[0])
        return segments[0]

    parsed = [_parse_wav(seg) for seg in segments]
    first_fmt = parsed[0][0]
    fmt = first_fmt
    if len(fmt) >= 16:
        sample_rate = struct.unpack_from("<I", fmt, 4)[0]
        block_align = struct.unpack_from("<H", fmt, 12)[0]
    else:
        sample_rate, block_align = 22050, 2
    silence = b"\x00" * max(1, int(0.15 * sample_rate) * block_align)

    pcm_parts: list[bytes] = []
    for i, (seg_fmt, pcm) in enumerate(parsed):
        # All chunks request speech_sample_rate=22050 mono 16-bit PCM.
        if i > 0:
            pcm_parts.append(silence)
        pcm_parts.append(pcm)
    pcm_all = b"".join(pcm_parts)

    return (
        struct.pack("<4sI4s", b"RIFF", 36 + len(pcm_all), b"WAVE")
        + struct.pack("<4sI", b"fmt ", len(fmt))
        + fmt
        + struct.pack("<4sI", b"data", len(pcm_all))
        + pcm_all
    )


def _resolve_voice(language: str, payload: SpeechRequest) -> tuple[str, str]:
    default_model, default_speaker = DEFAULT_TTS_VOICES.get(
        language, ("bulbul:v4-flash", "aparna_en_edtech")
    )
    model = (payload.model or "").strip()
    speaker = (payload.speaker or settings.sarvam_tts_speaker or "").strip()
    model_override = settings.sarvam_tts_model.strip()

    if not model:
        if speaker and speaker != default_speaker:
            # Caller asked for an explicit persona: pair with the configured model.
            model = model_override or default_model
        elif model_override and model_override != "bulbul:v4-flash":
            model = model_override
        else:
            model = default_model
    if not speaker:
        if model == default_model or (model.startswith("bulbul:v4") and default_model.startswith("bulbul:v4")):
            speaker = default_speaker
        elif model == "bulbul:v3":
            speaker = default_speaker if default_model == "bulbul:v3" else "shubh"
        else:
            speaker = default_speaker
    return model, speaker


async def synthesize_speech(payload: SpeechRequest) -> SpeechResponseOut:
    clean_text = build_speech_text(payload)
    if not clean_text:
        raise SarvamServiceError(
            "There is no speakable explanation text to read aloud.",
            status_code=422,
            retryable=False,
        )

    language = payload.language
    model, speaker = _resolve_voice(language, payload)
    cache_key = hashlib.sha256(
        json.dumps(
            {
                "text": clean_text,
                "language": language,
                "model": model,
                "speaker": speaker,
                "pace": round(payload.pace, 2),
            },
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()

    hit = _AUDIO_CACHE.get(cache_key)
    if hit is not None:
        _AUDIO_CACHE.move_to_end(cache_key)
        wav_bytes, m_used, s_used, char_count, chunk_count = hit
        logger.info(
            "TTS cache hit for %s (%s chars, model=%s speaker=%s)",
            language, char_count, m_used, s_used,
        )
        return SpeechResponseOut(
            audio_base64=base64.b64encode(wav_bytes).decode("ascii"),
            mime_type="audio/wav",
            language=language,  # type: ignore[arg-type]
            model=m_used,
            speaker=s_used,
            cached=True,
            characters=char_count,
            chunks=chunk_count,
        )

    tts_chunks = chunk_for_tts(clean_text, TTS_SAFE_LIMIT)
    model_used, speaker_used = model, speaker
    fallback_used = False

    try:
        segments = [
            await synthesize_speech_chunk(
                chunk,
                language_code=language,
                model=model_used,
                speaker=speaker_used,
                pace=payload.pace,
            )
            for chunk in tts_chunks
        ]
    except SarvamServiceError as exc:
        # Speaker/model parameter mismatch (400/404/422): retry once with
        # known-good per-language fallback pair (bulbul:v3 'shubh' works in all
        # 11 languages).
        is_param_error = exc.status_code in (400, 404, 422)
        if not is_param_error:
            raise
        fallback_model, fallback_speaker = (
            (DEFAULT_TTS_VOICES[language])
            if DEFAULT_TTS_VOICES[language][0] != model
            else ("bulbul:v3", "shubh")
        )
        if (fallback_model, fallback_speaker) == (model, speaker):
            fallback_model, fallback_speaker = "bulbul:v3", "shubh"
        logger.warning(
            "Bulbul rejected model/speaker (%s/%s), retrying with %s/%s",
            model, speaker, fallback_model, fallback_speaker,
        )
        model_used, speaker_used = fallback_model, fallback_speaker
        fallback_used = True
        segments = [
            await synthesize_speech_chunk(
                chunk,
                language_code=language,
                model=model_used,
                speaker=speaker_used,
                pace=payload.pace,
            )
            for chunk in tts_chunks
        ]

    wav_bytes = merge_wav_segments(segments)
    _AUDIO_CACHE[cache_key] = (
        wav_bytes,
        model_used,
        speaker_used,
        len(clean_text),
        len(tts_chunks),
    )
    while len(_AUDIO_CACHE) > _AUDIO_CACHE_MAX:
        _AUDIO_CACHE.popitem(last=False)

    logger.info(
        "Synthesized speech for %s: %s chars, %s chunk(s), %s bytes, model=%s speaker=%s%s",
        language, len(clean_text), len(tts_chunks), len(wav_bytes), model_used, speaker_used,
        " (fallback)" if fallback_used else "",
    )
    return SpeechResponseOut(
        audio_base64=base64.b64encode(wav_bytes).decode("ascii"),
        mime_type="audio/wav",
        language=language,  # type: ignore[arg-type]
        model=model_used,
        speaker=speaker_used,
        cached=False,
        characters=len(clean_text),
        chunks=len(tts_chunks),
    )
