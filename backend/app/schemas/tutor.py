"""Tutor request/response schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.utils.languages import LanguageCode

Difficulty = Literal["easy", "medium", "hard"]


class TutorExplainRequest(BaseModel):
    learner_id: int = Field(gt=0)
    topic: str = Field(min_length=1, max_length=120)
    question: str | None = Field(default=None, max_length=1000)
    difficulty: Difficulty | None = None
    language: LanguageCode = "en-IN"


class TutorResponseOut(BaseModel):
    topic: str
    explanation: str
    example: str
    key_points: list[str]
    common_mistakes: list[str]
    follow_up_question: str
    difficulty: Difficulty
    personalized_note: str
    ai_mode: Literal["live", "offline"]
    # Language actually delivered in this response (differs from requested
    # language only if translation failed and English was returned honestly).
    language: str = "en-IN"
    translation_model: str | None = None
    model_used: str | None = None
    warning: str | None = None


class TutorHistoryItem(BaseModel):
    """A saved tutor explanation the learner can revisit."""

    id: int
    topic: str
    subtopic: str
    difficulty: Difficulty
    explanation: str
    example: str
    key_points: list[str]
    common_mistakes: list[str]
    ai_mode: Literal["live", "offline"]
    language: str = "en-IN"
    created_at: datetime


class TutorHistoryOut(BaseModel):
    sessions: list[TutorHistoryItem]


class SpeechRequest(BaseModel):
    """Request Bulbul speech synthesis for an explanation or raw text."""

    text: str | None = Field(default=None, max_length=15000)
    explanation: str | None = Field(default=None, max_length=15000)
    example: str = Field(default="", max_length=8000)
    follow_up_question: str = Field(default="", max_length=2000)
    language: LanguageCode = "en-IN"
    pace: float = Field(default=1.0, ge=0.5, le=2.0)
    # Optional advanced overrides; server falls back to verified defaults if
    # Bulbul rejects the pair for the chosen language.
    model: str | None = Field(default=None, max_length=40)
    speaker: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def _require_text(self) -> "SpeechRequest":
        has_text = bool(self.text and self.text.strip())
        has_explanation = bool(self.explanation and self.explanation.strip())
        if not has_text and not has_explanation:
            raise ValueError("Provide either 'text' or 'explanation' to synthesize speech.")
        return self


class SpeechResponseOut(BaseModel):
    audio_base64: str
    mime_type: str = "audio/wav"
    language: LanguageCode
    model: str
    speaker: str
    cached: bool
    characters: int
    chunks: int
