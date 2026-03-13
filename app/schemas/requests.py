from __future__ import annotations

from pydantic import BaseModel, field_validator


class SubmitAnswerRequest(BaseModel):
    question_id: str
    selected_answer: str

    @field_validator("question_id")
    @classmethod
    def validate_question_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("question_id is required.")
        return stripped

    @field_validator("selected_answer")
    @classmethod
    def normalize_selected_answer(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"A", "B", "C", "D"}:
            raise ValueError("selected_answer must be one of A, B, C, or D.")
        return normalized
