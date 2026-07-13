"""PostgreSQL access layer with pooled connections and versioned migrations."""

from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

import psycopg2
from loguru import logger
from psycopg2.extras import RealDictCursor, execute_values
from psycopg2.pool import ThreadedConnectionPool

from migrations import apply_migrations

try:
    from config import PG_DB, PG_HOST, PG_PASSWORD, PG_PORT, PG_USER
except ImportError:
    PG_HOST = os.getenv("PG_HOST", "localhost")
    PG_PORT = int(os.getenv("PG_PORT", "5432"))
    PG_USER = os.getenv("PG_USER", "postgres")
    PG_PASSWORD = os.getenv("PG_PASSWORD", "")
    PG_DB = os.getenv("PG_DB", "tiktok_hot")


POOL_MIN = max(1, int(os.getenv("DB_POOL_MIN", "1")))
POOL_MAX = max(POOL_MIN, int(os.getenv("DB_POOL_MAX", "10")))
_pool: ThreadedConnectionPool | None = None
_pool_lock = threading.Lock()


def _get_pool() -> ThreadedConnectionPool:
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = ThreadedConnectionPool(
                    POOL_MIN,
                    POOL_MAX,
                    host=PG_HOST,
                    port=PG_PORT,
                    user=PG_USER,
                    password=PG_PASSWORD,
                    dbname=PG_DB,
                    cursor_factory=RealDictCursor,
                )
    return _pool


def get_connection() -> Any:
    """Borrow a connection. Call ``release_connection`` when finished."""
    return _get_pool().getconn()


def release_connection(conn: Any) -> None:
    pool = _get_pool()
    try:
        if conn.closed:
            pool.putconn(conn, close=True)
        else:
            pool.putconn(conn)
    except Exception:
        try:
            pool.putconn(conn, close=True)
        except Exception:
            logger.exception("Failed to return database connection to pool")


@contextmanager
def connection() -> Iterator[Any]:
    conn = get_connection()
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        release_connection(conn)


def close_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.closeall()
            _pool = None


def init_db() -> None:
    with connection() as conn:
        apply_migrations(conn)
    logger.info("Database initialized: {}@{}:{}", PG_DB, PG_HOST, PG_PORT)


def _video_row(video: dict[str, Any]) -> tuple[Any, ...] | None:
    video_id = str(video.get("id", "")).strip()
    if not video_id:
        return None
    return (
        video_id,
        video.get("desc", video.get("title", "")),
        video.get("desc", video.get("description", "")),
        video.get("authorName", video.get("author_name", "")),
        video.get("authorUsername", video.get("author_username", "")),
        video.get("authorAvatar", video.get("author_avatar", "")),
        video.get("playCount", video.get("play_count", 0)) or 0,
        video.get("likeCount", video.get("like_count", 0)) or 0,
        video.get("commentCount", video.get("comment_count", 0)) or 0,
        video.get("shareCount", video.get("share_count", 0)) or 0,
        video.get("saveCount", video.get("save_count", 0)) or 0,
        video.get("duration", 0) or 0,
        video.get("coverUrl", video.get("cover_url", "")),
        video.get("videoUrl", video.get("video_url", "")),
        video.get("musicTitle", video.get("music_title", "")),
        json.dumps(video.get("hashtags", []), ensure_ascii=False)
        if isinstance(video.get("hashtags", []), list)
        else video.get("hashtags", ""),
        video.get("region", "") or "",
        video.get("platform", "tiktok") or "tiktok",
        video.get("category", "") or "",
        video.get("createTime", video.get("create_time", "")) or "",
        video.get("crawled_at", datetime.now(timezone.utc).isoformat()),
    )


