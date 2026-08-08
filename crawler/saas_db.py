"""Persistence helpers for accounts, workspaces, jobs, analytics and watchlists."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable

from psycopg2.extras import Json

from db import connection


_WORKSPACE_MEMBER_ROLES = frozenset({"admin", "member"})


def _id() -> str:
    return uuid.uuid4().hex


def _normalize_workspace_role(role: str) -> str:
    normalized = str(role).strip().lower()
    if normalized not in _WORKSPACE_MEMBER_ROLES:
        raise ValueError("role must be admin or member")
    return normalized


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


def list_workspace_members(workspace_id: str) -> list[dict[str, Any]]:
    """List members that belong to exactly one workspace."""
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT wm.workspace_id,
                       wm.user_id,
                       u.email,
                       u.display_name,
                       wm.role,
                       wm.created_at
                FROM workspace_members wm
                JOIN users u ON u.id=wm.user_id
                WHERE wm.workspace_id=%s
                ORDER BY CASE wm.role
                             WHEN 'owner' THEN 0
                             WHEN 'admin' THEN 1
                             ELSE 2
                         END,
                         wm.created_at ASC,
                         u.email ASC
                """,
                (workspace_id,),
            )
            return [dict(row) for row in cur.fetchall()]


def get_workspace_role(user_id: str, workspace_id: str) -> str | None:
    """Return a user's role only when the membership belongs to the workspace."""
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT role
                FROM workspace_members
                WHERE user_id=%s AND workspace_id=%s
                """,
                (user_id, workspace_id),
            )
            row = cur.fetchone()
    return str(row["role"]) if row else None


def create_workspace_invitation(
    workspace_id: str,
    created_by: str,
    email: str,
    role: str,
    token_hash: str,
    expires_at: datetime,
) -> dict[str, Any]:
    """Create a pending invitation after verifying the creator's membership."""
    normalized_email = email.strip().lower()
    if not normalized_email:
        raise ValueError("Invitation email is required")
    normalized_role = _normalize_workspace_role(role)
    if not token_hash.strip():
        raise ValueError("Invitation token hash is required")

    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO workspace_invitations
                    (id, workspace_id, email, role, token_hash, expires_at, created_by)
                SELECT %s, %s, %s, %s, %s, %s, %s
                FROM workspace_members
                WHERE workspace_id=%s AND user_id=%s
                RETURNING id, workspace_id, email, role, expires_at,
                          accepted_at, created_by, created_at
                """,
                (
                    _id(),
                    workspace_id,
                    normalized_email,
                    normalized_role,
                    token_hash.strip(),
                    expires_at,
                    created_by,
                    workspace_id,
                    created_by,
                ),
            )
            row = cur.fetchone()
            if not row:
                raise PermissionError("Invitation creator is not a workspace member")
        conn.commit()
    return dict(row)


def get_workspace_invitation(token_hash: str) -> dict[str, Any] | None:
    """Return only an unused, unexpired invitation for a hashed token."""
    if not token_hash.strip():
        return None
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, workspace_id, email, role, expires_at,
                       accepted_at, created_by, created_at
                FROM workspace_invitations
                WHERE token_hash=%s
                  AND accepted_at IS NULL
                  AND expires_at > CURRENT_TIMESTAMP
                """,
                (token_hash.strip(),),
            )
            row = cur.fetchone()
    return dict(row) if row else None


