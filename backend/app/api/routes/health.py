"""Process liveness endpoint; does not check external dependencies."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from pydantic import BaseModel

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    application_name: str
    status: Literal["ok"]
    api_version: str


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    return HealthResponse(
        application_name=request.app.state.settings.app_name,
        status="ok",
        api_version=request.app.version,
    )


class DatabaseHealthResponse(BaseModel):
    status: Literal["healthy", "unhealthy"]


@router.get(
    "/health/database",
    response_model=DatabaseHealthResponse,
    responses={503: {"model": DatabaseHealthResponse}},
)
def database_health(db: Annotated[Session, Depends(get_db)]):
    """Connectivity only; this does not assert that migrations are current."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "unhealthy"})
    return DatabaseHealthResponse(status="healthy")
