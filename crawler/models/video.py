from pydantic import BaseModel
from datetime import datetime
from typing import Optional


class TikTokVideo(BaseModel):
    video_id: str
    title: str
    description: str
    author_name: str
    author_username: str
    author_avatar: str
    play_count: int
    like_count: int
    comment_count: int
    share_count: int
    save_count: int
    duration: int
    cover_url: str
    video_url: str
    music_title: str
    hashtags: list[str]
    region: str
    platform: str = "tiktok"
    crawled_at: str = ""
    create_time: str = ""


class TrendingRequest(BaseModel):
    keyword: str = ""
    count: int = 30
    region: str = "US"
