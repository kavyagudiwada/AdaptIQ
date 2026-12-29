"""Supported learning languages for Mayura translation and Bulbul TTS.

Every code here was verified live against `mayura:v1` translation and Bulbul
speech synthesis on 2026-12-29 using the official `sarvamai` SDK.
"""

from __future__ import annotations

from typing import Literal

LanguageCode = Literal[
    "en-IN",
    "hi-IN",
    "bn-IN",
    "ta-IN",
    "te-IN",
    "gu-IN",
    "kn-IN",
    "ml-IN",
    "mr-IN",
    "pa-IN",
    "od-IN",
]

SUPPORTED_LANGUAGE_CODES: tuple[str, ...] = (
    "en-IN",
    "hi-IN",
    "bn-IN",
    "ta-IN",
    "te-IN",
    "gu-IN",
    "kn-IN",
    "ml-IN",
    "mr-IN",
    "pa-IN",
    "od-IN",
)

LANGUAGE_NAMES: dict[str, str] = {
    "en-IN": "English",
    "hi-IN": "Hindi",
    "bn-IN": "Bengali",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "gu-IN": "Gujarati",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "mr-IN": "Marathi",
    "pa-IN": "Punjabi",
    "od-IN": "Odia",
}

LANGUAGE_NATIVE_NAMES: dict[str, str] = {
    "en-IN": "English",
    "hi-IN": "हिन्दी",
    "bn-IN": "বাংলা",
    "ta-IN": "தமிழ்",
    "te-IN": "తెలుగు",
    "gu-IN": "ગુજરાતી",
    "kn-IN": "ಕನ್ನಡ",
    "ml-IN": "മലയാളം",
    "mr-IN": "मराठी",
    "pa-IN": "ਪੰਜਾਬੀ",
    "od-IN": "ଓଡ଼ିଆ",
}

# Live-verified (model, speaker) pairs. Nine languages run on Bulbul v4 Flash
# persona voices; Malayalam and Odia run on Bulbul v3 `shubh` because v4 persona
# IDs for those two languages are not supported by the installed SDK / model
# contract we tested.
DEFAULT_TTS_VOICES: dict[str, tuple[str, str]] = {
    "en-IN": ("bulbul:v4-flash", "aparna_en_edtech"),
    "hi-IN": ("bulbul:v4-flash", "aayan_hi_conversational"),
    "bn-IN": ("bulbul:v4-flash", "arnab_bn_conversation"),
    "ta-IN": ("bulbul:v4-flash", "gokul_ta_narration"),
    "te-IN": ("bulbul:v4-flash", "kavitha_te_conversation"),
    "gu-IN": ("bulbul:v4-flash", "bhavik_gu_conversation"),
    "kn-IN": ("bulbul:v4-flash", "chaitra_kn_conversation"),
    "ml-IN": ("bulbul:v3", "shubh"),
    "mr-IN": ("bulbul:v4-flash", "ishita_mr_conversational"),
    "pa-IN": ("bulbul:v4-flash", "anand_pa_conversation"),
    "od-IN": ("bulbul:v3", "shubh"),
}
