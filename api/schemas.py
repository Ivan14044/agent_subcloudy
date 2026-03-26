"""Pydantic models for API responses."""
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class ArticleResponse(BaseModel):
    id: int
    title: str
    text: str = Field(description="Rewritten article text (HTML)")
    source_name: str
    source_url: str
    media_url: Optional[str] = None
    media_type: str = "none"
    published_at: datetime
    telegram_message_id: Optional[int] = None


class PaginationInfo(BaseModel):
    page: int
    per_page: int
    total: int
    pages: int


class ArticleListResponse(BaseModel):
    articles: list[ArticleResponse]
    pagination: PaginationInfo


class StatsResponse(BaseModel):
    today: int
    this_week: int
    this_month: int
    total: int
    top_sources: list[dict]


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "1.0.0"
    articles_total: int
    last_published: Optional[datetime] = None
