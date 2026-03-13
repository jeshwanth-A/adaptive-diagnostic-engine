from __future__ import annotations

import unittest
from typing import Any, cast

from fastapi import HTTPException

from app.config import Settings
from app.models.question import QuestionDocument
from app.models.session import SessionDocument
from app.schemas.requests import SubmitAnswerRequest
from app.services.adaptive_engine import AdaptiveEngine
from app.services.session_service import SessionService
from app.services.study_plan_service import StudyPlanService


class InMemoryQuestionRepository:
    def __init__(self, questions: list[QuestionDocument]) -> None:
        self.questions = {question.id or "": question for question in questions}

    async def count(self) -> int:
        return len(self.questions)

    async def get_by_id(self, question_id: str) -> QuestionDocument | None:
        return self.questions.get(question_id)

    async def list_unanswered(
        self, answered_question_ids: list[str]
    ) -> list[QuestionDocument]:
        answered = set(answered_question_ids)
        return [
            question
            for question_id, question in self.questions.items()
            if question_id not in answered
        ]


class ShrinkingQuestionRepository(InMemoryQuestionRepository):
    def __init__(self, questions: list[QuestionDocument]) -> None:
        super().__init__(questions)
        self._unanswered_calls = 0

    async def list_unanswered(
        self,
        answered_question_ids: list[str],
    ) -> list[QuestionDocument]:
        self._unanswered_calls += 1
        if self._unanswered_calls >= 3:
            return []

        return await super().list_unanswered(answered_question_ids)


class InMemorySessionRepository:
    def __init__(self) -> None:
        self.sessions: dict[str, SessionDocument] = {}
        self.counter = 0

    async def create(self, session: SessionDocument) -> SessionDocument:
        self.counter += 1
        created = session.model_copy(
            update={"id": f"session-{self.counter}"}, deep=True
        )
        self.sessions[created.id or ""] = created
        return created.model_copy(deep=True)

    async def get_by_id(self, session_id: str) -> SessionDocument | None:
        session = self.sessions.get(session_id)
        return session.model_copy(deep=True) if session else None

    async def save(self, session: SessionDocument) -> SessionDocument:
        updated = session.model_copy(update={"version": session.version + 1}, deep=True)
        self.sessions[updated.id or ""] = updated
        return updated.model_copy(deep=True)


class SessionServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.questions = [
            QuestionDocument(
                id="q-medium",
                prompt="Medium algebra question",
                options=["A. 1", "B. 2", "C. 3", "D. 4"],
                correct_answer="B",
                difficulty=0.5,
                topic="Algebra",
                tags=["linear equations"],
            ),
            QuestionDocument(
                id="q-hard",
                prompt="Hard geometry question",
                options=["A. 5", "B. 6", "C. 7", "D. 8"],
                correct_answer="C",
                difficulty=0.8,
                topic="Geometry",
                tags=["triangles"],
            ),
            QuestionDocument(
                id="q-easy",
                prompt="Easy vocabulary question",
                options=["A. calm", "B. loud", "C. brief", "D. harsh"],
                correct_answer="A",
                difficulty=0.2,
                topic="Vocabulary",
                tags=["word meaning"],
            ),
        ]
        self.settings = Settings.model_validate(
            {
                "MINIMUM_SEED_QUESTIONS": 3,
                "SESSION_QUESTION_LIMIT": 2,
                "OPENAI_API_KEY": None,
            }
        )
        self.service = SessionService(
            question_repository=cast(Any, InMemoryQuestionRepository(self.questions)),
            session_repository=cast(Any, InMemorySessionRepository()),
            adaptive_engine=AdaptiveEngine(0.1, 1.0, 0.15),
            study_plan_service=StudyPlanService(api_key=None, model="test-model"),
            settings=self.settings,
        )

    async def test_full_session_flow_records_useful_results(self) -> None:
        created = await self.service.create_session()
        self.assertEqual(created.current_ability, 0.5)

        first_question = await self.service.get_next_question(created.session_id)
        self.assertIsNotNone(first_question.question)
        served_first_question = cast(Any, first_question.question)
        self.assertEqual(served_first_question.question_id, "q-medium")

        first_submit = await self.service.submit_answer(
            created.session_id,
            SubmitAnswerRequest(question_id="q-medium", selected_answer="B"),
        )
        self.assertGreater(first_submit.ability_after, first_submit.ability_before)
        self.assertFalse(first_submit.completed)

        second_question = await self.service.get_next_question(created.session_id)
        self.assertIsNotNone(second_question.question)
        served_second_question = cast(Any, second_question.question)
        self.assertEqual(served_second_question.question_id, "q-hard")

        second_submit = await self.service.submit_answer(
            created.session_id,
            SubmitAnswerRequest(question_id="q-hard", selected_answer="A"),
        )
        self.assertTrue(second_submit.completed)

        results = await self.service.get_results(created.session_id)
        self.assertEqual(results.completion_reason, "question_limit_reached")
        self.assertEqual(results.correct_answers, 1)
        self.assertEqual(results.incorrect_answers, 1)
        self.assertEqual(results.accuracy, 0.5)
        self.assertEqual(results.hardest_correct_difficulty, 0.5)
        self.assertEqual(results.study_plan_status, "unavailable")
        self.assertEqual(len(results.responses), 2)
        self.assertEqual(results.responses[0].prompt, "Medium algebra question")
        self.assertEqual(results.responses[1].correct_answer, "C")
        self.assertTrue(results.responses[1].answered_at)

    async def test_results_are_blocked_until_completion(self) -> None:
        created = await self.service.create_session()

        with self.assertRaises(HTTPException) as context:
            await self.service.get_results(created.session_id)

        self.assertEqual(context.exception.status_code, 400)

    async def test_duplicate_answer_is_rejected(self) -> None:
        created = await self.service.create_session()
        await self.service.submit_answer(
            created.session_id,
            SubmitAnswerRequest(question_id="q-medium", selected_answer="B"),
        )

        with self.assertRaises(HTTPException) as context:
            await self.service.submit_answer(
                created.session_id,
                SubmitAnswerRequest(question_id="q-medium", selected_answer="B"),
            )

        self.assertEqual(context.exception.status_code, 400)

    async def test_question_bank_exhaustion_completes_session_cleanly(self) -> None:
        service = SessionService(
            question_repository=cast(Any, ShrinkingQuestionRepository(self.questions)),
            session_repository=cast(Any, InMemorySessionRepository()),
            adaptive_engine=AdaptiveEngine(0.1, 1.0, 0.15),
            study_plan_service=StudyPlanService(api_key=None, model="test-model"),
            settings=self.settings,
        )

        created = await service.create_session()
        next_question = await service.get_next_question(created.session_id)
        self.assertIsNotNone(next_question.question)
        served_question = cast(Any, next_question.question)

        submit = await service.submit_answer(
            created.session_id,
            SubmitAnswerRequest(
                question_id=served_question.question_id,
                selected_answer="B",
            ),
        )

        self.assertTrue(submit.completed)
        self.assertIn("question bank is exhausted", submit.message.lower())

        follow_up = await service.get_next_question(created.session_id)
        self.assertTrue(follow_up.completed)
        self.assertIn("question bank exhausted", follow_up.message.lower())

        results = await service.get_results(created.session_id)
        self.assertEqual(results.completion_reason, "question_bank_exhausted")


if __name__ == "__main__":
    unittest.main()
