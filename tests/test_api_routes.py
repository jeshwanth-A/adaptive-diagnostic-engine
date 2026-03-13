from __future__ import annotations

from datetime import datetime, timezone
import unittest

from fastapi.testclient import TestClient

import app.db as db_module
from app.main import app
from app.routers.sessions import get_session_service
from app.schemas.requests import SubmitAnswerRequest
from app.schemas.responses import (
    CountBreakdown,
    NextQuestionResponse,
    QuestionResponse,
    ResultResponseItem,
    ResultsResponse,
    SessionCreateResponse,
    SubmitAnswerResponse,
)


class StubSessionService:
    async def create_session(self) -> SessionCreateResponse:
        return SessionCreateResponse(
            session_id="session-123",
            current_ability=0.5,
            question_limit=10,
            completed=False,
        )

    async def get_next_question(self, session_id: str) -> NextQuestionResponse:
        if session_id == "missing":
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Session not found.")

        return NextQuestionResponse(
            session_id=session_id,
            completed=False,
            answered_questions=0,
            remaining_questions=10,
            message="Next adaptive question ready.",
            question=QuestionResponse(
                question_id="q1",
                prompt="Sample prompt",
                options=["A. one", "B. two", "C. three", "D. four"],
                difficulty=0.5,
                topic="Algebra",
                tags=["linear equations"],
            ),
        )

    async def submit_answer(
        self,
        session_id: str,
        payload: SubmitAnswerRequest,
    ) -> SubmitAnswerResponse:
        if payload.selected_answer == "D":
            from fastapi import HTTPException

            raise HTTPException(
                status_code=400,
                detail="That question has already been answered in this session.",
            )

        return SubmitAnswerResponse(
            session_id=session_id,
            question_id=payload.question_id,
            selected_answer=payload.selected_answer,
            correct_answer="B",
            is_correct=payload.selected_answer == "B",
            ability_before=0.5,
            ability_after=0.58,
            answered_questions=1,
            remaining_questions=9,
            completed=False,
            message="Answer recorded. Fetch the next question to continue.",
        )

    async def get_results(self, session_id: str) -> ResultsResponse:
        if session_id == "incomplete":
            from fastapi import HTTPException

            raise HTTPException(
                status_code=400,
                detail="Results are available only after the session is complete.",
            )

        return ResultsResponse(
            session_id=session_id,
            completed=True,
            completion_reason="question_limit_reached",
            question_limit=10,
            answered_questions=10,
            correct_answers=7,
            incorrect_answers=3,
            accuracy=0.7,
            final_ability=0.68,
            hardest_correct_difficulty=0.8,
            topics_missed_most=[CountBreakdown(name="Geometry", count=2)],
            weak_tags=[CountBreakdown(name="inequalities", count=2)],
            study_plan="1. Focus on Geometry...\n2. Target inequalities...\n3. Build from ability 0.68...",
            study_plan_status="generated",
            study_plan_note=None,
            created_at=datetime(2026, 3, 12, 0, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 3, 12, 0, 5, tzinfo=timezone.utc),
            responses=[
                ResultResponseItem(
                    question_id="q1",
                    prompt="Sample prompt",
                    options=["A. one", "B. two", "C. three", "D. four"],
                    selected_answer="B",
                    correct_answer="B",
                    is_correct=True,
                    difficulty=0.5,
                    topic="Algebra",
                    tags=["linear equations"],
                    ability_before=0.5,
                    ability_after=0.58,
                    answered_at=datetime(2026, 3, 12, 0, 1, tzinfo=timezone.utc),
                )
            ],
        )


class ApiRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        app.dependency_overrides[get_session_service] = lambda: StubSessionService()
        self.client = TestClient(app)
        self.original_database = db_module._database
        self.original_connection_error = db_module._connection_error

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        db_module._database = self.original_database
        db_module._connection_error = self.original_connection_error

    def test_create_session_route(self) -> None:
        response = self.client.post("/sessions")

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["session_id"], "session-123")
        self.assertEqual(body["current_ability"], 0.5)

    def test_get_next_question_route(self) -> None:
        response = self.client.get("/sessions/session-123/next-question")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["question"]["question_id"], "q1")
        self.assertNotIn("correct_answer", body["question"])

    def test_missing_session_route_returns_404(self) -> None:
        response = self.client.get("/sessions/missing/next-question")

        self.assertEqual(response.status_code, 404)

    def test_submit_answer_route(self) -> None:
        response = self.client.post(
            "/sessions/session-123/submit-answer",
            json={"question_id": "q1", "selected_answer": "B"},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["is_correct"])
        self.assertEqual(body["ability_after"], 0.58)

    def test_invalid_payload_returns_validation_error(self) -> None:
        response = self.client.post(
            "/sessions/session-123/submit-answer",
            json={"question_id": "q1", "selected_answer": "E"},
        )

        self.assertEqual(response.status_code, 422)

    def test_duplicate_answer_route_returns_clean_error(self) -> None:
        response = self.client.post(
            "/sessions/session-123/submit-answer",
            json={"question_id": "q1", "selected_answer": "D"},
        )

        self.assertEqual(response.status_code, 400)

    def test_results_route(self) -> None:
        response = self.client.get("/sessions/session-123/results")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["accuracy"], 0.7)
        self.assertEqual(body["completion_reason"], "question_limit_reached")

    def test_results_before_completion_returns_clean_error(self) -> None:
        response = self.client.get("/sessions/incomplete/results")

        self.assertEqual(response.status_code, 400)

    def test_health_route_reports_degraded_database_state(self) -> None:
        db_module._database = None
        db_module._connection_error = "Mongo ping failed"

        response = self.client.get("/health")

        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["status"], "degraded")
        self.assertEqual(body["database"], "unavailable")


if __name__ == "__main__":
    unittest.main()
