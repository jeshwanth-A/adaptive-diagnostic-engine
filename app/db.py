from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient

from app.config import get_settings

_client: Any = None
_database: Any = None
_connection_error: str | None = None


async def connect_to_mongo() -> None:
    global _client, _database, _connection_error

    settings = get_settings()
    client = AsyncIOMotorClient(settings.mongo_uri)

    try:
        await client.admin.command("ping")
        _client = client
        _database = client[settings.mongo_db_name]
        _connection_error = None
        await ensure_indexes()
    except Exception as exc:
        client.close()
        _client = None
        _database = None
        _connection_error = str(exc) or exc.__class__.__name__


async def close_mongo_connection() -> None:
    global _client, _database, _connection_error

    if _client is not None:
        _client.close()

    _client = None
    _database = None
    _connection_error = None


async def ensure_indexes() -> None:
    if _database is None:
        return

    settings = get_settings()
    await _database[settings.question_collection].create_index("difficulty")
    await _database[settings.question_collection].create_index("topic")
    await _database[settings.session_collection].create_index("completed")
    await _database[settings.session_collection].create_index("updated_at")


def get_database() -> Any:
    if _database is None:
        detail = "Database connection is not ready. Confirm MongoDB is running and MONGO_URI is correct."
        if _connection_error:
            detail = f"{detail} Last error: {_connection_error}"

        raise HTTPException(status_code=503, detail=detail)

    return _database


def is_database_ready() -> bool:
    return _database is not None


def get_connection_status() -> dict[str, str]:
    if _database is not None:
        return {"status": "ok", "database": "connected"}

    detail = _connection_error or "MongoDB connection has not been established yet."
    return {"status": "degraded", "database": "unavailable", "detail": detail}
