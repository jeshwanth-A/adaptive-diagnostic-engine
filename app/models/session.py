from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator

from app.models.question import OPTION_LABELS


class SessionResponseItem(BaseModel):
    question_id: str
    prompt: str
    options: list[str] = Field(default_factory=list)
    selected_answer: str
    correct_answer: str
    is_correct: bool
    difficulty: float = Field(ge=0.1, le=1.0)
    topic: str
    tags: list[str] = Field(default_factory=list)
    ability_before: float = Field(ge=0.1, le=1.0)
    ability_after: float = Field(ge=0.1, le=1.0)
    answered_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("prompt", "topic")
    @classmethod
    def validate_text_fields(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Session response text fields cannot be blank.")
        return cleaned

    @field_validator("question_id")
    @classmethod
    def validate_question_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("question_id is required.")
        return cleaned

    @field_validator("options")
    @classmethod
    def validate_options(cls, value: list[str]) -> list[str]:
        if len(value) != 4:
            raise ValueError("Each stored response must include four options.")

        cleaned_options = []
        for index, option in enumerate(value):
            cleaned_option = option.strip()
            if not cleaned_option:
                raise ValueError("Stored response options cannot be blank.")

            if not cleaned_option.startswith(OPTION_LABELS[index]):
                raise ValueError(
                    "Stored response options must be labeled in order as A., B., C., and D."
                )

            option_text = cleaned_option[len(OPTION_LABELS[index]) :].strip()
            if not option_text:
                raise ValueError(
                    "Stored response options must include answer text after each label."
                )

            cleaned_options.append(cleaned_option)

        return cleaned_options

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, value: list[str]) -> list[str]:
        return [tag.strip() for tag in value if tag.strip()]

    @field_validator("selected_answer")
    @classmethod
    def normalize_selected_answer(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"A", "B", "C", "D"}:
            raise ValueError("selected_answer must be one of A, B, C, or D.")
        return normalized

    @field_validator("correct_answer")
    @classmethod
    def normalize_correct_answer(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"A", "B", "C", "D"}:
            raise ValueError("correct_answer must be one of A, B, C, or D.")
        return normalized


class SessionDocument(BaseModel):
    id: str | None = None
    current_ability: float = Field(ge=0.1, le=1.0)
    question_ids: list[str] = Field(default_factory=list)
    responses: list[SessionResponseItem] = Field(default_factory=list)
    completed: bool = False
    completion_reason: str | None = None
    final_study_plan: str | None = None
    study_plan_status: str = "not_generated"
    study_plan_note: str | None = None
    version: int = Field(default=1, ge=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
