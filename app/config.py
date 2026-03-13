from __future__ import annotations

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Adaptive Diagnostic Engine API"
    mongo_uri: str = Field(
        default="mongodb://localhost:27017",
        validation_alias="MONGO_URI",
    )
    mongo_db_name: str = Field(
        default="adaptive_diagnostic_engine", validation_alias="MONGO_DB_NAME"
    )
    question_collection: str = Field(
        default="questions",
        validation_alias="QUESTION_COLLECTION",
    )
    session_collection: str = Field(
        default="user_sessions",
        validation_alias="SESSION_COLLECTION",
    )
    minimum_seed_questions: int = Field(
        default=20,
        ge=1,
        validation_alias="MINIMUM_SEED_QUESTIONS",
    )
    session_question_limit: int = Field(
        default=10,
        ge=1,
        validation_alias="SESSION_QUESTION_LIMIT",
    )
    starting_ability: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        validation_alias="STARTING_ABILITY",
    )
    min_ability: float = Field(
        default=0.1,
        ge=0.0,
        lt=1.0,
        validation_alias="MIN_ABILITY",
    )
    max_ability: float = Field(
        default=1.0,
        gt=0.0,
        le=1.0,
        validation_alias="MAX_ABILITY",
    )
    learning_rate: float = Field(
        default=0.15,
        gt=0.0,
        le=1.0,
        validation_alias="LEARNING_RATE",
    )
    openai_api_key: str | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", validation_alias="OPENAI_MODEL")

    @model_validator(mode="after")
    def validate_ability_bounds(self) -> "Settings":
        if self.min_ability >= self.max_ability:
            raise ValueError("MIN_ABILITY must be lower than MAX_ABILITY.")

        if not self.min_ability <= self.starting_ability <= self.max_ability:
            raise ValueError(
                "STARTING_ABILITY must stay within the configured ability bounds."
            )

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
