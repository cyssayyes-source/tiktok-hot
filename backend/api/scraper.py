from __future__ import annotations

import os
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from psycopg2.errors import UniqueViolation
from pydantic import BaseModel, Field, field_validator, model_validator

from deps import get_current_user
from jobs import cancel_local_job, dispatch_scrape
from saas_db import (
    cancel_scrape_job as persist_cancel_scrape_job,
    count_active_scrape_jobs,
    create_scrape_job,
    get_scrape_job,
    get_scrape_job_by_idempotency,
    get_workspace_for_user,
    list_scrape_jobs,
    write_audit_log,
)


router = APIRouter(prefix="/api/scraper", tags=["scraper"])
VALID_REGIONS = frozenset({"US", "JP", "KR", "GB", "ID", "CN", "BR", "FR", "DE", "CA"})


class ScrapeRequest(BaseModel):
    mode: Literal["trending", "search"] = "trending"
    region: str = "US"
    keyword: str = ""
    count: int = Field(default=30, ge=1, le=100)
    proxy: str = ""

    @field_validator("region")
    @classmethod
    def check_region(cls, value: str) -> str:
        value = value.strip().upper()
        if value and value not in VALID_REGIONS:
            raise ValueError(f"region must be one of: {', '.join(sorted(VALID_REGIONS))}")
        return value

    @field_validator("keyword", "proxy")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def check_search_keyword(self):
        if self.mode == "search" and not self.keyword:
            raise ValueError("keyword is required when mode is search")
        if self.proxy and os.getenv("ALLOW_USER_PROXIES", "false").lower() != "true":
            raise ValueError("User supplied proxies are disabled")
        return self


def _workspace_id(user: dict, header: str | None) -> str:
    try:
        return get_workspace_for_user(str(user["id"]), header or user.get("workspace_id"))
    except (LookupError, PermissionError) as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post("/run", status_code=status.HTTP_202_ACCEPTED)
def trigger_scrape(
    req: ScrapeRequest,
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
    idempotency_key: str | None = Header(default=None, max_length=128, alias="Idempotency-Key"),
):
    workspace_id = _workspace_id(user, workspace_header)
    key = (idempotency_key or "").strip()
    existing = get_scrape_job_by_idempotency(workspace_id, key)
    if existing:
        return {"job_id": existing["id"], "state": existing["state"], "queue": "existing", "mode": existing["mode"], "region": existing["region"], "keyword": existing["keyword"] or None}
    max_active = max(1, int(os.getenv("MAX_ACTIVE_JOBS_PER_WORKSPACE", "2")))
    if count_active_scrape_jobs(workspace_id) >= max_active:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Workspace scrape concurrency limit reached")
    try:
        job = create_scrape_job(
            workspace_id=workspace_id,
            user_id=str(user["id"]),
            mode=req.mode,
            region=req.region,
            keyword=req.keyword,
            count=req.count,
            proxy=req.proxy,
            idempotency_key=key,
        )
    except UniqueViolation:
        existing = get_scrape_job_by_idempotency(workspace_id, key)
        if existing:
            return {"job_id": existing["id"], "state": existing["state"], "queue": "existing", "mode": existing["mode"], "region": existing["region"], "keyword": existing["keyword"] or None}
        raise
    queue = dispatch_scrape(str(job["id"]))
    write_audit_log(str(user["id"]), workspace_id, "scrape.job_created", {"job_id": job["id"], "queue": queue})
    return {
        "job_id": job["id"],
        "state": "queued",
        "queue": queue,
        "mode": req.mode,
        "region": req.region,
        "keyword": req.keyword or None,
    }


@router.get("/jobs")
def jobs(
    limit: int = Query(30, ge=1, le=100),
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    return {"jobs": list_scrape_jobs(_workspace_id(user, workspace_header), limit)}


@router.get("/jobs/{job_id}")
def job_status(
    job_id: str,
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    job = get_scrape_job(job_id, _workspace_id(user, workspace_header))
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scrape job not found")
    return job


@router.post("/jobs/{job_id}/cancel")
def cancel_job(
    job_id: str,
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    workspace_id = _workspace_id(user, workspace_header)
    existing = get_scrape_job(job_id, workspace_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scrape job not found")
    if existing["state"] not in {"queued", "running"}:
        return existing
    canceled = persist_cancel_scrape_job(job_id, workspace_id)
    cancel_local_job(job_id)
    write_audit_log(str(user["id"]), workspace_id, "scrape.job_canceled", {"job_id": job_id})
    return canceled or get_scrape_job(job_id, workspace_id)


@router.get("/status")
def legacy_status(
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    job_list = list_scrape_jobs(_workspace_id(user, workspace_header), 1)
    return job_list[0] if job_list else {"state": "idle", "error": None}
