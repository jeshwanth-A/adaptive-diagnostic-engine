from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pymongo import MongoClient

from app.config import get_settings
from app.models.question import QuestionDocument


def validate_question_bank(validated_questions: list[QuestionDocument]) -> None:
    topics = {question.topic for question in validated_questions}
    if len(topics) < 6:
        raise ValueError("Question seed data should cover at least 6 distinct topics.")

    easy_count = sum(question.difficulty < 0.35 for question in validated_questions)
    medium_count = sum(
        0.35 <= question.difficulty < 0.7 for question in validated_questions
    )
    hard_count = sum(question.difficulty >= 0.7 for question in validated_questions)
    if min(easy_count, medium_count, hard_count) < 4:
        raise ValueError(
            "Question seed data should include at least 4 easy, 4 medium, and 4 hard questions."
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Seed GRE-style questions into MongoDB."
    )
    parser.add_argument(
        "--data-file",
        default=str(Path(__file__).resolve().parents[1] / "data" / "questions.json"),
        help="Path to the JSON file containing question records.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete existing questions before inserting the seed set.",
    )
    return parser.parse_args()


def load_questions(data_file: Path) -> list[dict]:
    raw_content = json.loads(data_file.read_text(encoding="utf-8"))
    if not isinstance(raw_content, list):
        raise ValueError("Question seed data must be a JSON array.")

    validated_questions = [
        QuestionDocument.model_validate(item) for item in raw_content
    ]
    settings = get_settings()

    if len(validated_questions) < settings.minimum_seed_questions:
        raise ValueError(
            f"At least {settings.minimum_seed_questions} questions are required, "
            f"but only {len(validated_questions)} were provided."
        )

    prompts = [question.prompt for question in validated_questions]
    if len(prompts) != len(set(prompts)):
        raise ValueError("Question prompts must be unique in the seed file.")

    validate_question_bank(validated_questions)

    return [question.model_dump(exclude={"id"}) for question in validated_questions]


def seed_questions(reset: bool, data_file: Path) -> None:
    settings = get_settings()
    questions = load_questions(data_file)
    client = MongoClient(settings.mongo_uri)

    try:
        database = client[settings.mongo_db_name]
        collection = database[settings.question_collection]

        if reset:
            collection.delete_many({})

        upserted = 0
        modified = 0
        for question in questions:
            result = collection.replace_one(
                {"prompt": question["prompt"]},
                question,
                upsert=True,
            )
            if result.upserted_id is not None:
                upserted += 1
            elif result.modified_count > 0:
                modified += 1

        collection.create_index("difficulty")
        collection.create_index("topic")
        total = collection.count_documents({})

        print(
            f"Seed complete: {len(questions)} records processed, {upserted} inserted, "
            f"{modified} updated, collection now contains {total} questions."
        )
    finally:
        client.close()


def main() -> None:
    args = parse_args()
    data_file = Path(args.data_file).resolve()

    if not data_file.exists():
        raise FileNotFoundError(f"Seed data file not found: {data_file}")

    seed_questions(reset=args.reset, data_file=data_file)


if __name__ == "__main__":
    main()
