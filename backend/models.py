"""Pydantic request and response models for the FastAPI backend."""

from typing import Optional
from pydantic import BaseModel, Field


class RoutePlanRequest(BaseModel):
    origin_id: int = Field(..., description="Origin GTFS stop_id")
    dest_id: int = Field(..., description="Destination GTFS stop_id")
    avoid_stop_id: Optional[int] = Field(None, description="Optional stop_id to avoid")
    limit: int = Field(5, ge=1, le=20, description="Max results per category (default 5)")
