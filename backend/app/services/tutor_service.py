"""Tutor orchestration: gather full learner context, then explain.

Uses Sarvam (`sarvam-105b`) for context-aware, multi-turn tutoring whenever
`SARVAM_API_KEY` is configured, Mayura (`mayura:v1`, code-mixed mode) to deliver
explanations in the learner's chosen language, and persists sessions with their
delivery language so history cards and Listen playback stay consistent.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai import tutor_agent
from app.ai.sarvam_client import SarvamServiceError
from app.models import Progress, QuizAttempt, TutorSession
from app.schemas.tutor import (
    TutorExplainRequest,
    TutorHistoryItem,
    TutorHistoryOut,
    TutorResponseOut,
)
from app.services.assessment_service import get_learner_or_404, latest_assessment
from app.services.roadmap_service import get_roadmap
from app.services.translation_service import (
    normalize_question_to_english,
    translate_tutor_fields,
)
from app.utils.curriculum import subtopics_for
from app.utils.languages import LANGUAGE_NAMES

logger = logging.getLogger(__name__)

HISTORY_TURNS_LIMIT = 6  # last 6 exchanges -> up to 12 messages of context


async def _recent_attempts(
    session: AsyncSession, learner_id: int, limit: int = 5
) -> list[QuizAttempt]:
    result = await session.execute(
        select(QuizAttempt)
        .where(QuizAttempt.learner_id == learner_id)
        .order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


def _summarise_attempts(attempts: list[QuizAttempt]) -> tuple[str, str]:
    if not attempts:
        return "Recent quiz scores: none yet (learner has not taken a practice quiz).", ""
    parts = [
        f"{a.topic} {a.percentage:.0f}% ({a.difficulty})" for a in reversed(attempts)
    ]
    recent_scores = "Recent quiz scores (oldest to newest): " + ", ".join(parts)

    gaps: list[str] = []
    for a in attempts[:3]:
        raw = a.misconceptions or {}
        if isinstance(raw, dict):
            for entry in raw.values():
                if isinstance(entry, dict):
                    misconception = str(entry.get("misconception") or "").strip()
                    fix = str(entry.get("fix") or "").strip()
                else:
                    misconception, fix = str(entry).strip(), ""
                if misconception and misconception not in gaps:
                    item = f"{misconception} (fix: {fix})" if fix else misconception
                    gaps.append(item)
                if len(gaps) >= 5:
                    break
        if len(gaps) >= 5:
            break
    lines: list[str] = []
    if gaps:
        lines.append(
            "Specific misconceptions diagnosed in recent quizzes (address and gently correct these if relevant): "
            + " | ".join(gaps)
        )
    for a in attempts:
        if a.calibration_feedback:
            lines.append(f"Confidence coaching note: {a.calibration_feedback}")
            break
    return recent_scores, "\n".join(lines)


def _merge_unique(*lists: list[str] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for items in lists:
        for item in items or []:
            s = str(item).strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
    return out


async def _progress_and_topic_gaps(
    session: AsyncSession, learner_id: int
) -> tuple[list[str], list[str], str]:
    result = await session.execute(
        select(Progress).where(Progress.learner_id == learner_id)
    )
    rows = list(result.scalars().all())
    strong = [r.topic for r in rows if (r.last_score or 0) >= 75]
    weak = [r.topic for r in rows if (r.last_score or 0) < 60]
    ordered = sorted(rows, key=lambda r: (r.last_score if r.last_score is not None else 0))
    summary = ", ".join(
        f"{r.topic} {int(round(r.last_score or 0))}% ({r.mastery_level})"
        for r in ordered[:8]
    )
    return strong, weak, summary


async def _prior_sessions(
    session: AsyncSession, learner_id: int, limit: int = HISTORY_TURNS_LIMIT
) -> list[TutorSession]:
    result = await session.execute(
        select(TutorSession)
        .where(TutorSession.learner_id == learner_id)
        .order_by(TutorSession.created_at.desc(), TutorSession.id.desc())
        .limit(limit)
    )
    rows = list(result.scalars().all())
    rows.reverse()  # chronological order for chat messages
    return rows


def _build_history_messages(prior: list[TutorSession]) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for s in prior:
        question = (s.question or "").strip() or f"Please explain {s.subtopic}."
        explanation = (s.explanation or "").strip()
        if not explanation:
            continue
        if len(explanation) > 1400:
            explanation = explanation[:1400].rsplit(" ", 1)[0] + "..."
        points = [str(p).strip() for p in (s.key_points or []) if str(p).strip()]
        assistant_content = explanation
        if points:
            assistant_content += "\nKey points I gave: " + "; ".join(points[:4])
        assistant_content = (
            f"(Earlier I taught '{s.subtopic}')\n" + assistant_content
        )
        messages.append({"role": "user", "content": question})
        messages.append({"role": "assistant", "content": assistant_content})
    return messages


def _assessment_summary(assessment: Any) -> str:
    if assessment is None:
        return "No initial assessment taken yet."
    return (
        f"{assessment.score}/{assessment.total_questions} correct ({assessment.percentage:.0f}%), "
        f"estimated level: {assessment.estimated_level}, "
        f"strong topics: {', '.join(assessment.strong_topics or []) or 'none identified'}, "
        f"weak topics: {', '.join(assessment.weak_topics or []) or 'none identified'}"
    )


def _roadmap_context(roadmap: Any) -> tuple[int | None, str, list[str]]:
    """Return (current_week_number, roadmap_details_text, completed_plan_topics)."""
    if not roadmap or not roadmap.weeks:
        return None, "No roadmap generated yet.", []

    weeks = sorted(roadmap.weeks, key=lambda w: w.week)
    completed_count = max(0, min(int(roadmap.completed_weeks or 0), len(weeks)))
    done_weeks = weeks[:completed_count]
    current_week = weeks[completed_count] if completed_count < len(weeks) else weeks[-1]
    upcoming = weeks[completed_count + 1 : completed_count + 3]

    def _topics_of(w: Any) -> list[str]:
        return [t.subtopic or t.name for t in w.topics if (t.subtopic or t.name)]

    completed_plan_topics: list[str] = []
    for w in done_weeks:
        completed_plan_topics.extend(_topics_of(w))

    done_desc = (
        "; ".join(f"Week {w.week} ({w.title}): {', '.join(_topics_of(w))}" for w in done_weeks)
        or "none completed yet"
    )
    upcoming_desc = (
        "; ".join(f"Week {w.week} ({w.title})" for w in upcoming) or "this is the final week"
    )
    position_note = (
        "All planned weeks are marked complete — help with revision and advanced practice."
        if completed_count >= len(weeks)
        else f"Currently working on Week {current_week.week} (next incomplete week)."
    )
    details = (
        f"Plan '{roadmap.title}', {roadmap.duration}-week plan, {completed_count} of {len(weeks)} weeks marked complete. "
        f"{position_note} Current focus week: Week {current_week.week} — {current_week.title} "
        f"(focus: {current_week.focus}; subtopics: {', '.join(_topics_of(current_week))}; "
        f"milestone: {current_week.milestone}). Focus areas: {', '.join(roadmap.focus_areas or []) or 'balanced syllabus'}. "
        f"Completed weeks: {done_desc}. Coming up next: {upcoming_desc}."
    )
    return current_week.week, details, completed_plan_topics


async def explain(
    session: AsyncSession, payload: TutorExplainRequest
) -> TutorResponseOut:
    learner = await get_learner_or_404(session, payload.learner_id)

    # 1. Gather all real learner evidence from PostgreSQL.
    progress_strong, progress_weak, progress_summary = await _progress_and_topic_gaps(
        session, learner.id
    )
    attempts = await _recent_attempts(session, learner.id)
    recent_scores, misconceptions = _summarise_attempts(attempts)

    assessment = await latest_assessment(session, learner.id)
    strong = _merge_unique(
        progress_strong, list(assessment.strong_topics) if assessment else []
    )
    weak = _merge_unique(progress_weak, list(assessment.weak_topics) if assessment else [])

    roadmap = await get_roadmap(session, learner.id)
    roadmap_week, roadmap_details, completed_plan_topics = _roadmap_context(roadmap)

    prior_sessions = await _prior_sessions(session, learner.id)
    completed_tutor_topics = _merge_unique(
        completed_plan_topics, [s.subtopic for s in reversed(prior_sessions)]
    )
    history_messages = _build_history_messages(prior_sessions)

    # 2. Resolve the subtopic to explain.
    requested = (payload.topic or "").strip()
    known = subtopics_for(learner.topic)
    match = next((s for s in known if s.lower() == requested.lower()), None)
    subtopic = match or requested or known[0]

    # 3. Language handling: translate non-Latin/Indian-language questions to
    # English for precise context reasoning (Mayura auto-detect source).
    target_language = payload.language
    original_question = (payload.question or "").strip()
    question_en = ""
    if original_question:
        question_en, detected_src = await normalize_question_to_english(original_question)
        if detected_src and detected_src != "en-IN":
            logger.info(
                "Tutor question for learner %s translated from %s to English",
                learner.id, detected_src,
            )

    preferred_language_name = LANGUAGE_NAMES.get(target_language, "English")

    # 4. Call the tutor agent (live Sarvam whenever SARVAM_API_KEY is set).
    agent_result = await tutor_agent.explain(
        name=learner.name,
        topic=learner.topic,
        subtopic=subtopic,
        level=learner.current_level,
        goal=learner.learning_goal,
        estimated_level=learner.estimated_level or (assessment.estimated_level if assessment else None),
        strong=strong,
        weak=weak,
        recent_scores=recent_scores,
        learner_question=question_en or original_question,
        roadmap_week=roadmap_week,
        self_reported_level=learner.self_reported_level,
        hours_per_week=learner.hours_per_week or 0,
        target_duration=learner.target_duration or 0,
        assessment_summary=_assessment_summary(assessment),
        misconceptions=misconceptions,
        progress_summary=progress_summary,
        completed_lessons=completed_tutor_topics,
        roadmap_details=roadmap_details,
        preferred_language_name=preferred_language_name,
        original_question=original_question,
        history=history_messages,
        difficulty_override=payload.difficulty,
    )

    body = dict(agent_result.body)
    ai_mode = agent_result.ai_mode
    model_used = agent_result.model_used
    warning = agent_result.warning
    delivered_language = "en-IN"
    translation_model_used: str | None = None

    # 5. Deliver in the selected language via Mayura (code-mixed mode).
    if target_language != "en-IN":
        try:
            body, t_model = await translate_tutor_fields(
                body, target_language=target_language
            )
            delivered_language = target_language
            translation_model_used = t_model
        except SarvamServiceError as exc:
            reason = str(exc).rstrip(".")
            logger.warning("Mayura translation to %s failed: %s", target_language, reason)
            extra = (
                f"Translation to {preferred_language_name} failed ({reason}), "
                "so this explanation is shown in English."
            )
            warning = f"{warning} {extra}" if warning else extra
        except Exception as exc:  # noqa: BLE001 - never break the tutor on translation
            logger.warning("Unexpected translation error (%s)", type(exc).__name__)
            extra = (
                f"Translation to {preferred_language_name} failed, "
                "so this explanation is shown in English."
            )
            warning = f"{warning} {extra}" if warning else extra

    logger.info(
        "Tutor explained %r for learner %s (ai_mode=%s, model=%s, language=%s, history_turns=%s)",
        subtopic, learner.id, ai_mode, model_used or "-", delivered_language, len(prior_sessions),
    )

    # 6. Persist the session so progress, history and future multi-turn context
    # all reflect what was actually taught.
    session.add(
        TutorSession(
            learner_id=learner.id,
            topic=learner.topic,
            subtopic=subtopic,
            question=payload.question or None,
            difficulty=body.get("difficulty", "medium"),
            explanation=body["explanation"],
            example=body.get("example", ""),
            key_points=body.get("key_points"),
            common_mistakes=body.get("common_mistakes"),
            follow_up_question=body.get("follow_up_question"),
            personalized_note=(body.get("personalized_note") or "")[:1200] or None,
            ai_mode=ai_mode,
            language=delivered_language,
        )
    )
    await session.commit()

    return TutorResponseOut(
        **body,
        ai_mode=ai_mode,
        language=delivered_language,
        translation_model=translation_model_used,
        model_used=model_used,
        warning=warning,
    )


async def history(
    session: AsyncSession, learner_id: int, limit: int = 15
) -> TutorHistoryOut:
    """Saved explanations for a learner, newest first."""
    result = await session.execute(
        select(TutorSession)
        .where(TutorSession.learner_id == learner_id)
        .order_by(TutorSession.created_at.desc())
        .limit(limit)
    )
    rows = result.scalars().all()
    return TutorHistoryOut(
        sessions=[
            TutorHistoryItem(
                id=s.id,
                topic=s.topic,
                subtopic=s.subtopic,
                difficulty=s.difficulty,  # type: ignore[arg-type]
                explanation=s.explanation,
                example=s.example,
                key_points=s.key_points or [],
                common_mistakes=s.common_mistakes or [],
                ai_mode=s.ai_mode or "offline",  # type: ignore[arg-type]
                language=getattr(s, "language", None) or "en-IN",
                created_at=s.created_at,
            )
            for s in rows
        ]
    )
