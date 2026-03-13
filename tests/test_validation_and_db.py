from __future__ import annotations

import unittest

from fastapi import HTTPException
from pydantic import ValidationError

import app.db as db_module
from app.models.question import QuestionDocument
from app.schemas.requests import SubmitAnswerRequest


class ValidationAndDbTests(unittest.TestCase):
    def test_submit_answer_request_rejects_blank_question_id(self) -> None:
        with self.assertRaises(ValidationError):
            SubmitAnswerRequest(question_id="   ", selected_answer="A")

    def test_submit_answer_request_rejects_unsupported_option(self) -> None:
        with self.assertRaises(ValidationError):
            SubmitAnswerRequest(question_id="q1", selected_answer="E")

    def test_question_document_rejects_misnumbered_options(self) -> None:
        with self.assertRaises(ValidationError):
            QuestionDocument(
                prompt="Bad option labels",
                options=["A. one", "C. two", "C. three", "D. four"],
                correct_answer="A",
                difficulty=0.5,
                topic="Algebra",
                tags=["linear equations"],
            )

    def test_question_document_rejects_blank_option_text(self) -> None:
        with self.assertRaises(ValidationError):
            QuestionDocument(
                prompt="Blank answer text",
                options=["A. one", "B.", "C. three", "D. four"],
                correct_answer="A",
                difficulty=0.5,
                topic="Algebra",
                tags=["linear equations"],
            )

    def test_question_document_requires_non_empty_tags(self) -> None:
        with self.assertRaises(ValidationError):
            QuestionDocument(
                prompt="Missing tags",
                options=["A. one", "B. two", "C. three", "D. four"],
                correct_answer="A",
                difficulty=0.5,
                topic="Algebra",
                tags=[],
            )

    def test_database_status_reports_degraded_state(self) -> None:
        original_database = db_module._database
        original_error = db_module._connection_error

        try:
            db_module._database = None
            db_module._connection_error = "Mongo ping failed"

            status = db_module.get_connection_status()

            self.assertEqual(status["status"], "degraded")
            self.assertEqual(status["database"], "unavailable")
            self.assertIn("Mongo ping failed", status["detail"])

            with self.assertRaises(HTTPException) as context:
                db_module.get_database()

            self.assertEqual(context.exception.status_code, 503)
        finally:
            db_module._database = original_database
            db_module._connection_error = original_error


if __name__ == "__main__":
    unittest.main()
