"""AI tutor endpoints: context-aware explanations and Bulbul speech."""

import logging

from fastapi import APIRouter, HTTPException, status

from app.ai.sarvam_client import SarvamServiceError
from app.core.database import DbSession
from app.schemas.tutor import (
    SpeechRequest,
    SpeechResponseOut,
    TutorExplainRequest,
    TutorHistoryOut,
    TutorResponseOut,
)
from app.services.speech_service import synthesize_speech
from app.services.tutor_service import explain, history

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tutor", tags=["tutor"])


@router.post("/explain", response_model=TutorResponseOut)
async def tutor_explain(
    payload: TutorExplainRequest, session: DbSession
) -> TutorResponseOut:
    """Explain a topic using the learner's level, goal, weak topics, quiz scores,
    roadmap progress and prior conversation, in the requested language."""
    return await explain(session, payload)


@router.post("/speech", response_model=SpeechResponseOut)
async def tutor_speech(payload: SpeechRequest) -> SpeechResponseOut:
    """Synthesize explanation text with Bulbul TTS (cached on repeat requests)."""
    try:
        return await synthesize_speech(payload)
    except SarvamServiceError as exc:
        logger.warning("TTS request failed: %s", exc)
        if exc.status_code in (400, 401, 402, 403, 404, 422, 429):
            http_status = exc.status_code
        elif "timed out" in str(exc).lower():
            http_status = status.HTTP_504_GATEWAY_TIMEOUT
        else:
            http_status = status.HTTP_502_BAD_GATEWAY
        raise HTTPException(status_code=http_status, detail=str(exc)) from exc


@router.get("/{learner_id}/history", response_model=TutorHistoryOut)
async def tutor_history(learner_id: int, session: DbSession) -> TutorHistoryOut:
    """Saved explanations for a learner, newest first."""
    return await history(session, learner_id)
