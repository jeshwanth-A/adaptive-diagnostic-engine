from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class SessionCreateResponse(BaseModel):
    session_id: str
    current_ability: float = Field(ge=0.1, le=1.0)
    question_limit: int
    completed: bool


class QuestionResponse(BaseModel):
    question_id: str
    prompt: str
    options: list[str]
    difficulty: float = Field(ge=0.1, le=1.0)
    topic: str
    tags: list[str]


class NextQuestionResponse(BaseModel):
    session_id: str
    completed: bool
    answered_questions: int
    remaining_questions: int
    message: str
    question: QuestionResponse | None = None


class SubmitAnswerResponse(BaseModel):
    session_id: str
    question_id: str
    selected_answer: str
    correct_answer: str
    is_correct: bool
    ability_before: float = Field(ge=0.1, le=1.0)
    ability_after: float = Field(ge=0.1, le=1.0)
    answered_questions: int
    remaining_questions: int
    completed: bool
    message: str


class CountBreakdown(BaseModel):
    name: str
    count: int


class ResultResponseItem(BaseModel):
    question_id: str
    prompt: str
    options: list[str]
    selected_answer: str
    correct_answer: str
    is_correct: bool
    difficulty: float = Field(ge=0.1, le=1.0)
    topic: str
    tags: list[str]
    ability_before: float = Field(ge=0.1, le=1.0)
    ability_after: float = Field(ge=0.1, le=1.0)
    answered_at: datetime


class ResultsResponse(BaseModel):
    session_id: str
    completed: bool
    completion_reason: str | None = None
    question_limit: int
    answered_questions: int
    correct_answers: int
    incorrect_answers: int
    accuracy: float = Field(ge=0.0, le=1.0)
    final_ability: float = Field(ge=0.1, le=1.0)
    hardest_correct_difficulty: float | None = Field(default=None, ge=0.1, le=1.0)
    topics_missed_most: list[CountBreakdown]
    weak_tags: list[CountBreakdown]
    study_plan: str | None = None
    study_plan_status: str
    study_plan_note: str | None = None
    created_at: datetime
    updated_at: datetime
    responses: list[ResultResponseItem]
