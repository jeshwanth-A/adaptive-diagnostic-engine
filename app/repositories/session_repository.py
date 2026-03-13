from __future__ import annotations

from typing import Any

from bson import ObjectId
from pydantic import ValidationError

from app.errors import DataIntegrityError, SessionConflictError
from app.models.session import SessionDocument, SessionResponseItem


class SessionRepository:
    def __init__(self, database: Any, collection_name: str) -> None:
        self.collection = database[collection_name]

    async def create(self, session: SessionDocument) -> SessionDocument:
        payload = session.model_dump(exclude={"id"}, mode="python")
        result = await self.collection.insert_one(payload)
        return session.model_copy(update={"id": str(result.inserted_id)})

    async def get_by_id(self, session_id: str) -> SessionDocument | None:
        if not ObjectId.is_valid(session_id):
            return None

        record = await self.collection.find_one({"_id": ObjectId(session_id)})
        if record is None:
            return None

        return self._to_document(record)

    async def save(self, session: SessionDocument) -> SessionDocument:
        if session.id is None or not ObjectId.is_valid(session.id):
            raise ValueError("Session must have a valid MongoDB id before saving.")

        payload = session.model_dump(exclude={"id"}, mode="python")
        filter_query: dict[str, Any] = {"_id": ObjectId(session.id)}
        if session.version == 1:
            filter_query["$or"] = [{"version": 1}, {"version": {"$exists": False}}]
        else:
            filter_query["version"] = session.version

        result = await self.collection.replace_one(
            filter_query,
            {**payload, "version": session.version + 1},
        )
        if result.matched_count == 0:
            existing = await self.collection.count_documents(
                {"_id": ObjectId(session.id)}, limit=1
            )
            if existing == 0:
                raise ValueError(
                    "Session was not found while attempting to save updates."
                )

            raise SessionConflictError(
                "This session changed during the request. Fetch the latest state and retry."
            )

        return session.model_copy(update={"version": session.version + 1})

    @staticmethod
    def _to_document(record: dict) -> SessionDocument:
        session_id = str(record.get("_id", "unknown"))

        try:
            return SessionDocument.model_validate(
                {
                    "id": session_id,
                    "current_ability": record["current_ability"],
                    "question_ids": record.get("question_ids", []),
                    "responses": [
                        SessionResponseItem.model_validate(item)
                        for item in record.get("responses", [])
                    ],
                    "completed": record.get("completed", False),
                    "completion_reason": record.get("completion_reason"),
                    "final_study_plan": record.get("final_study_plan"),
                    "study_plan_status": record.get(
                        "study_plan_status", "not_generated"
                    ),
                    "study_plan_note": record.get("study_plan_note"),
                    "version": record.get("version", 1),
                    "created_at": record["created_at"],
                    "updated_at": record["updated_at"],
                }
            )
        except (KeyError, TypeError, ValidationError) as exc:
            raise DataIntegrityError(
                f"Session record {session_id} is malformed and cannot be loaded."
            ) from exc