def accept_workspace_invitation(invite_id: str, user_id: str, email: str) -> dict[str, Any]:
    """Accept an invitation atomically and add the account to its workspace."""
    normalized_email = email.strip().lower()
    if not normalized_email:
        raise ValueError("Account email is required")

    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, email
                FROM users
                WHERE id=%s AND LOWER(email)=LOWER(%s)
                """,
                (user_id, normalized_email),
            )
            if not cur.fetchone():
                raise PermissionError("Invitation email does not match account")

            cur.execute(
                """
                SELECT id, workspace_id, email, role, expires_at, accepted_at
                FROM workspace_invitations
                WHERE id=%s
                FOR UPDATE
                """,
                (invite_id,),
            )
            invitation = cur.fetchone()
            if not invitation:
                raise LookupError("Invitation not found")
            if invitation["accepted_at"] is not None:
                raise LookupError("Invitation has already been accepted")
            if invitation["email"].strip().lower() != normalized_email:
                raise PermissionError("Invitation email does not match account")

            cur.execute(
                """
                SELECT 1
                FROM workspace_invitations
                WHERE id=%s AND expires_at > CURRENT_TIMESTAMP
                """,
                (invite_id,),
            )
            if not cur.fetchone():
                raise LookupError("Invitation is expired")

            cur.execute(
                """
                INSERT INTO workspace_members (workspace_id, user_id, role)
                VALUES (%s, %s, %s)
                ON CONFLICT (workspace_id, user_id) DO NOTHING
                """,
                (invitation["workspace_id"], user_id, invitation["role"]),
            )
            cur.execute(
                """
                SELECT role
                FROM workspace_members
                WHERE workspace_id=%s AND user_id=%s
                """,
                (invitation["workspace_id"], user_id),
            )
            member = cur.fetchone()
            cur.execute(
                """
                UPDATE workspace_invitations
                SET accepted_at=CURRENT_TIMESTAMP
                WHERE id=%s
                RETURNING accepted_at
                """,
                (invite_id,),
            )
            accepted = cur.fetchone()
        conn.commit()

    return {
        "invite_id": invite_id,
        "workspace_id": invitation["workspace_id"],
        "user_id": user_id,
        "email": normalized_email,
        "role": member["role"] if member else invitation["role"],
        "accepted_at": accepted["accepted_at"] if accepted else None,
    }


def update_workspace_member_role(workspace_id: str, user_id: str, role: str) -> dict[str, Any]:
    """Update a non-owner member's role without crossing workspace boundaries."""
    normalized_role = _normalize_workspace_role(role)
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT role
                FROM workspace_members
                WHERE workspace_id=%s AND user_id=%s
                FOR UPDATE
                """,
                (workspace_id, user_id),
            )
            current = cur.fetchone()
            if not current:
                raise LookupError("Workspace member not found")
            if current["role"] == "owner":
                raise PermissionError("The workspace owner role cannot be changed")

            cur.execute(
                """
                UPDATE workspace_members
                SET role=%s
                WHERE workspace_id=%s AND user_id=%s
                RETURNING workspace_id, user_id, role, created_at
                """,
                (normalized_role, workspace_id, user_id),
            )
            row = cur.fetchone()
        conn.commit()
    return dict(row)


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


def update_scrape_job(
    job_id: str,
    *,
    expected_states: Iterable[str] | None = None,
    **changes: Any,
) -> bool:
    """Update a job without overwriting a newer state transition.

    ``expected_states`` keeps task delivery at-least-once safe without adding
    another schema column. Existing callers that do not pass it retain the
    previous unconditional update behavior.
    """
    allowed = {"state", "error", "result_count", "started_at", "finished_at", "resume_at", "governance_reason"}
    updates = [(key, value) for key, value in changes.items() if key in allowed]
    if not updates:
        return False
    assignments = ", ".join(f"{key}=%s" for key, _ in updates)
    values = [value for _, value in updates] + [job_id]
    state_clause = ""
    if expected_states is not None:
        states = tuple(expected_states)
        if not states:
            return False
        state_clause = " AND state = ANY(%s)"
        values.append(list(states))
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"UPDATE scrape_jobs SET {assignments} WHERE id=%s{state_clause}", values)
            updated = cur.rowcount == 1
        conn.commit()
    return updated


def claim_scrape_job(job_id: str, stale_after_seconds: int) -> dict[str, Any] | None:
    """Atomically claim a queued job or recover one abandoned by a worker."""
    stale_after_seconds = max(1, int(stale_after_seconds))
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE scrape_jobs
                SET state='running', started_at=NOW(), finished_at=NULL, error=NULL
                WHERE id=%s
                  AND (
                      state='queued'
                      OR (
                          state='running'
                          AND started_at IS NOT NULL
                          AND started_at < NOW() - (%s * INTERVAL '1 second')
                      )
                  )
                RETURNING *
                """,
                (job_id, stale_after_seconds),
            )
            row = cur.fetchone()
        conn.commit()
    return dict(row) if row else None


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
            cur.execute(
                """
                SELECT id,
                       title,
                       description,
                       event_type,
                       starts_at,
                       source_url,
                       created_at,
                       COALESCE(NULLIF(source_type, ''),
                                CASE WHEN NULLIF(source_url, '') IS NULL
                                     THEN 'internal' ELSE 'external' END) AS source_type,
                       COALESCE(NULLIF(source_url, ''), 'internal') AS source,
                       COALESCE(data_freshness_at, created_at) AS data_freshness
                FROM events
                WHERE starts_at <= CURRENT_TIMESTAMP
                ORDER BY starts_at DESC
                LIMIT %s
                """,
                (limit,),
            )
            return [dict(row) for row in cur.fetchall()]


