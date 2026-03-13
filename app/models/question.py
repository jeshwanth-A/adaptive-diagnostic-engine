from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


OPTION_LABELS = ("A.", "B.", "C.", "D.")


class QuestionDocument(BaseModel):
    id: str | None = None
    prompt: str
    options: list[str] = Field(default_factory=list)
    correct_answer: str
    difficulty: float = Field(ge=0.1, le=1.0)
    topic: str
    tags: list[str] = Field(default_factory=list)

    @field_validator("options")
    @classmethod
    def validate_options(cls, value: list[str]) -> list[str]:
        if len(value) != 4:
            raise ValueError("Each question must define exactly four options.")

        cleaned_options = []
        for index, option in enumerate(value):
            cleaned_option = option.strip()
            if not cleaned_option:
                raise ValueError("Each option must contain text.")

            expected_label = OPTION_LABELS[index]
            if not cleaned_option.startswith(expected_label):
                raise ValueError(
                    "Options must be labeled in order as A., B., C., and D."
                )

            option_text = cleaned_option[len(expected_label) :].strip()
            if not option_text:
                raise ValueError(
                    "Each option must include answer text after its label."
                )

            cleaned_options.append(cleaned_option)

        return cleaned_options

    @field_validator("prompt", "topic")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question text fields cannot be blank.")
        return cleaned

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        cleaned_tags = [tag.strip() for tag in value if tag.strip()]
        if not cleaned_tags:
            raise ValueError("Each question must include at least one tag.")

        deduped_tags: list[str] = []
        seen: set[str] = set()
        for tag in cleaned_tags:
            lowered = tag.lower()
            if lowered in seen:
                continue
            seen.add(lowered)
            deduped_tags.append(tag)

        return deduped_tags

    @field_validator("correct_answer")
    @classmethod
    def normalize_correct_answer(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in {"A", "B", "C", "D"}:
            raise ValueError("correct_answer must be one of A, B, C, or D.")
        return normalized
