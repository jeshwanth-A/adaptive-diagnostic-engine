from __future__ import annotations

from typing import Any

from bson import ObjectId
from pydantic import ValidationError

from app.errors import DataIntegrityError
from app.models.question import QuestionDocument


class QuestionRepository:
    def __init__(self, database: Any, collection_name: str) -> None:
        self.collection = database[collection_name]

    async def count(self) -> int:
        return await self.collection.count_documents({})

    async def get_by_id(self, question_id: str) -> QuestionDocument | None:
        if not ObjectId.is_valid(question_id):
            return None

        record = await self.collection.find_one({"_id": ObjectId(question_id)})
        if record is None:
            return None

        return self._to_document(record)

    async def list_unanswered(
        self, answered_question_ids: list[str]
    ) -> list[QuestionDocument]:
        answered_object_ids = [
            ObjectId(question_id)
            for question_id in answered_question_ids
            if ObjectId.is_valid(question_id)
        ]
        query = {"_id": {"$nin": answered_object_ids}} if answered_object_ids else {}
        records = await self.collection.find(query).to_list(length=1000)
        return [self._to_document(record) for record in records]

    @staticmethod
    def _to_document(record: dict) -> QuestionDocument:
        question_id = str(record.get("_id", "unknown"))
        try:
            return QuestionDocument.model_validate(
                {
                    "id": question_id,
                    "prompt": record["prompt"],
                    "options": record["options"],
                    "correct_answer": record["correct_answer"],
                    "difficulty": record["difficulty"],
                    "topic": record["topic"],
                    "tags": record.get("tags", []),
                }
            )
        except (KeyError, TypeError, ValidationError) as exc:
            raise DataIntegrityError(
                f"Question record {question_id} is malformed and cannot be served."
            ) from exc
