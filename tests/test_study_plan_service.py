from __future__ import annotations

import unittest
from typing import Any, cast

from app.services.study_plan_service import StudyPlanContext, StudyPlanService


class _FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class _FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content: str) -> None:
        self.choices = [_FakeChoice(content)]


class _FakeCompletions:
    def __init__(self, content: str) -> None:
        self._content = content

    async def create(self, **_: object) -> _FakeResponse:
        return _FakeResponse(self._content)


class _FakeChat:
    def __init__(self, content: str) -> None:
        self.completions = _FakeCompletions(content)


class _FakeClient:
    def __init__(self, content: str) -> None:
        self.chat = _FakeChat(content)


class StudyPlanServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.context = StudyPlanContext(
            final_ability=0.62,
            hardest_correct_difficulty=0.74,
            topics_missed_most=["Algebra", "Reading Comprehension"],
            weak_tags=["inequalities", "context clues", "inference"],
        )

    async def test_missing_key_returns_unavailable_status(self) -> None:
        service = StudyPlanService(api_key=None, model="test-model")

        result = await service.generate_plan(self.context)

        self.assertEqual(result.status, "unavailable")
        self.assertIsNone(result.plan)

    async def test_malformed_llm_output_uses_fallback_plan(self) -> None:
        service = StudyPlanService(api_key=None, model="test-model")
        service._dependency_available = True
        service._client = cast(
            Any,
            _FakeClient("Keep studying consistently and review mistakes."),
        )

        result = await service.generate_plan(self.context)

        self.assertEqual(result.status, "fallback")
        self.assertIsNotNone(result.plan)
        plan = result.plan or ""
        self.assertIn("1.", plan)
        self.assertIn("Algebra", plan)

    async def test_generic_numbered_plan_without_context_uses_fallback(self) -> None:
        service = StudyPlanService(api_key=None, model="test-model")
        service._dependency_available = True
        service._client = cast(
            Any,
            _FakeClient(
                "1. Study every day.\n2. Practice timed sets.\n3. Review mistakes weekly."
            ),
        )

        result = await service.generate_plan(self.context)

        self.assertEqual(result.status, "fallback")
        plan = result.plan or ""
        self.assertIn("inequalities", plan)


if __name__ == "__main__":
    unittest.main()
