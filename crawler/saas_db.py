"""Persistence helpers for accounts, workspaces, jobs, analytics and watchlists."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from psycopg2.extras import Json

from db import connection


def _id() -> str:
    return uuid.uuid4().hex


def create_user_account(email: str, password_hash: str, display_name: str) -> dict[str, Any]:
    user_id = _id()
    workspace_id = _id()
    workspace_name = f"{display_name or email.split('@')[0]} 的工作区"
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (id, email, password_hash, display_name)
                VALUES (%s, %s, %s, %s)
                RETURNING id, email, display_name, created_at
                """,
                (user_id, email.lower().strip(), password_hash, display_name.strip()),
            )
            user = dict(cur.fetchone())
            cur.execute(
                "INSERT INTO workspaces (id, name, created_by) VALUES (%s, %s, %s)",
                (workspace_id, workspace_name, user_id),
            )
            cur.execute(
                """
                INSERT INTO workspace_members (workspace_id, user_id, role)
                VALUES (%s, %s, 'owner')
                """,
                (workspace_id, user_id),
            )
        conn.commit()
    user["workspace_id"] = workspace_id
    return user


def get_user_by_email(email: str) -> dict[str, Any] | None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE email=%s", (email.lower().strip(),))
            row = cur.fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: str) -> dict[str, Any] | None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, email, display_name, created_at FROM users WHERE id=%s", (user_id,))
            row = cur.fetchone()
    return dict(row) if row else None


def create_refresh_token(user_id: str, token_hash: str, expires_at: datetime) -> str:
    token_id = _id()
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at) VALUES (%s, %s, %s, %s)",
                (token_id, user_id, token_hash, expires_at),
            )
        conn.commit()
    return token_id


def get_refresh_token(token_hash: str) -> dict[str, Any] | None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM refresh_tokens
                WHERE token_hash=%s AND revoked_at IS NULL AND expires_at > NOW()
                """,
                (token_hash,),
            )
            row = cur.fetchone()
    return dict(row) if row else None


def revoke_refresh_token(token_hash: str) -> None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE refresh_tokens SET revoked_at=NOW() WHERE token_hash=%s AND revoked_at IS NULL",
                (token_hash,),
            )
        conn.commit()


def list_workspaces(user_id: str) -> list[dict[str, Any]]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT w.id, w.name, wm.role
                FROM workspaces w
                JOIN workspace_members wm ON wm.workspace_id=w.id
                WHERE wm.user_id=%s ORDER BY w.created_at
                """,
                (user_id,),
            )
            return [dict(row) for row in cur.fetchall()]


def get_workspace_for_user(user_id: str, workspace_id: str | None = None) -> str:
    workspaces = list_workspaces(user_id)
    if not workspaces:
        raise LookupError("No workspace is available for this user")
    if workspace_id:
        if not any(item["id"] == workspace_id for item in workspaces):
            raise PermissionError("Workspace access denied")
        return workspace_id
    return str(workspaces[0]["id"])


def write_audit_log(user_id: str | None, workspace_id: str | None, action: str, metadata: dict[str, Any] | None = None) -> None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_logs (user_id, workspace_id, action, metadata) VALUES (%s, %s, %s, %s)",
                (user_id, workspace_id, action, Json(metadata or {})),
            )
        conn.commit()


def create_scrape_job(
    workspace_id: str,
    user_id: str,
    mode: str,
    region: str,
    keyword: str,
    count: int,
    proxy: str,
    idempotency_key: str = "",
) -> dict[str, Any]:
    job_id = _id()
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO scrape_jobs
                    (id, workspace_id, requested_by, mode, region, keyword, count, proxy, idempotency_key)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (job_id, workspace_id, user_id, mode, region, keyword, count, proxy, idempotency_key or None),
            )
            row = dict(cur.fetchone())
        conn.commit()
    return row


