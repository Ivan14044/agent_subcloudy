"""SubCloudy News Agent — REST API server.

Provides published articles to subcloudy.com frontend.
Protected by Bearer API key authentication.
"""
import math
import os
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, Depends, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse

import db
from config import DATA_DIR
from api.auth import verify_api_key
from api.schemas import (
    ArticleResponse,
    ArticleListResponse,
    PaginationInfo,
    StatsResponse,
    HealthResponse,
)

app = FastAPI(
    title="SubCloudy News API",
    description="REST API для получения AI-новостей, опубликованных в Telegram-канале @subcloudy_info",
    version="1.0.0",
    docs_url="/docs",
    redoc_url=None,
)

# CORS — allow subcloudy.com frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://subcloudy.com", "http://localhost:5173", "http://localhost:3000"],
    allow_methods=["GET"],
    allow_headers=["Authorization"],
)


# ─── Public endpoints ──────────────────────────────────────────────


@app.get("/health", response_model=HealthResponse, tags=["Public"])
async def health():
    """Health check — no auth required."""
    total = db.get_publish_stats()["total"]
    last = db.get_last_published_time()
    return HealthResponse(
        articles_total=total,
        last_published=last,
    )


@app.get("/api/v1/stats", response_model=StatsResponse, tags=["Public"])
async def get_stats():
    """Publishing statistics — no auth required."""
    return db.get_publish_stats()


# ─── Protected endpoints ───────────────────────────────────────────


@app.get("/api/v1/articles", response_model=ArticleListResponse, tags=["Articles"])
async def list_articles(
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(20, ge=1, le=100, description="Items per page"),
    since: Optional[str] = Query(None, description="ISO datetime — return articles published after this time"),
    source: Optional[str] = Query(None, description="Filter by source name"),
    _: str = Depends(verify_api_key),
):
    """List published articles with pagination.

    Use `since` for incremental sync:
    ```
    GET /api/v1/articles?since=2026-03-26T00:00:00
    ```
    """
    articles, total = db.get_published_articles_paginated(
        page=page,
        per_page=per_page,
        since=since,
        source=source,
    )

    return ArticleListResponse(
        articles=[ArticleResponse(**a) for a in articles],
        pagination=PaginationInfo(
            page=page,
            per_page=per_page,
            total=total,
            pages=max(1, math.ceil(total / per_page)),
        ),
    )


@app.get("/api/v1/articles/latest", response_model=list[ArticleResponse], tags=["Articles"])
async def latest_articles(
    limit: int = Query(5, ge=1, le=50, description="Number of articles"),
    _: str = Depends(verify_api_key),
):
    """Get the N most recent articles (shortcut for frontend)."""
    articles, _ = db.get_published_articles_paginated(page=1, per_page=limit)
    return [ArticleResponse(**a) for a in articles]


@app.get("/api/v1/articles/{article_id}", response_model=ArticleResponse, tags=["Articles"])
async def get_article(
    article_id: int,
    _: str = Depends(verify_api_key),
):
    """Get a single article by ID."""
    article = db.get_published_article_by_id(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return ArticleResponse(**article)


@app.get("/api/v1/images/{article_id}", tags=["Media"])
async def get_image(
    article_id: int,
    _: str = Depends(verify_api_key),
):
    """Get the image for an article.

    - If generated locally → serves the file
    - If from source → redirects to media_url
    """
    # Check for local generated image
    images_dir = os.path.join(DATA_DIR, "images")
    for ext in ("jpg", "jpeg", "png", "webp"):
        path = os.path.join(images_dir, f"article_{article_id}.{ext}")
        if os.path.exists(path):
            return FileResponse(path, media_type=f"image/{ext}")

    # Fallback: check article's source media_url
    article = db.get_published_article_by_id(article_id)
    if article and article.get("media_url") and article.get("media_type") == "image":
        return RedirectResponse(url=article["media_url"])

    raise HTTPException(status_code=404, detail="Image not found")


def start_server():
    """Start the API server (called from main.py)."""
    import uvicorn
    from config import API_PORT

    db.init_db()
    print(f"SubCloudy News API starting on http://0.0.0.0:{API_PORT}")
    print(f"Docs: http://localhost:{API_PORT}/docs")
    uvicorn.run(app, host="0.0.0.0", port=API_PORT, log_level="info")
