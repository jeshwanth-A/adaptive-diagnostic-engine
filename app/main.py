from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import close_mongo_connection, connect_to_mongo, get_connection_status
from app.errors import DataIntegrityError, SessionConflictError
from app.routers.sessions import router as sessions_router

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await connect_to_mongo()
    try:
        yield
    finally:
        await close_mongo_connection()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(sessions_router)


@app.exception_handler(DataIntegrityError)
async def handle_data_integrity_error(
    _: Request,
    exc: DataIntegrityError,
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": str(exc)
            or "Stored data is malformed. Reseed the database or inspect the affected document."
        },
    )


@app.exception_handler(SessionConflictError)
async def handle_session_conflict(
    _: Request,
    exc: SessionConflictError,
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": str(exc)},
    )


@app.get("/", tags=["meta"])
async def root() -> dict[str, str]:
    return {"message": settings.app_name}


@app.get("/health", tags=["meta"])
async def health(response: Response) -> dict[str, str]:
    connection_status = get_connection_status()
    if connection_status["status"] != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return connection_status
