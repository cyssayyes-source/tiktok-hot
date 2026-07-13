from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from saas_db import (
    get_creators,
    get_market_breakdown,
    get_market_trends,
    get_opportunities,
    list_events,
)
from db import get_video_stats


router = APIRouter(tags=["analytics"])


@router.get("/api/dashboard/summary")
def dashboard_summary():
    return get_video_stats()


@router.get("/api/markets/trends")
def market_trends(
    category: str = Query(default="", max_length=80),
    granularity: Literal["day", "week", "month"] = "day",
):
    return {"points": get_market_trends(category.strip(), granularity), "category": category, "granularity": granularity}


@router.get("/api/markets/breakdown")
def market_breakdown(view: Literal["category", "creator", "live", "shop"] = "category"):
    return {"view": view, "items": get_market_breakdown(view)}


@router.get("/api/creators")
def creators(limit: int = Query(20, ge=1, le=100)):
    return {"items": get_creators(limit)}


@router.get("/api/opportunities")
def opportunities(
    limit: int = Query(30, ge=1, le=100),
    category: str = Query(default="", max_length=80),
):
    normalized_category = category.strip()
    return {"items": get_opportunities(limit, normalized_category), "category": normalized_category}


@router.get("/api/events")
def events(limit: int = Query(30, ge=1, le=100)):
    return {"items": list_events(limit)}