def get_scrape_job(job_id: str, workspace_id: str | None = None) -> dict[str, Any] | None:
    with connection() as conn:
        with conn.cursor() as cur:
            if workspace_id:
                cur.execute("SELECT * FROM scrape_jobs WHERE id=%s AND workspace_id=%s", (job_id, workspace_id))
            else:
                cur.execute("SELECT * FROM scrape_jobs WHERE id=%s", (job_id,))
            row = cur.fetchone()
    return dict(row) if row else None


def get_scrape_job_by_idempotency(workspace_id: str, idempotency_key: str) -> dict[str, Any] | None:
    if not idempotency_key:
        return None
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM scrape_jobs WHERE workspace_id=%s AND idempotency_key=%s",
                (workspace_id, idempotency_key),
            )
            row = cur.fetchone()
    return dict(row) if row else None


def count_active_scrape_jobs(workspace_id: str) -> int:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS count FROM scrape_jobs WHERE workspace_id=%s AND state IN ('queued', 'running')",
                (workspace_id,),
            )
            return int(cur.fetchone()["count"])


def list_scrape_jobs(workspace_id: str, limit: int = 30) -> list[dict[str, Any]]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM scrape_jobs WHERE workspace_id=%s ORDER BY created_at DESC LIMIT %s",
                (workspace_id, limit),
            )
            return [dict(row) for row in cur.fetchall()]


def update_scrape_job(job_id: str, **changes: Any) -> None:
    allowed = {"state", "error", "result_count", "started_at", "finished_at"}
    updates = [(key, value) for key, value in changes.items() if key in allowed]
    if not updates:
        return
    assignments = ", ".join(f"{key}=%s" for key, _ in updates)
    values = [value for _, value in updates] + [job_id]
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"UPDATE scrape_jobs SET {assignments} WHERE id=%s", values)
        conn.commit()


def cancel_scrape_job(job_id: str, workspace_id: str) -> dict[str, Any] | None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE scrape_jobs
                SET state='canceled', error='Canceled by user', finished_at=NOW()
                WHERE id=%s AND workspace_id=%s AND state IN ('queued', 'running')
                RETURNING *
                """,
                (job_id, workspace_id),
            )
            row = cur.fetchone()
        conn.commit()
    return dict(row) if row else None


def list_events(limit: int = 30) -> list[dict[str, Any]]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM events ORDER BY starts_at ASC LIMIT %s", (limit,))
            return [dict(row) for row in cur.fetchall()]


def get_market_trends(category: str = "", granularity: str = "day", limit: int = 31) -> list[dict[str, Any]]:
    date_format = {"day": "MM/DD", "week": "IYYY-\"W\"IW", "month": "YYYY-MM"}.get(granularity, "MM/DD")
    category_filter = "AND category=%s" if category else ""
    with connection() as conn:
        with conn.cursor() as cur:
            metric_params: list[Any] = [date_format]
            if category:
                metric_params.append(category)
            metric_params.extend([date_format, limit])
            cur.execute(
                f"""
                SELECT TO_CHAR(captured_at, %s) AS date,
                       SUM(vm.play_count)::bigint AS plays,
                       SUM(vm.like_count)::bigint AS likes,
                       COUNT(DISTINCT video_id)::int AS videos
                FROM video_metrics vm
                JOIN videos v ON v.id=vm.video_id
                WHERE 1=1 {category_filter}
                GROUP BY TO_CHAR(captured_at, %s), captured_at::date
                ORDER BY captured_at::date DESC LIMIT %s
                """,
                tuple(metric_params),
            )
            rows = [dict(row) for row in reversed(cur.fetchall())]
            if rows:
                return rows

            cur.execute(
                f"""
                SELECT LEFT(crawled_at, 10) AS date,
                       SUM(play_count)::bigint AS plays,
                       SUM(like_count)::bigint AS likes,
                       COUNT(*)::int AS videos
                FROM videos
                WHERE crawled_at <> '' {category_filter}
                GROUP BY LEFT(crawled_at, 10)
                ORDER BY LEFT(crawled_at, 10) DESC LIMIT %s
                """,
                (category, limit) if category else (limit,),
            )
            return [dict(row) for row in reversed(cur.fetchall())]


def get_market_breakdown(view: str = "category", limit: int = 8) -> list[dict[str, Any]]:
    if view == "creator":
        name_expr = "COALESCE(NULLIF(author_username, ''), '未知创作者')"
    elif view == "category":
        name_expr = "COALESCE(NULLIF(category, ''), '未分类')"
    else:
        return []
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {name_expr} AS name,
                       SUM(play_count)::bigint AS value,
                       COUNT(*)::int AS videos
                FROM videos
                GROUP BY {name_expr}
                ORDER BY value DESC LIMIT %s
                """,
                (limit,),
            )
            return [dict(row) for row in cur.fetchall()]


