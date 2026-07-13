"""Workspace membership and invitation endpoints."""

from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from psycopg2.errors import UniqueViolation

from deps import get_current_user
from saas_db import (
    accept_workspace_invitation,
    create_workspace_invitation,
    get_workspace_for_user,
    get_workspace_invitation,
    get_workspace_role,
    list_workspace_members,
    update_workspace_member_role,
)


router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])
VALID_ROLES = frozenset({"admin", "member"})


class RoleRequest(BaseModel):
    role: str

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in VALID_ROLES:
            raise ValueError("role must be admin or member")
        return value


class InvitationRequest(BaseModel):
    email: str
    role: str = "member"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("A valid email address is required")
        return value

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in VALID_ROLES:
            raise ValueError("role must be admin or member")
        return value


def _workspace_id(user: dict, header: str | None, path_workspace_id: str | None = None) -> str:
    requested = path_workspace_id or header or user.get("workspace_id")
    try:
        return get_workspace_for_user(str(user["id"]), requested)
    except (LookupError, PermissionError) as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


def _require_manager(user: dict, workspace_id: str) -> None:
    role = get_workspace_role(str(user["id"]), workspace_id)
    if role not in {"owner", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace manager permission required")


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@router.get("")
def workspaces(user: dict = Depends(get_current_user)):
    from saas_db import list_workspaces

    return {"items": list_workspaces(str(user["id"]))}


@router.get("/{workspace_id}/members")
def members(workspace_id: str, user: dict = Depends(get_current_user)):
    workspace_id = _workspace_id(user, None, workspace_id)
    return {"items": list_workspace_members(workspace_id)}


@router.patch("/{workspace_id}/members/{member_id}")
def update_member(
    workspace_id: str,
    member_id: str,
    payload: RoleRequest,
    user: dict = Depends(get_current_user),
):
    workspace_id = _workspace_id(user, None, workspace_id)
    _require_manager(user, workspace_id)
    try:
        return update_workspace_member_role(workspace_id, member_id, payload.role)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/{workspace_id}/invitations", status_code=status.HTTP_201_CREATED)
def invite_member(
    workspace_id: str,
    payload: InvitationRequest,
    user: dict = Depends(get_current_user),
):
    workspace_id = _workspace_id(user, None, workspace_id)
    _require_manager(user, workspace_id)
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=max(1, int(os.getenv("INVITATION_TTL_DAYS", "7"))))
    try:
        invitation = create_workspace_invitation(
            workspace_id,
            str(user["id"]),
            payload.email,
            payload.role,
            _token_hash(raw_token),
            expires_at,
        )
    except UniqueViolation as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A pending invitation already exists for this email") from exc
    # Until an email provider is configured, development can display the one-time token.
    if os.getenv("APP_ENV", "development").lower() == "production":
        return {**invitation, "invite_token": None}
    return {**invitation, "invite_token": raw_token}


@router.post("/invitations/{token}/accept")
def accept_invitation(token: str, user: dict = Depends(get_current_user)):
    invitation = get_workspace_invitation(_token_hash(token))
    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation is invalid or expired")
    if invitation["email"].lower() != str(user["email"]).lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invitation email does not match account")
    try:
        return accept_workspace_invitation(str(invitation["id"]), str(user["id"]), str(user["email"]))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
