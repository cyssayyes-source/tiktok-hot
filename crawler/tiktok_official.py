"""Authorized TikTok Research API client.

The Research API is access-controlled and is only enabled when an approved
client access token is configured. It is intentionally kept separate from the
browser fallback so production cannot silently bypass TikTok authorization.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from telemetry import ScrapeTelemetry


class TikTokOfficialApiError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class TikTokResearchClient:
    ENDPOINT = "https://open.tiktokapis.com/v2/research/video/query/"
    FIELDS = ",".join(
        (
            "id",
            "video_description",
            "create_time",
            "region_code",
            "share_count",
            "view_count",
            "like_count",
            "comment_count",
            "username",
            "hashtag_names",
            "video_duration",
        )
    )

    def __init__(self, access_token: str, telemetry: ScrapeTelemetry):
        self.access_token = access_token.strip()
        self.telemetry = telemetry

    async def query_videos(
        self,
        *,
        region: str,
        keyword: str = "",
        count: int = 30,
    ) -> list[dict[str, Any]]:
        end_date = datetime.now(timezone.utc).date()
        start_date = end_date - timedelta(days=29)
        conditions: list[dict[str, Any]] = [
            {
                "operation": "IN",
                "field_name": "region_code",
                "field_values": [region.upper()],
            }
        ]
        if keyword.strip():
            conditions.append(
                {
                    "operation": "EQ",
                    "field_name": "keyword",
                    "field_values": [keyword.strip()],
                }
            )
        payload = {
            "query": {"and": conditions},
            "max_count": min(max(int(count), 1), 100),
            "cursor": 0,
            "start_date": start_date.strftime("%Y%m%d"),
            "end_date": end_date.strftime("%Y%m%d"),
            "is_random": False,
        }
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    self.ENDPOINT,
                    params={"fields": self.FIELDS},
                    headers=headers,
                    json=payload,
                )
        except httpx.HTTPError as exc:
            self.telemetry.mark_network_error()
            raise TikTokOfficialApiError(f"TikTok Research API request failed: {exc}") from exc

        self.telemetry.observe_response(response.status_code, str(response.url))
        try:
            response_payload = response.json()
        except ValueError as exc:
            raise TikTokOfficialApiError(
                f"TikTok Research API returned invalid JSON (HTTP {response.status_code})",
                response.status_code,
            ) from exc

        if response.status_code >= 400:
            error = response_payload.get("error") or {}
            code = error.get("code") or response.status_code
            message = error.get("message") or response.text[:500]
            raise TikTokOfficialApiError(f"TikTok Research API {code}: {message}", response.status_code)

        error = response_payload.get("error") or {}
        if error and error.get("code") not in (None, "", "ok", 0):
            code = str(error.get("code"))
            if "scope" in code or "auth" in code or "permission" in code:
                self.telemetry.mark_signal("http_403")
            raise TikTokOfficialApiError(f"TikTok Research API {code}: {error.get('message', '')}", response.status_code)

        data = response_payload.get("data") or {}
        videos = data.get("videos") or []
        return [self._normalise_video(video, region) for video in videos if isinstance(video, dict)]

    @staticmethod
    def _normalise_video(video: dict[str, Any], region: str) -> dict[str, Any]:
        video_id = str(video.get("id") or video.get("video_id") or "")
        username = str(video.get("username") or "")
        share_url = f"https://www.tiktok.com/@{username}/video/{video_id}" if username and video_id else ""
        return {
            "id": video_id,
            "desc": video.get("video_description") or "",
            "authorName": username,
            "authorUsername": username,
            "authorAvatar": "",
            "playCount": video.get("view_count") or 0,
            "likeCount": video.get("like_count") or 0,
            "commentCount": video.get("comment_count") or 0,
            "shareCount": video.get("share_count") or 0,
            "saveCount": video.get("favorites_count") or 0,
            "duration": video.get("video_duration") or 0,
            "coverUrl": "",
            "videoUrl": share_url,
            "musicTitle": str(video.get("music_id") or ""),
            "hashtags": video.get("hashtag_names") or [],
            "createTime": video.get("create_time") or "",
            "region": video.get("region_code") or region,
            "platform": "tiktok",
        }