def save_videos(videos: list[dict[str, Any]]) -> int:
    rows = [row for video in videos if (row := _video_row(video)) is not None]
    if not rows:
        return 0

    upsert_sql = """
        INSERT INTO videos
        (id, title, description, author_name, author_username, author_avatar,
         play_count, like_count, comment_count, share_count, save_count, duration,
         cover_url, video_url, music_title, hashtags, region, platform, category,
         create_time, crawled_at)
        VALUES %s
        ON CONFLICT (id) DO UPDATE SET
            title=EXCLUDED.title,
            description=EXCLUDED.description,
            author_name=EXCLUDED.author_name,
            author_username=EXCLUDED.author_username,
            author_avatar=EXCLUDED.author_avatar,
            play_count=EXCLUDED.play_count,
            like_count=EXCLUDED.like_count,
            comment_count=EXCLUDED.comment_count,
            share_count=EXCLUDED.share_count,
            save_count=EXCLUDED.save_count,
            duration=EXCLUDED.duration,
            cover_url=EXCLUDED.cover_url,
            video_url=EXCLUDED.video_url,
            music_title=EXCLUDED.music_title,
            hashtags=EXCLUDED.hashtags,
            region=EXCLUDED.region,
            platform=EXCLUDED.platform,
            category=EXCLUDED.category,
            create_time=EXCLUDED.create_time,
            crawled_at=EXCLUDED.crawled_at
    """
    metric_rows = [(row[0], row[6], row[7], row[8], datetime.now(timezone.utc)) for row in rows]
    with connection() as conn:
        with conn.cursor() as cur:
            execute_values(cur, upsert_sql, rows, page_size=200)
            execute_values(
                cur,
                """
                INSERT INTO video_metrics
                    (video_id, play_count, like_count, comment_count, captured_at)
                VALUES %s
                ON CONFLICT (video_id, captured_at) DO NOTHING
                """,
                metric_rows,
                page_size=200,
            )
        conn.commit()
    logger.info("Saved {}/{} videos to database", len(rows), len(videos))
    return len(rows)


def get_trending_page(limit: int = 50, offset: int = 0, region: str = "") -> dict[str, Any]:
    where = "WHERE region=%s" if region else ""
    params: tuple[Any, ...] = (region, limit, offset) if region else (limit, offset)
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT *, COUNT(*) OVER() AS _total
                FROM videos {where}
                ORDER BY play_count DESC, crawled_at DESC, id
                LIMIT %s OFFSET %s
                """,
                params,
            )
            rows = [dict(row) for row in cur.fetchall()]
    total = int(rows[0].pop("_total", 0)) if rows else 0
    for row in rows:
        row.pop("_total", None)
    return {"videos": rows, "total": total}


def get_trending_videos(limit: int = 50, offset: int = 0, region: str = "") -> list[dict[str, Any]]:
    return get_trending_page(limit, offset, region)["videos"]


def count_trending_videos(region: str = "") -> int:
    with connection() as conn:
        with conn.cursor() as cur:
            if region:
                cur.execute("SELECT COUNT(*) AS count FROM videos WHERE region=%s", (region,))
            else:
                cur.execute("SELECT COUNT(*) AS count FROM videos")
            return int(cur.fetchone()["count"])


def _search_pattern(keyword: str) -> str:
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def search_page(keyword: str, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    pattern = _search_pattern(keyword)
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT *, COUNT(*) OVER() AS _total
                FROM videos
                WHERE (COALESCE(title, '') || ' ' || COALESCE(description, '') || ' ' || COALESCE(author_name, '')) ILIKE %s ESCAPE '\\'
                ORDER BY play_count DESC, crawled_at DESC, id
                LIMIT %s OFFSET %s
                """,
                (pattern, limit, offset),
            )
            rows = [dict(row) for row in cur.fetchall()]
    total = int(rows[0].pop("_total", 0)) if rows else 0
    for row in rows:
        row.pop("_total", None)
    return {"videos": rows, "total": total}


def search_videos(keyword: str, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    return search_page(keyword, limit, offset)["videos"]


def count_search_videos(keyword: str) -> int:
    pattern = _search_pattern(keyword)
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) AS count FROM videos
                WHERE (COALESCE(title, '') || ' ' || COALESCE(description, '') || ' ' || COALESCE(author_name, '')) ILIKE %s ESCAPE '\\'
                """,
                (pattern,),
            )
            return int(cur.fetchone()["count"])


def get_video_stats() -> dict[str, Any]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) AS total_videos,
                       COALESCE(SUM(play_count), 0)::bigint AS total_plays,
                       COALESCE(AVG(play_count), 0)::double precision AS avg_plays,
                       COALESCE(AVG(like_count), 0)::double precision AS avg_likes,
                       COUNT(DISTINCT NULLIF(author_username, '')) AS unique_authors,
                       COUNT(DISTINCT NULLIF(region, '')) AS regions,
                       MAX(NULLIF(crawled_at, '')) AS latest_crawled_at
                FROM videos
                """
            )
            result = dict(cur.fetchone())
            cur.execute(
                """
                SELECT platform, COUNT(*)::int AS count
                FROM videos GROUP BY platform ORDER BY count DESC
                """
            )
            result["platforms"] = {row["platform"]: row["count"] for row in cur.fetchall()}
    return result


if __name__ == "__main__":
    init_db()
