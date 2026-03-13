from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.config import Settings, get_settings
from app.db import get_database
from app.repositories.question_repository import QuestionRepository
from app.repositories.session_repository import SessionRepository
from app.schemas.requests import SubmitAnswerRequest
from app.schemas.responses import (
    NextQuestionResponse,
    ResultsResponse,
    SessionCreateResponse,
    SubmitAnswerResponse,
)
from app.services.adaptive_engine import AdaptiveEngine
from app.services.session_service import SessionService
from app.services.study_plan_service import StudyPlanService

router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_session_service(
    database: Any = Depends(get_database),
    settings: Settings = Depends(get_settings),
) -> SessionService:
    question_repository = QuestionRepository(database, settings.question_collection)
    session_repository = SessionRepository(database, settings.session_collection)
    adaptive_engine = AdaptiveEngine(
        min_ability=settings.min_ability,
        max_ability=settings.max_ability,
        learning_rate=settings.learning_rate,
    )
    study_plan_service = StudyPlanService(
        api_key=settings.openai_api_key,
        model=settings.openai_model,
    )
    return SessionService(
        question_repository=question_repository,
        session_repository=session_repository,
        adaptive_engine=adaptive_engine,
        study_plan_service=study_plan_service,
        settings=settings,
    )


@router.post(
    "", response_model=SessionCreateResponse, status_code=status.HTTP_201_CREATED
)
async def create_session(
    service: SessionService = Depends(get_session_service),
) -> SessionCreateResponse:
    return await service.create_session()


@router.get("/{session_id}/next-question", response_model=NextQuestionResponse)
async def get_next_question(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> NextQuestionResponse:
    return await service.get_next_question(session_id)


@router.post("/{session_id}/submit-answer", response_model=SubmitAnswerResponse)
async def submit_answer(
    session_id: str,
    payload: SubmitAnswerRequest,
    service: SessionService = Depends(get_session_service),
) -> SubmitAnswerResponse:
    return await service.submit_answer(session_id, payload)


@router.get("/{session_id}/results", response_model=ResultsResponse)
async def get_results(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> ResultsResponse:
    return await service.get_results(session_id)
