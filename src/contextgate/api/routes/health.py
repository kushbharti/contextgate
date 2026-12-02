"""Health check route."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from contextgate import __version__
from contextgate.core.config import Settings, get_settings

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


@router.get("/health", response_model=HealthResponse)
def read_health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    """Report that the API process is running."""
    return HealthResponse(status="ok", service=settings.app_name, version=__version__)