def get_market_trends(category: str = "", granularity: str = "day", limit: int = 31) -> list[dict[str, Any]]:
    bucket_unit, date_format = {
        "day": ("day", "YYYY-MM-DD"),
        "week": ("week", "IYYY-\"W\"IW"),
        "month": ("month", "YYYY-MM"),
    }.get(granularity, ("day", "YYYY-MM-DD"))
    category_filter = "AND COALESCE(NULLIF(v.category, ''), '未分类')=%s" if category else ""
    with connection() as conn:
        with conn.cursor() as cur:
            metric_params: list[Any] = [bucket_unit, bucket_unit, date_format]
            if category:
                metric_params.append(category)
            metric_params.append(limit)
            cur.execute(
                f"""
                WITH ranked_metrics AS (
                    SELECT date_trunc(%s, vm.captured_at) AS bucket,
                           vm.video_id,
                           vm.play_count,
                           vm.like_count,
                           ROW_NUMBER() OVER (
                               PARTITION BY vm.video_id, date_trunc(%s, vm.captured_at)
                               ORDER BY vm.captured_at DESC, vm.id DESC
                           ) AS snapshot_rank
                    FROM video_metrics vm
                    JOIN videos v ON v.id=vm.video_id
                    WHERE 1=1 {category_filter}
                )
                SELECT TO_CHAR(bucket, %s) AS date,
                       SUM(play_count)::bigint AS plays,
                       SUM(like_count)::bigint AS likes,
                       COUNT(*)::int AS videos
                FROM ranked_metrics
                WHERE snapshot_rank=1
                GROUP BY bucket
                ORDER BY bucket DESC
                LIMIT %s
                """,
                tuple(metric_params),
            )
            rows = [dict(row) for row in reversed(cur.fetchall())]
            if rows:
                return rows

            cur.execute(
                f"""
                WITH crawled_videos AS (
                    SELECT date_trunc(%s, LEFT(crawled_at, 10)::date::timestamp) AS bucket,
                           play_count,
                           like_count
                    FROM videos v
                    WHERE crawled_at ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}' {category_filter}
                )
                SELECT TO_CHAR(bucket, %s) AS date,
                       SUM(play_count)::bigint AS plays,
                       SUM(like_count)::bigint AS likes,
                       COUNT(*)::int AS videos
                FROM crawled_videos
                GROUP BY bucket
                ORDER BY bucket DESC
                LIMIT %s
                """,
                (bucket_unit, date_format, category, limit) if category else (bucket_unit, date_format, limit),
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


def get_opportunities(limit: int = 30, category: str = "") -> list[dict[str, Any]]:
    category_filter = "WHERE category_title=%s" if category else ""
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                WITH ranked_metrics AS (
                    SELECT vm.video_id,
                           vm.play_count,
                           vm.like_count,
                           vm.captured_at,
                           ROW_NUMBER() OVER (
                               PARTITION BY vm.video_id
                               ORDER BY vm.captured_at DESC, vm.id DESC
                           ) AS snapshot_rank
                    FROM video_metrics vm
                ),
                category_values AS (
                    SELECT COALESCE(NULLIF(v.category, ''), '未分类') AS category_title,
                           COALESCE(latest.play_count, v.play_count, 0)::bigint AS play_count,
                           COALESCE(latest.like_count, v.like_count, 0)::bigint AS like_count,
                           latest.play_count AS metric_play_count,
                           previous.play_count AS previous_metric_play_count,
                           CASE WHEN latest.captured_at IS NOT NULL
                                THEN latest.captured_at::text
                                ELSE NULLIF(v.crawled_at, '') END AS data_freshness,
                           CASE WHEN latest.video_id IS NULL THEN 'videos' ELSE 'video_metrics' END AS source
                    FROM videos v
                    LEFT JOIN ranked_metrics latest
                        ON latest.video_id=v.id AND latest.snapshot_rank=1
                    LEFT JOIN ranked_metrics previous
                        ON previous.video_id=v.id AND previous.snapshot_rank=2
                )
                SELECT 'category' AS type,
                       category_title AS title,
                       COUNT(*)::int AS video_count,
                       COALESCE(SUM(play_count), 0)::bigint AS total_plays,
                       COALESCE(AVG(play_count), 0)::double precision AS avg_plays,
                       CASE WHEN SUM(play_count) > 0
                            THEN SUM(like_count)::double precision / SUM(play_count)
                            ELSE 0::double precision END AS like_rate,
                       CASE WHEN SUM(previous_metric_play_count) > 0
                            THEN (SUM(metric_play_count) - SUM(previous_metric_play_count))::double precision
                                 / SUM(previous_metric_play_count)
                            ELSE NULL::double precision END AS growth_rate,
                       MAX(data_freshness) AS data_freshness,
                       CASE WHEN BOOL_OR(source='video_metrics')
                            THEN 'video_metrics' ELSE 'videos' END AS source
                FROM category_values
                {category_filter}
                GROUP BY category_title
                ORDER BY total_plays DESC
                LIMIT %s
                """,
                (category, limit) if category else (limit,),
            )
            rows = [dict(row) for row in cur.fetchall()]
            for row in rows:
                growth_rate = row.get("growth_rate")
                row["change"] = f"{float(growth_rate) * 100:+.1f}%" if growth_rate is not None else ""
            return rows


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
