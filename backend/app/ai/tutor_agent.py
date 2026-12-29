"""Tutor agent: produces level-appropriate, context-aware explanations.

Never behaves like a generic chatbot: the learner profile, weak topics, recent
scores and roadmap position are all injected into the prompt, and the offline
path applies the same adaptation rules.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.ai import prompts
from app.ai.demo_content import TUTOR_BANK
from app.ai.llm_service import generate_json_or_none
from app.ai.sarvam_client import SarvamServiceError, chat_completion
from app.core.config import settings
from app.utils.curriculum import display_name, subtopics_for
from app.utils.helpers import safe_json_loads, strip_code_fence

logger = logging.getLogger(__name__)


@dataclass
class TutorAgentResult:
    body: dict[str, Any]
    ai_mode: str
    model_used: str | None = None
    warning: str | None = None

# Word budget per level keeps explanations appropriately sized.
DEPTH = {
    "beginner": {
        "explanation": "2-3 short paragraphs, everyday language, one analogy",
        "example": "one very concrete everyday example, no code",
        "points": 3,
        "mistakes": 2,
    },
    "intermediate": {
        "explanation": "3-4 paragraphs, technical terms, mention the mechanism",
        "example": "one worked practical example, short code snippet is welcome",
        "points": 4,
        "mistakes": 3,
    },
    "advanced": {
        "explanation": "4-5 paragraphs, include the mathematics and assumptions",
        "example": "one advanced or production-scale example, include trade-offs",
        "points": 5,
        "mistakes": 3,
    },
}

_FOLLOW_UPS = {
    "beginner": "Can you explain in one sentence why that matters in a real project?",
    "intermediate": "Would you use this approach for a tabular dataset of 100k rows? Why?",
    "advanced": "What breaks down with this approach at scale, and what would you use instead?",
}


def _normalise(payload: dict[str, Any], level: str) -> dict[str, Any] | None:
    explanation = str(payload.get("explanation", "")).strip()
    example = str(payload.get("example", "")).strip()
    if not explanation:
        return None

    depth = DEPTH.get(level, DEPTH["beginner"])
    points = [str(p).strip() for p in (payload.get("key_points") or []) if str(p).strip()]
    mistakes = [
        str(m).strip() for m in (payload.get("common_mistakes") or []) if str(m).strip()
    ]

    return {
        "explanation": explanation,
        "example": example or "See the explanation above for a worked example.",
        "key_points": points[: depth["points"]] or ["Review the explanation above."],
        "common_mistakes": mistakes[: depth["mistakes"]]
        or ["Skipping the fundamentals and jumping to advanced usage."],
        "follow_up_question": str(payload.get("follow_up_question", "")).strip()
        or _FOLLOW_UPS.get(level, _FOLLOW_UPS["beginner"]),
    }


def _bank_body(
    *,
    banked: dict[str, Any],
    topic: str,
    subtopic: str,
    level: str,
    goal: str,
    strong: list[str],
    weak: list[str],
    learner_question: str,
) -> dict[str, Any]:
    """Build an offline tutor response from the curated per-topic bank.

    Personalisation is layered on top of the bank: weak/strong framing, the
    learner's goal, and a direct answer to their specific question. Bank content
    is written at a solid default depth; the learner's level only picks the
    difficulty label so the UI badge stays honest.
    """
    is_weak = subtopic.lower() in {w.lower() for w in weak}
    is_strong = subtopic.lower() in {s.lower() for s in strong}
    topic_name = display_name(topic)

    gap_note = (
        "This is one of your weak areas, so take it slowly and re-run the example yourself."
        if is_weak
        else (
            "You already scored well here, so treat this as a refresher that focuses on the details you may have glossed over."
            if is_strong
            else "This is new ground for you, so the explanation deliberately starts from first principles."
        )
    )
    goal_note = {
        "placement": "Interviewers ask about this often, so it is worth memorising cleanly.",
        "interview": "This is a favourite interview question - practise saying it out loud.",
        "academic": "This maps directly to the standard syllabus, so focus on the precise definition.",
        "project": "You will use this in a project, so keep the implementation detail in mind.",
        "general": "Build the intuition first, then formalise it.",
    }[goal]

    answer = ""
    if learner_question:
        answer = (
            f"\n\n**On your question** — {learner_question.strip()}.\n"
            f"Applied to **{subtopic}**: run the worked example above with your own numbers and "
            f"check the result against the formula by hand once. If it does not match, either the "
            f"assumptions (e.g. independence or scaling) are violated or a step is glossing over a "
            f"term you can pinpoint — that is exactly the place to stop and ask again."
        )

    return {
        "topic": subtopic,
        "explanation": (
            f"{banked['explanation']}\n\n**How this applies to you.** {gap_note} {goal_note}{answer}"
        ),
        "example": banked["example"],
        "key_points": list(banked["key_points"]),
        "common_mistakes": list(banked["common_mistakes"]),
        "follow_up_question": banked.get("follow_up_question") or _FOLLOW_UPS.get(
            level, _FOLLOW_UPS["beginner"]
        ),
        "difficulty": {"beginner": "easy", "intermediate": "medium"}.get(
            level, "hard"
        ),
        "personalized_note": f"{gap_note} {goal_note}",
    }


def _demo_body(
    *,
    name: str,
    topic: str,
    subtopic: str,
    level: str,
    goal: str,
    strong: list[str],
    weak: list[str],
    learner_question: str,
) -> dict[str, Any]:
    """Offline explanation that still varies meaningfully by learner."""
    banked = TUTOR_BANK.get(subtopic.strip().lower())
    if banked is not None:
        return _bank_body(
            banked=banked,
            topic=topic,
            subtopic=subtopic,
            level=level,
            goal=goal,
            strong=strong,
            weak=weak,
            learner_question=learner_question,
        )

    is_weak = subtopic.lower() in {w.lower() for w in weak}
    is_strong = subtopic.lower() in {s.lower() for s in strong}
    topic_name = display_name(topic)
    gap_note = (
        f"This is one of your weak areas, so take it slowly and re-run the example yourself."
        if is_weak
        else (
            f"You already scored well here, so this is a refresher that focuses on the details you may have glossed over."
            if is_strong
            else "This is new ground for you, so the explanation starts from first principles."
        )
    )
    goal_note = {
        "placement": "Interviewers ask about this often, so it is worth memorising cleanly.",
        "interview": "This is a favourite interview question - practise saying it out loud.",
        "academic": "This maps directly to the standard syllabus, so focus on the precise definition.",
        "project": "You will use this in a project, so keep the implementation detail in mind.",
        "general": "Build the intuition first, then formalise it.",
    }[goal]

    if level == "beginner":
        explanation = (
            f"**{subtopic}** is one of the building blocks of {topic_name}. "
            f"Think of {topic_name} as learning to make decisions from examples, and {subtopic} "
            f"is the part that helps you make sense of those examples.\n\n"
            f"Here is the simple version: {subtopic} helps the computer spot a pattern in the data you give it, "
            f"and then use that pattern to guess what will happen next time. "
            f"A good analogy is a shopkeeper who has seen thousands of customers. They do not memorise every person, "
            f"but they notice patterns — tall people buy this, people on Fridays buy that — and predict accordingly.\n\n"
            f"The key idea to hold onto: you feed in data, the algorithm finds the pattern for you, "
            f"and you check whether the pattern is actually useful on data it has not seen before.\n\n"
            f"{gap_note}"
        )
        example = (
            f"Imagine you want to predict whether an email is spam. You already know "
            f"{subtopic}, so you can describe what makes spam different — certain words, "
            f"too many links, an urgent tone. You show the computer a few thousand labelled emails "
            f"and it learns that pattern on its own. When a new email arrives, it applies what it learned. "
            f"Now imagine the very first email it ever sees mentions 'free money' — same pattern, same prediction. "
            f"That is {subtopic} in action with no mathematics at all."
        )
        key_points = [
            f"{subtopic} is a step inside the wider {topic_name} workflow.",
            "It works by finding patterns in examples you already have.",
            "We always test on unseen data to check the pattern is real, not memorised.",
        ]
        mistakes = [
            "Skipping straight to code before understanding what the step is for.",
            "Judging the method by how well it fits the data it was trained on.",
        ]
        difficulty = "easy"

    elif level == "intermediate":
        explanation = (
            f"### {subtopic} in {topic_name}\n\n"
            f"{subtopic} sits between raw data and a usable model. Mechanically, it takes "
            f"features X and a target y and learns a function f that maps one to the other. "
            f"The key distinction is what happens to the parameters during fitting: in {subtopic} "
            f"the objective is minimised directly over that parameter space rather than approximated.\n\n"
            f"Three things to keep in mind:\n"
            f"- **Assumptions**: it performs best when features are on comparable scales and roughly independent.\n"
            f"- **Diagnostics**: check residuals (for regression) or the confusion matrix (for classification) before trusting it.\n"
            f"- **Capacity control**: depth, regularisation strength or K determine how complex the fit is allowed to become.\n\n"
            f"{gap_note} {goal_note}"
        )
        example = (
            f"Worked example: predicting house prices.\n"
            f"```python\n"
            f"X = df[['area', 'rooms', 'location_score']]\n"
            f"y = df['price']\n\n"
            f"from sklearn.model_selection import train_test_split\n"
            f"from sklearn.pipeline import make_pipeline\n"
            f"from sklearn.preprocessing import StandardScaler\n\n"
            f"X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42)\n"
            f"model = make_pipeline(StandardScaler(), LinearRegression())\n"
            f"model.fit(X_tr, y_tr)\n"
            f"print(model.score(X_te, y_te))  # R^2 on unseen data\n"
            f"```\n"
            f"Scaling matters because `area` is measured in square feet while `rooms` is a small integer — "
            f"without the scaler the larger-magnitude feature dominates the fit."
        )
        key_points = [
            f"{subtopic} optimises a parameterised objective over features X to predict target y.",
            "Feature scaling and assumption checks materially change the result.",
            f"Validate on a held-out split, not the training set — that is how {subtopic} is judged.",
        ]
        mistakes = [
            "Reporting training accuracy as if it were generalisation performance.",
            "Fitting preprocessing on the full dataset instead of only the training fold.",
            "Ignoring class imbalance when choosing an evaluation metric.",
        ]
        difficulty = "medium"

    else:
        explanation = (
            f"## {subtopic} — technical treatment\n\n"
            f"At the level of formulation, {subtopic} optimises\n\n"
            f"$$\\theta^* = \\arg\\min_\\theta \\; \\mathcal{{L}}(\\theta; X, y) + \\lambda \\Omega(\\theta)$$\n\n"
            f"where $\\mathcal{{L}}$ is the empirical loss, $\\Omega$ a regulariser, and $\\lambda$ the "
            f"regularisation strength traded off against fit.\n\n"
            f"**Statistical properties.** Consistency requires the hypothesis class to be "
            f"well-specified or the loss to be quasi-convex; otherwise the estimator converges to a "
            f"projection onto the reachable set rather than the true minimiser.\n\n"
            f"**Complexity.** Compute is $O(n \\cdot d \\cdot k)$ for $n$ samples, $d$ dimensions and "
            f"$k$ iterations, with memory typically $O(n \\cdot d)$.\n\n"
            f"**Failure modes.** Distribution shift between train and serve violates the i.i.d. assumption; "
            f"catastrophic forgetting occurs when updates are replayed non-stationarily; and leakage through "
            f"preprocessing fitted on the full dataset inflates generalisation estimates.\n\n"
            f"{gap_note} {goal_note}"
        )
        example = (
            "Production-scale scenario: streaming demand forecasting where labels arrive with a 14-day lag.\n"
            "The naive approach regresses on raw lags and silently leaks, because the rolling-window feature "
            "is computed over the full series before splitting. The correct pipeline fits the transformer on "
            "the training window only:\n"
            "```python\n"
            "scaler = StandardScaler().fit(X_train)      # fitted on train only\n"
            "X_train_t = scaler.transform(X_train)\n"
            "X_test_t  = scaler.transform(X_test)        # same transform reused\n"
            "```\n"
            "Latency then becomes the binding constraint: batch scoring at 50 ms/request caps throughput "
            "near 20 req/s, which motivates switching to an incremental update rule."
        )
        key_points = [
            f"The objective couples data fit $\\mathcal{{L}}$ with a regulariser $\\lambda\\Omega(\\theta)$.",
            "Assumptions and failure modes matter more than hyperparameter defaults at this level.",
            "Any preprocessing must be fitted inside the training fold to avoid leakage.",
            "Evaluate stability across seeds, not a single lucky split.",
        ]
        mistakes = [
            "Reporting a single-split score with no variance estimate.",
            "Fitting scalers or encoders on the full dataset before splitting.",
            "Ignoring label lag in streaming setups, which leaks future information.",
        ]
        difficulty = "hard"

    if learner_question:
        explanation += (
            f"\n\n**On your question** — {learner_question} — the short answer is that it "
            f"depends on the data size and the cost of errors, so start with the simplest version "
            f"of {subtopic} that answers the question, then optimise only if measurement shows it matters."
        )

    return {
        "topic": subtopic,
        "explanation": explanation,
        "example": example,
        "key_points": key_points,
        "common_mistakes": mistakes,
        "follow_up_question": _FOLLOW_UPS.get(level, _FOLLOW_UPS["beginner"]),
        "difficulty": difficulty,
        "personalized_note": f"{gap_note} {goal_note}",
    }


_LEVEL_DIFFICULTY = {"beginner": "easy", "intermediate": "medium", "advanced": "hard"}


def _build_sarvam_context(
    *,
    name: str,
    topic: str,
    subtopic: str,
    level: str,
    self_reported_level: str | None,
    estimated_level: str | None,
    goal: str,
    hours_per_week: float,
    target_duration: int,
    strong: list[str],
    weak: list[str],
    assessment_summary: str,
    recent_scores: str,
    misconceptions: str,
    progress_summary: str,
    completed_lessons: list[str],
    roadmap_week: int | None,
    roadmap_details: str,
    preferred_language_name: str,
) -> str:
    depth = DEPTH.get(level, DEPTH["beginner"])
    lines = [
        "=== LEARNER CONTEXT (real recorded evidence — use it, never ignore it) ===",
        f"Name: {name}",
        f"Subject being learned: {display_name(topic)}",
        f"Effective current level: {level} (use THIS level for depth)",
    ]
    if self_reported_level and self_reported_level != level:
        lines.append(
            f"Originally self-reported level: {self_reported_level} (measured evidence moved them to {level})"
        )
    if estimated_level:
        lines.append(f"Assessment-estimated level: {estimated_level}")
    lines.append(f"Learning goal: {goal} ({prompts.GOAL_FRAMING.get(goal, prompts.GOAL_FRAMING['general'])})")
    if hours_per_week or target_duration:
        lines.append(
            f"Study commitment: {hours_per_week:g} hours/week over {target_duration} target weeks"
        )
    lines.append(f"Level style rule: {prompts.LEVEL_STYLE.get(level, prompts.LEVEL_STYLE['beginner'])}")
    lines.append(f"Depth budget: explanation = {depth['explanation']}; example = {depth['example']}; {depth['points']} key_points; {depth['mistakes']} common_mistakes.")
    lines.append("")

    if assessment_summary:
        lines.append(f"Initial assessment: {assessment_summary}")
    if weak:
        lines.append(f"Knowledge gaps (weak topics): {', '.join(weak[:8])}")
    if strong:
        lines.append(f"Strong topics already mastered: {', '.join(strong[:8])}")
    if recent_scores:
        lines.append(recent_scores)
    if misconceptions:
        lines.append(misconceptions)
    if progress_summary:
        lines.append(f"Mastery by subtopic: {progress_summary}")
    lines.append("")

    if roadmap_details:
        lines.append(f"Roadmap progress: {roadmap_details}")
    elif roadmap_week:
        lines.append(f"Roadmap position: Week {roadmap_week}")
    if completed_lessons:
        lines.append(
            f"Lessons already completed (do not re-explain from scratch): {', '.join(completed_lessons[:12])}"
        )
    lines.append("")
    lines.append(f"Current focus topic / subtopic: {subtopic}")
    lines.append(
        f"Learner's preferred delivery language: {preferred_language_name} "
        "(our translation layer handles delivery — you MUST still write every JSON field value in English)."
    )
    return "\n".join(lines)


async def _explain_with_sarvam(
    *,
    topic: str,
    subtopic: str,
    level: str,
    goal: str,
    strong: list[str],
    weak: list[str],
    learner_question: str,
    difficulty_override: str | None,
    context_text: str,
    history: list[dict[str, str]],
) -> TutorAgentResult:
    depth = DEPTH.get(level, DEPTH["beginner"])
    system_prompt = (
        f"{prompts.SARVAM_TUTOR_SYSTEM}\n\n"
        f"STRICT DEPTH LIMITS FOR THIS {level.upper()} LEARNER:\n"
        f"- explanation: {depth['explanation']}\n"
        f"- example: {depth['example']}\n"
        f"- key_points: at most {depth['points']} items\n"
        f"- common_mistakes: at most {depth['mistakes']} items"
    )
    user_turn = (
        f"{context_text}\n\n"
        f"=== LEARNER'S CURRENT MESSAGE ===\n"
        f"{learner_question or f'Explain {subtopic} for me at my current level, building on my roadmap and weak areas.'}\n\n"
        "Respond with the strict JSON object only. Write EVERY field value in English, "
        "even if earlier conversation turns appear in another language."
    )
    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for turn in history[-10:]:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    # Guarantee alternating roles before the new user turn.
    if messages[-1]["role"] == "user":
        messages.append(
            {
                "role": "assistant",
                "content": '{"explanation": "Noted.", "example": "", "key_points": [], "common_mistakes": [], "follow_up_question": ""}',
            }
        )
    messages.append({"role": "user", "content": user_turn})

    model = (settings.sarvam_model or "sarvam-105b").strip()
    reasoning = "none" if model == "sarvam-105b" else None
    try:
        result = await chat_completion(
            messages,
            model=model,
            temperature=0.4,
            max_tokens=3500,
            reasoning_effort=reasoning,
            response_format={"type": "json_object"},
        )
    except SarvamServiceError as exc:
        logger.warning("Live Sarvam tutor call failed: %s", exc)
        reason = str(exc).rstrip(".")
        body = _fallback_demo(
            subtopic=subtopic,
            topic=topic or "this subject",
            level=level,
            goal=goal,
            strong=strong,
            weak=weak,
            learner_question=learner_question,
            difficulty_override=difficulty_override,
        )
        return TutorAgentResult(
            body=body,
            ai_mode="offline",
            warning=f"Live Sarvam tutor is currently unavailable ({reason}). Showing curated offline content for this question. Try again in a moment.",
        )

    parsed = safe_json_loads(strip_code_fence(result.content))
    normalised = _normalise(parsed, level) if isinstance(parsed, dict) else None
    if not normalised:
        logger.warning("Sarvam tutor returned non-conforming JSON; using offline bank.")
        body = _fallback_demo(
            subtopic=subtopic,
            topic=topic or "this subject",
            level=level,
            goal=goal,
            strong=strong,
            weak=weak,
            learner_question=learner_question,
            difficulty_override=difficulty_override,
        )
        return TutorAgentResult(
            body=body,
            ai_mode="offline",
            warning="Sarvam returned an incomplete response for this question, so curated offline content is shown. Please retry.",
        )

    difficulty = (
        difficulty_override
        if difficulty_override in ("easy", "medium", "hard")
        else _LEVEL_DIFFICULTY.get(level, "medium")
    )
    return TutorAgentResult(
        body={
            "topic": subtopic,
            **normalised,
            "difficulty": difficulty,
            "personalized_note": _personalized_note(level, strong, weak, goal),
        },
        ai_mode="live",
        model_used=result.model,
    )


def _fallback_demo(
    *,
    subtopic: str,
    topic: str,
    level: str,
    goal: str,
    strong: list[str],
    weak: list[str],
    learner_question: str,
    difficulty_override: str | None = None,
) -> dict[str, Any]:
    body = _demo_body(
        name="learner",
        topic=topic,
        subtopic=subtopic,
        level=level,
        goal=goal,
        strong=strong,
        weak=weak,
        learner_question=learner_question,
    )
    if difficulty_override in ("easy", "medium", "hard"):
        body["difficulty"] = difficulty_override
    return body


async def explain(
    *,
    name: str,
    topic: str,
    subtopic: str,
    level: str,
    goal: str,
    estimated_level: str | None,
    strong: list[str],
    weak: list[str],
    recent_scores: str,
    learner_question: str,
    roadmap_week: int | None,
    self_reported_level: str | None = None,
    hours_per_week: float = 0,
    target_duration: int = 0,
    assessment_summary: str = "",
    misconceptions: str = "",
    progress_summary: str = "",
    completed_lessons: list[str] | None = None,
    roadmap_details: str = "",
    preferred_language_name: str = "English",
    original_question: str = "",
    history: list[dict[str, str]] | None = None,
    difficulty_override: str | None = None,
) -> TutorAgentResult:
    """Produce a context-aware tutor explanation. Prefers live Sarvam."""
    if not subtopic:
        subtopic = subtopics_for(topic)[0]

    if settings.tutor_uses_sarvam:
        context_text = _build_sarvam_context(
            name=name,
            topic=topic,
            subtopic=subtopic,
            level=level,
            self_reported_level=self_reported_level,
            estimated_level=estimated_level,
            goal=goal,
            hours_per_week=hours_per_week,
            target_duration=target_duration,
            strong=strong,
            weak=weak,
            assessment_summary=assessment_summary,
            recent_scores=recent_scores,
            misconceptions=misconceptions,
            progress_summary=progress_summary,
            completed_lessons=completed_lessons or [],
            roadmap_week=roadmap_week,
            roadmap_details=roadmap_details,
            preferred_language_name=preferred_language_name,
        )
        question_for_model = learner_question
        if original_question and original_question.strip() != learner_question.strip():
            question_for_model = (
                f"{learner_question}\n"
                f"(Learner's original wording: \"{original_question.strip()}\")"
            )
        return await _explain_with_sarvam(
            topic=topic,
            subtopic=subtopic,
            level=level,
            goal=goal,
            strong=strong,
            weak=weak,
            learner_question=question_for_model,
            difficulty_override=difficulty_override,
            context_text=context_text,
            history=history or [],
        )

    payload = await generate_json_or_none(
        prompts.TUTOR_SYSTEM,
        prompts.tutor_prompt(
            name=name,
            topic=topic,
            subtopic=subtopic,
            level=level,
            goal=goal,
            estimated_level=estimated_level,
            strong=strong,
            weak=weak,
            recent_scores=recent_scores,
            learner_question=learner_question,
            roadmap_week=roadmap_week,
            hours_per_week=hours_per_week,
            target_duration=target_duration,
        ),
    )

    if payload:
        body = _normalise(payload, level)
        if body:
            return TutorAgentResult(
                body={
                    "topic": subtopic,
                    **body,
                    "difficulty": difficulty_override
                    if difficulty_override in ("easy", "medium", "hard")
                    else _LEVEL_DIFFICULTY.get(level, "medium"),
                    "personalized_note": _personalized_note(level, strong, weak, goal),
                },
                ai_mode="live",
                model_used=settings.resolved_model,
            )

    if settings.ai_enabled:
        logger.info("Tutor explanation fell back to offline content.")
    return TutorAgentResult(
        body=_fallback_demo(
            subtopic=subtopic,
            topic=topic,
            level=level,
            goal=goal,
            strong=strong,
            weak=weak,
            learner_question=learner_question,
            difficulty_override=difficulty_override,
        ),
        ai_mode="offline",
    )


def _personalized_note(level: str, strong: list[str], weak: list[str], goal: str) -> str:
    bits = []
    if weak:
        bits.append(f"Targeting your weak area: {', '.join(weak[:2])}.")
    if strong:
        bits.append(f"Building on what you already know: {', '.join(strong[:2])}.")
    bits.append(f"Written at {level} depth.")
    bits.append(
        {
            "placement": "Framed for placement preparation.",
            "interview": "Framed for interview preparation.",
            "academic": "Framed for syllabus coverage.",
            "project": "Framed for project building.",
            "general": "Framed for steady self-study.",
        }[goal]
    )
    return " ".join(bits)
