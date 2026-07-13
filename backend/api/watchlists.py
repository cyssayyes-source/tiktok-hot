from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from deps import get_current_user
from saas_db import (
    add_watchlist_item,
    create_watchlist,
    get_watchlist_items,
    get_workspace_for_user,
    list_watchlists,
    remove_watchlist_item,
)


router = APIRouter(prefix="/api/watchlists", tags=["watchlists"])


class WatchlistRequest(BaseModel):
    name: str = Field(default="默认选品清单", min_length=1, max_length=80)


class WatchlistItemRequest(BaseModel):
    video_id: str = Field(min_length=1, max_length=200)


def _workspace_id(user: dict, header: str | None) -> str:
    try:
        return get_workspace_for_user(str(user["id"]), header or user.get("workspace_id"))
    except (LookupError, PermissionError) as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("")
def get_watchlists(
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    return {"items": list_watchlists(_workspace_id(user, workspace_header))}


@router.post("", status_code=status.HTTP_201_CREATED)
def create(
    payload: WatchlistRequest,
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    workspace_id = _workspace_id(user, workspace_header)
    return create_watchlist(workspace_id, str(user["id"]), payload.name)


@router.get("/{watchlist_id}/items")
def items(
    watchlist_id: str,
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    return {"items": get_watchlist_items(watchlist_id, _workspace_id(user, workspace_header))}


@router.post("/{watchlist_id}/items", status_code=status.HTTP_201_CREATED)
def add_item(
    watchlist_id: str,
    payload: WatchlistItemRequest,
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    try:
        add_watchlist_item(watchlist_id, payload.video_id, _workspace_id(user, workspace_header))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"watchlist_id": watchlist_id, "video_id": payload.video_id}


@router.delete("/{watchlist_id}/items/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_item(
    watchlist_id: str,
    video_id: str,
    user: dict = Depends(get_current_user),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-Id"),
):
    remove_watchlist_item(watchlist_id, video_id, _workspace_id(user, workspace_header))
