from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Iterable

from fastapi import HTTPException, status

from app.config import Settings
from app.models.question import QuestionDocument
from app.models.session import SessionDocument, SessionResponseItem
from app.repositories.question_repository import QuestionRepository
from app.repositories.session_repository import SessionRepository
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
from app.services.adaptive_engine import AdaptiveEngine
from app.services.study_plan_service import StudyPlanContext, StudyPlanService


class SessionService:
    def __init__(
        self,
        question_repository: QuestionRepository,
        session_repository: SessionRepository,
        adaptive_engine: AdaptiveEngine,
        study_plan_service: StudyPlanService,
        settings: Settings,
    ) -> None:
        self.question_repository = question_repository
        self.session_repository = session_repository
        self.adaptive_engine = adaptive_engine
        self.study_plan_service = study_plan_service
        self.settings = settings

    async def create_session(self) -> SessionCreateResponse:
        available_questions = await self.question_repository.count()
        required_question_count = max(
            self.settings.minimum_seed_questions,
            self.settings.session_question_limit,
        )
        if available_questions < required_question_count:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Seed at least {required_question_count} questions before creating a session. "
                    f"Current count: {available_questions}."
                ),
            )

        session = SessionDocument(current_ability=self.settings.starting_ability)
        created_session = await self.session_repository.create(session)

        return SessionCreateResponse(
            session_id=created_session.id or "",
            current_ability=created_session.current_ability,
            question_limit=self.settings.session_question_limit,
            completed=created_session.completed,
        )

    async def get_next_question(self, session_id: str) -> NextQuestionResponse:
        session = await self._get_session_or_404(session_id)
        answered_questions = len(session.responses)

        if session.completed:
            return self._build_completed_next_question_response(
                session=session,
                answered_questions=answered_questions,
            )

        next_question = await self._select_next_question(session)
        if next_question is None:
            completed_session = await self._complete_session(
                session,
                "question_bank_exhausted",
            )
            return self._build_completed_next_question_response(
                session=completed_session,
                answered_questions=len(completed_session.responses),
            )

        return NextQuestionResponse(
            session_id=session.id or "",
            completed=False,
            answered_questions=answered_questions,
            remaining_questions=max(
                self.settings.session_question_limit - answered_questions,
                0,
            ),
            message="Next adaptive question ready.",
            question=self._build_question_response(next_question),
        )

    async def submit_answer(
        self,
        session_id: str,
        payload: SubmitAnswerRequest,
    ) -> SubmitAnswerResponse:
        session = await self._get_session_or_404(session_id)

        if session.completed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=self._completed_session_detail(session),
            )

        if payload.question_id in session.question_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="That question has already been answered in this session.",
            )

        expected_question = await self._select_next_question(session)
        if expected_question is None:
            completed_session = await self._complete_session(
                session,
                "question_bank_exhausted",
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "No unanswered questions remain for this session. "
                    f"Fetch /sessions/{completed_session.id}/results next."
                ),
            )

        if payload.question_id != expected_question.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Submitted question does not match the current adaptive selection. "
                    "Fetch the next question first."
                ),
            )

        answered_at = datetime.now(timezone.utc)
        ability_before = session.current_ability
        is_correct = payload.selected_answer == expected_question.correct_answer
        ability_after = self.adaptive_engine.update_ability(
            current_ability=ability_before,
            difficulty=expected_question.difficulty,
            is_correct=is_correct,
        )

        session.responses.append(
            SessionResponseItem(
                question_id=expected_question.id or "",
                prompt=expected_question.prompt,
                options=expected_question.options,
                selected_answer=payload.selected_answer,
                correct_answer=expected_question.correct_answer,
                is_correct=is_correct,
                difficulty=expected_question.difficulty,
                topic=expected_question.topic,
                tags=expected_question.tags,
                ability_before=ability_before,
                ability_after=ability_after,
                answered_at=answered_at,
            )
        )
        session.question_ids.append(expected_question.id or "")
        session.current_ability = ability_after
        session.updated_at = answered_at
        session.completed = (
            len(session.responses) >= self.settings.session_question_limit
        )
        session.completion_reason = (
            "question_limit_reached" if session.completed else None
        )

        if not session.completed:
            remaining_candidates = await self.question_repository.list_unanswered(
                session.question_ids
            )
            if not remaining_candidates:
                session.completed = True
                session.completion_reason = "question_bank_exhausted"

        saved_session = await self.session_repository.save(session)
        answered_questions = len(saved_session.responses)
        remaining_questions = (
            0
            if saved_session.completed
            else max(self.settings.session_question_limit - answered_questions, 0)
        )

        return SubmitAnswerResponse(
            session_id=saved_session.id or "",
            question_id=expected_question.id or "",
            selected_answer=payload.selected_answer,
            correct_answer=expected_question.correct_answer,
            is_correct=is_correct,
            ability_before=ability_before,
            ability_after=ability_after,
            answered_questions=answered_questions,
            remaining_questions=remaining_questions,
            completed=saved_session.completed,
            message=self._post_answer_message(saved_session),
        )

    async def get_results(self, session_id: str) -> ResultsResponse:
        session = await self._get_session_or_404(session_id)
        if not session.completed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Results are available only after the session is complete.",
            )

        topic_breakdown = self._build_breakdown(
            response.topic for response in session.responses if not response.is_correct
        )
        tag_breakdown = self._build_breakdown(
            tag
            for response in session.responses
            if not response.is_correct
            for tag in response.tags
        )
        hardest_correct_difficulty = self._hardest_correct_difficulty(session)

        if session.study_plan_status == "not_generated":
            plan_result = await self.study_plan_service.generate_plan(
                StudyPlanContext(
                    final_ability=session.current_ability,
                    hardest_correct_difficulty=hardest_correct_difficulty,
                    topics_missed_most=[item.name for item in topic_breakdown[:3]],
                    weak_tags=[item.name for item in tag_breakdown[:5]],
                )
            )
            session.final_study_plan = plan_result.plan
            session.study_plan_status = plan_result.status
            session.study_plan_note = plan_result.note
            session.updated_at = datetime.now(timezone.utc)
            session = await self.session_repository.save(session)

        correct_answers = sum(
            1 for response in session.responses if response.is_correct
        )
        answered_questions = len(session.responses)
        accuracy = (
            round(correct_answers / answered_questions, 4)
            if answered_questions
            else 0.0
        )

        return ResultsResponse(
            session_id=session.id or "",
            completed=session.completed,
            completion_reason=self._infer_completion_reason(session),
            question_limit=self.settings.session_question_limit,
            answered_questions=answered_questions,
            correct_answers=correct_answers,
            incorrect_answers=answered_questions - correct_answers,
            accuracy=accuracy,
            final_ability=session.current_ability,
            hardest_correct_difficulty=hardest_correct_difficulty,
            topics_missed_most=topic_breakdown,
            weak_tags=tag_breakdown,
            study_plan=session.final_study_plan,
            study_plan_status=session.study_plan_status,
            study_plan_note=session.study_plan_note,
            created_at=session.created_at,
            updated_at=session.updated_at,
            responses=[
                ResultResponseItem(
                    question_id=response.question_id,
                    prompt=response.prompt,
                    options=response.options,
                    selected_answer=response.selected_answer,
                    correct_answer=response.correct_answer,
                    is_correct=response.is_correct,
                    difficulty=response.difficulty,
                    topic=response.topic,
                    tags=response.tags,
                    ability_before=response.ability_before,
                    ability_after=response.ability_after,
                    answered_at=response.answered_at,
                )
                for response in session.responses
            ],
        )

    async def _get_session_or_404(self, session_id: str) -> SessionDocument:
        session = await self.session_repository.get_by_id(session_id)
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found.",
            )
        return session

    async def _select_next_question(
        self,
        session: SessionDocument,
    ) -> QuestionDocument | None:
        unanswered_questions = await self.question_repository.list_unanswered(
            session.question_ids
        )
        previous_topics = [response.topic for response in session.responses]
        return self.adaptive_engine.select_next_question(
            questions=unanswered_questions,
            current_ability=session.current_ability,
            previous_topics=previous_topics,
        )

    async def _complete_session(
        self,
        session: SessionDocument,
        reason: str,
    ) -> SessionDocument:
        if session.completed and session.completion_reason == reason:
            return session

        session.completed = True
        session.completion_reason = reason
        session.updated_at = datetime.now(timezone.utc)
        return await self.session_repository.save(session)

    def _build_question_response(self, question: QuestionDocument) -> QuestionResponse:
        return QuestionResponse(
            question_id=question.id or "",
            prompt=question.prompt,
            options=question.options,
            difficulty=question.difficulty,
            topic=question.topic,
            tags=question.tags,
        )

    def _build_completed_next_question_response(
        self,
        session: SessionDocument,
        answered_questions: int,
    ) -> NextQuestionResponse:
        session_id = session.id or ""
        reason = self._infer_completion_reason(session)
        message = (
            f"Question bank exhausted before the target count. Fetch /sessions/{session_id}/results next."
            if reason == "question_bank_exhausted"
            else f"Session is complete. Fetch /sessions/{session_id}/results next."
        )

        return NextQuestionResponse(
            session_id=session_id,
            completed=True,
            answered_questions=answered_questions,
            remaining_questions=0,
            message=message,
            question=None,
        )

    def _build_breakdown(self, values: Iterable[str]) -> list[CountBreakdown]:
        counts = Counter(values)
        return [
            CountBreakdown(name=name, count=count)
            for name, count in sorted(
                counts.items(),
                key=lambda item: (-item[1], item[0]),
            )
        ]

    def _completed_session_detail(self, session: SessionDocument) -> str:
        session_id = session.id or ""
        if self._infer_completion_reason(session) == "question_bank_exhausted":
            return (
                "This session has no unanswered questions remaining. "
                f"Fetch /sessions/{session_id}/results next."
            )

        return "This session is already complete. Fetch results for the final summary."

    def _hardest_correct_difficulty(self, session: SessionDocument) -> float | None:
        correct_difficulties = [
            response.difficulty for response in session.responses if response.is_correct
        ]
        if not correct_difficulties:
            return None
        return max(correct_difficulties)

    def _infer_completion_reason(self, session: SessionDocument) -> str | None:
        if session.completion_reason:
            return session.completion_reason
        if (
            session.completed
            and len(session.responses) >= self.settings.session_question_limit
        ):
            return "question_limit_reached"
        if session.completed:
            return "question_bank_exhausted"
        return None

    def _post_answer_message(self, session: SessionDocument) -> str:
        reason = self._infer_completion_reason(session)
        if reason == "question_bank_exhausted":
            return "Answer recorded. The question bank is exhausted, so fetch results for the final summary."
        if reason == "question_limit_reached":
            return "Session complete. Fetch results for the final summary."
        return "Answer recorded. Fetch the next question to continue."
