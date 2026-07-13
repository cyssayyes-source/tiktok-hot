"""Versioned PostgreSQL migrations for the TikTok Pulse data model."""

from __future__ import annotations

from typing import Any


MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE IF NOT EXISTS videos (
        id TEXT PRIMARY KEY,
        title TEXT,
        description TEXT,
        author_name TEXT,
        author_username TEXT,
        author_avatar TEXT,
        play_count BIGINT DEFAULT 0,
        like_count BIGINT DEFAULT 0,
        comment_count BIGINT DEFAULT 0,
        share_count BIGINT DEFAULT 0,
        save_count BIGINT DEFAULT 0,
        duration INTEGER DEFAULT 0,
        cover_url TEXT,
        video_url TEXT,
        music_title TEXT,
        hashtags TEXT,
        region TEXT DEFAULT '',
        platform TEXT DEFAULT 'tiktok',
        category TEXT DEFAULT '',
        create_time TEXT DEFAULT '',
        crawled_at TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_videos_play_count
        ON videos (play_count DESC);
    CREATE INDEX IF NOT EXISTS idx_videos_region_play_count
        ON videos (region, play_count DESC);
    CREATE INDEX IF NOT EXISTS idx_videos_crawled_at
        ON videos (crawled_at DESC);
    """,
    2: """
    ALTER TABLE videos ADD COLUMN IF NOT EXISTS category TEXT DEFAULT '';
    DO $$
    BEGIN
        IF EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_name = 'videos'
              AND column_name IN ('play_count', 'like_count', 'comment_count', 'share_count', 'save_count')
              AND data_type <> 'bigint'
        ) THEN
            ALTER TABLE videos
                ALTER COLUMN play_count TYPE BIGINT,
                ALTER COLUMN like_count TYPE BIGINT,
                ALTER COLUMN comment_count TYPE BIGINT,
                ALTER COLUMN share_count TYPE BIGINT,
                ALTER COLUMN save_count TYPE BIGINT;
        END IF;
    END $$;
    CREATE INDEX IF NOT EXISTS idx_videos_category_play_count
        ON videos (category, play_count DESC);
    """,
    3: """
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        display_name TEXT NOT NULL DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS workspaces (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_by TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS workspace_members (
        workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        role TEXT NOT NULL DEFAULT 'member',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (workspace_id, user_id)
    );
    CREATE TABLE IF NOT EXISTS refresh_tokens (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL UNIQUE,
        expires_at TIMESTAMP NOT NULL,
        revoked_at TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user
        ON refresh_tokens (user_id, expires_at DESC);
    CREATE TABLE IF NOT EXISTS audit_logs (
        id BIGSERIAL PRIMARY KEY,
        user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
        workspace_id TEXT REFERENCES workspaces(id) ON DELETE SET NULL,
        action TEXT NOT NULL,
        metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS scrape_jobs (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        requested_by TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        mode TEXT NOT NULL,
        region TEXT NOT NULL DEFAULT '',
        keyword TEXT NOT NULL DEFAULT '',
        count INTEGER NOT NULL DEFAULT 30,
        proxy TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'queued',
        error TEXT,
        result_count INTEGER NOT NULL DEFAULT 0,
        started_at TIMESTAMP,
        finished_at TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_scrape_jobs_workspace_created
        ON scrape_jobs (workspace_id, created_at DESC);
    CREATE TABLE IF NOT EXISTS watchlists (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        created_by TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS watchlist_items (
        watchlist_id TEXT NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
        video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (watchlist_id, video_id)
    );
    """,
    4: """
    CREATE TABLE IF NOT EXISTS events (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        event_type TEXT NOT NULL DEFAULT 'marketing',
        starts_at TIMESTAMP NOT NULL,
        source_url TEXT NOT NULL DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS video_metrics (
        id BIGSERIAL PRIMARY KEY,
        video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
        play_count BIGINT NOT NULL DEFAULT 0,
        like_count BIGINT NOT NULL DEFAULT 0,
        comment_count BIGINT NOT NULL DEFAULT 0,
        captured_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (video_id, captured_at)
    );
    CREATE INDEX IF NOT EXISTS idx_video_metrics_captured_at
        ON video_metrics (captured_at DESC);
    """,
    5: """
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
    CREATE INDEX IF NOT EXISTS idx_videos_search_trgm
        ON videos USING gin ((COALESCE(title, '') || ' ' || COALESCE(description, '') || ' ' || COALESCE(author_name, '')) gin_trgm_ops);
    """,
    6: """
    ALTER TABLE scrape_jobs ADD COLUMN IF NOT EXISTS idempotency_key TEXT;
    CREATE UNIQUE INDEX IF NOT EXISTS idx_scrape_jobs_workspace_idempotency
        ON scrape_jobs (workspace_id, idempotency_key)
        WHERE idempotency_key IS NOT NULL AND idempotency_key <> '';
    CREATE INDEX IF NOT EXISTS idx_scrape_jobs_workspace_state
        ON scrape_jobs (workspace_id, state, created_at DESC);
    """,
    7: """
    ALTER TABLE events
        ADD COLUMN IF NOT EXISTS source_type TEXT NOT NULL DEFAULT 'internal';
    ALTER TABLE events
        ADD COLUMN IF NOT EXISTS data_freshness_at TIMESTAMP;
    UPDATE events
    SET data_freshness_at = created_at
    WHERE data_freshness_at IS NULL;
    CREATE INDEX IF NOT EXISTS idx_video_metrics_video_captured_at
        ON video_metrics (video_id, captured_at DESC);
    CREATE INDEX IF NOT EXISTS idx_video_metrics_captured_video
        ON video_metrics (captured_at DESC, video_id);
    CREATE INDEX IF NOT EXISTS idx_videos_category_crawled_at
        ON videos (category, crawled_at DESC);
    CREATE INDEX IF NOT EXISTS idx_events_starts_at
        ON events (starts_at DESC);
    CREATE TABLE IF NOT EXISTS workspace_invitations (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        email TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'member',
        token_hash TEXT NOT NULL UNIQUE,
        expires_at TIMESTAMP NOT NULL,
        accepted_at TIMESTAMP,
        created_by TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE UNIQUE INDEX IF NOT EXISTS idx_workspace_invitations_pending_email
        ON workspace_invitations (workspace_id, LOWER(email))
        WHERE accepted_at IS NULL;
    CREATE INDEX IF NOT EXISTS idx_workspace_invitations_expiry
        ON workspace_invitations (workspace_id, expires_at DESC);
    """,
}


def apply_migrations(conn: Any) -> None:
    """Apply each migration once while holding a database advisory lock."""
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (739241,))
        cur.execute("SELECT version FROM schema_migrations ORDER BY version")
        applied = {row["version"] for row in cur.fetchall()}
        for version, sql in MIGRATIONS.items():
            if version in applied:
                continue
            cur.execute(sql)
            cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
    conn.commit()
