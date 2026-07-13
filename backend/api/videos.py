from fastapi import APIRouter, Query
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "crawler"))
from db import (
    get_trending_page,
    search_page,
    get_video_stats,
)

router = APIRouter(prefix="/api/videos", tags=["videos"])


@router.get("/trending")
def list_trending(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    region: str = Query("", description="Region filter (e.g. US, JP, KR)"),
):
    return get_trending_page(limit=limit, offset=offset, region=region.strip().upper())


@router.get("/search")
def search(
    q: str = Query(..., min_length=1),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return search_page(keyword=q.strip(), limit=limit, offset=offset)


@router.get("/stats")
def stats():
    return get_video_stats()
