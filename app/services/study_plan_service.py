from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover - optional dependency fallback
    AsyncOpenAI = None


@dataclass(slots=True)
class StudyPlanContext:
    final_ability: float
    hardest_correct_difficulty: float | None
    topics_missed_most: Sequence[str]
    weak_tags: Sequence[str]


@dataclass(slots=True)
class StudyPlanResult:
    plan: str | None
    status: str
    note: str | None = None


class StudyPlanService:
    def __init__(self, api_key: str | None, model: str) -> None:
        self.model = model
        self._client = AsyncOpenAI(api_key=api_key) if api_key and AsyncOpenAI else None
        self._dependency_available = AsyncOpenAI is not None

    async def generate_plan(self, context: StudyPlanContext) -> StudyPlanResult:
        if not self._dependency_available:
            return StudyPlanResult(
                plan=None,
                status="unavailable",
                note="The OpenAI package is not installed. Returning summary without a study plan.",
            )

        if self._client is None:
            return StudyPlanResult(
                plan=None,
                status="unavailable",
                note="OPENAI_API_KEY is not configured. Returning summary without a study plan.",
            )

        prompt = self._build_prompt(context)

        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                temperature=0.4,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are an academic coach. Write exactly three short, actionable "
                            "study steps for a GRE-style student."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            )
        except Exception:
            return StudyPlanResult(
                plan=None,
                status="error",
                note="OpenAI request failed. Check the API key, network, and selected model.",
            )

        plan = response.choices[0].message.content if response.choices else None
        cleaned_plan = plan.strip() if plan else None
        if not cleaned_plan:
            return StudyPlanResult(
                plan=None,
                status="error",
                note="OpenAI returned an empty study plan.",
            )

        if not self._is_valid_plan(cleaned_plan, context):
            return StudyPlanResult(
                plan=self._build_fallback_plan(context),
                status="fallback",
                note="OpenAI returned a malformed study plan, so a deterministic fallback plan was used.",
            )

        return StudyPlanResult(plan=cleaned_plan, status="generated")

    def _build_prompt(self, context: StudyPlanContext) -> str:
        hardest_correct = (
            f"{context.hardest_correct_difficulty:.2f}"
            if context.hardest_correct_difficulty is not None
            else "No correct answers recorded"
        )
        missed_topics = ", ".join(context.topics_missed_most) or "None"
        weak_tags = ", ".join(context.weak_tags) or "None"

        return (
            "A student completed an adaptive GRE-style diagnostic.\n\n"
            f"Performance summary:\n"
            f"- Final ability estimate: {context.final_ability:.2f}\n"
            f"- Hardest difficulty answered correctly: {hardest_correct}\n"
            f"- Topics missed most: {missed_topics}\n"
            f"- Weak tags: {weak_tags}\n\n"
            "Generate a concise 3-step study plan. Number the steps 1 through 3. Each step must include what to focus on, "
            "how to practice, and what success looks like. Keep the full answer under 180 words."
        )

    def _is_valid_plan(self, plan: str, context: StudyPlanContext) -> bool:
        if len(plan.split()) > 180:
            return False

        numbered_steps = re.findall(r"(?:^|\n)\s*(?:[123][\).]|Step\s+[123]:)", plan)
        if len(numbered_steps) != 3:
            return False

        return self._is_context_anchored(plan, context)

    def _is_context_anchored(self, plan: str, context: StudyPlanContext) -> bool:
        normalized_plan = plan.lower()
        keywords = [
            keyword.lower()
            for keyword in [*context.topics_missed_most, *context.weak_tags]
        ]
        if any(keyword and keyword in normalized_plan for keyword in keywords):
            return True

        if keywords:
            return False

        return "ability" in normalized_plan or "difficulty" in normalized_plan

    def _build_fallback_plan(self, context: StudyPlanContext) -> str:
        topic_focus = (
            context.topics_missed_most[0]
            if context.topics_missed_most
            else "your weakest GRE topic"
        )
        tag_focus = (
            ", ".join(context.weak_tags[:2]) or "the concepts you missed most often"
        )

        return (
            f"1. Focus on {topic_focus}. Practice 8-10 timed questions on that area and review every miss. Success looks like explaining why each wrong choice is wrong.\n"
            f"2. Target {tag_focus}. Drill those concepts in short sets, then redo missed items without notes. Success looks like fewer repeated mistakes across two straight practice sets.\n"
            f"3. Build from your current ability level of {context.final_ability:.2f}. Mix medium questions with a few harder ones each session. Success looks like steady accuracy before pushing difficulty up again."
        )
