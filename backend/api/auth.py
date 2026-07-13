from __future__ import annotations

import os
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Cookie, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator

from saas_db import (
    create_user_account,
    get_refresh_token,
    get_user_by_email,
    get_user_by_id,
    list_workspaces,
    revoke_refresh_token,
)
from security import (
    REFRESH_COOKIE,
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)


router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=10, max_length=128)
    display_name: str = Field(default="", max_length=80)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("A valid email address is required")
        return value


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict
    workspaces: list[dict]


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=int(os.getenv("REFRESH_TOKEN_TTL_DAYS", "30")) * 86400,
        httponly=True,
        secure=os.getenv("APP_ENV", "development").lower() == "production",
        samesite="lax",
        path="/api/auth",
    )


def _issue_tokens(response: Response, user: dict, workspace_id: str) -> TokenResponse:
    refresh_token, _ = create_refresh_token(str(user["id"]))
    _set_refresh_cookie(response, refresh_token)
    return TokenResponse(
        access_token=create_access_token(str(user["id"]), workspace_id),
        user={"id": user["id"], "email": user["email"], "display_name": user.get("display_name", "")},
        workspaces=list_workspaces(str(user["id"])),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response):
    if get_user_by_email(str(payload.email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")
    user = create_user_account(str(payload.email), hash_password(payload.password), payload.display_name)
    return _issue_tokens(response, user, str(user["workspace_id"]))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response):
    user = get_user_by_email(str(payload.email))
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email or password is incorrect")
    workspaces = list_workspaces(str(user["id"]))
    if not workspaces:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No workspace is available")
    return _issue_tokens(response, user, str(workspaces[0]["id"]))


@router.post("/refresh", response_model=TokenResponse)
def refresh(response: Response, refresh_value: str | None = Cookie(default=None, alias=REFRESH_COOKIE)):
    if not refresh_value:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token is missing")
    record = get_refresh_token(hash_token(refresh_value))
    if not record:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token is invalid or expired")
    revoke_refresh_token(hash_token(refresh_value))
    user = get_user_by_id(str(record["user_id"]))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User no longer exists")
    workspaces = list_workspaces(str(user["id"]))
    return _issue_tokens(response, user, str(workspaces[0]["id"]))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, refresh_value: str | None = Cookie(default=None, alias=REFRESH_COOKIE)):
    if refresh_value:
        revoke_refresh_token(hash_token(refresh_value))
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth")


@router.get("/me")
def me(response: Response, refresh_value: str | None = Cookie(default=None, alias=REFRESH_COOKIE)):
    if not refresh_value:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    record = get_refresh_token(hash_token(refresh_value))
    if not record:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    user = get_user_by_id(str(record["user_id"]))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User no longer exists")
    return {"user": user, "workspaces": list_workspaces(str(user["id"]))}