def get_creators(limit: int = 20) -> list[dict[str, Any]]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT ROW_NUMBER() OVER (ORDER BY SUM(play_count) DESC)::int AS rank,
                       COALESCE(NULLIF(author_username, ''), '未知创作者') AS name,
                       COUNT(*)::int AS videos,
                       SUM(play_count)::bigint AS total_plays,
                       AVG(play_count)::bigint AS avg_plays,
                       COALESCE(MAX(category), '未分类') AS category
                FROM videos
                GROUP BY COALESCE(NULLIF(author_username, ''), '未知创作者')
                ORDER BY total_plays DESC LIMIT %s
                """,
                (limit,),
            )
            return [dict(row) for row in cur.fetchall()]


def get_opportunities(limit: int = 30) -> list[dict[str, Any]]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 'category' AS type,
                       COALESCE(NULLIF(category, ''), '未分类') AS title,
                       COUNT(*)::int AS video_count,
                       SUM(play_count)::bigint AS total_plays,
                       AVG(play_count)::bigint AS avg_plays,
                       '' AS change
                FROM videos
                GROUP BY COALESCE(NULLIF(category, ''), '未分类')
                ORDER BY total_plays DESC LIMIT %s
                """,
                (limit,),
            )
            return [dict(row) for row in cur.fetchall()]


def list_watchlists(workspace_id: str) -> list[dict[str, Any]]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT w.*, COUNT(i.video_id)::int AS item_count
                FROM watchlists w
                LEFT JOIN watchlist_items i ON i.watchlist_id=w.id
                WHERE w.workspace_id=%s
                GROUP BY w.id ORDER BY w.created_at
                """,
                (workspace_id,),
            )
            return [dict(row) for row in cur.fetchall()]


def create_watchlist(workspace_id: str, user_id: str, name: str) -> dict[str, Any]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO watchlists (id, workspace_id, name, created_by) VALUES (%s, %s, %s, %s) RETURNING *",
                (_id(), workspace_id, name.strip() or "默认选品清单", user_id),
            )
            row = dict(cur.fetchone())
        conn.commit()
    row["item_count"] = 0
    return row


def add_watchlist_item(watchlist_id: str, video_id: str, workspace_id: str) -> None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO watchlist_items (watchlist_id, video_id)
                SELECT w.id, %s FROM watchlists w
                WHERE w.id=%s AND w.workspace_id=%s
                ON CONFLICT DO NOTHING
                """,
                (video_id, watchlist_id, workspace_id),
            )
            if cur.rowcount == 0:
                raise LookupError("Watchlist or video does not exist")
        conn.commit()


def remove_watchlist_item(watchlist_id: str, video_id: str, workspace_id: str) -> None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM watchlist_items i USING watchlists w
                WHERE i.watchlist_id=w.id AND i.watchlist_id=%s
                  AND i.video_id=%s AND w.workspace_id=%s
                """,
                (watchlist_id, video_id, workspace_id),
            )
        conn.commit()


def get_watchlist_items(watchlist_id: str, workspace_id: str) -> list[dict[str, Any]]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT v.* FROM videos v
                JOIN watchlist_items i ON i.video_id=v.id
                JOIN watchlists w ON w.id=i.watchlist_id
                WHERE i.watchlist_id=%s AND w.workspace_id=%s
                ORDER BY i.created_at DESC
                """,
                (watchlist_id, workspace_id),
            )
            return [dict(row) for row in cur.fetchall()]
