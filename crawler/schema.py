import psycopg2
from psycopg2.extras import RealDictCursor
from db import init_db

try:
    from config import PG_HOST, PG_PORT, PG_USER, PG_PASSWORD, PG_DB
except ImportError:
    from pathlib import Path
    import os
    env = Path(__file__).parent.parent / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    PG_HOST = os.getenv("PG_HOST", "localhost")
    PG_PORT = int(os.getenv("PG_PORT", "5432"))
    PG_USER = os.getenv("PG_USER", "postgres")
    PG_PASSWORD = os.getenv("PG_PASSWORD", "")
    PG_DB = os.getenv("PG_DB", "tiktok_hot")


def get_connection():
    return psycopg2.connect(
        host=PG_HOST, port=PG_PORT, user=PG_USER,
        password=PG_PASSWORD, dbname=PG_DB,
        cursor_factory=RealDictCursor,
    )


def init_all_tables():
    init_db()
    print(f"All migrations applied in {PG_DB}@{PG_HOST}:{PG_PORT}")


def save_comments(comments: list[dict]):
    conn = get_connection()
    saved = 0
    try:
        with conn.cursor() as cur:
            for c in comments:
                cur.execute("""
                    INSERT INTO comments (video_id, text, like_count, reply_count,
                                          author_name, author_avatar, emotion, cluster_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                """, (
                    c["video_id"], c["text"],
                    c.get("like_count", 0), c.get("reply_count", 0),
                    c.get("author_name", ""), c.get("author_avatar", ""),
                    c.get("emotion"), c.get("cluster_id"),
                ))
                saved += 1
        conn.commit()
    finally:
        conn.close()
    print(f"Saved {saved} comments")
    return saved


def save_trends(trends: list[dict]):
    conn = get_connection()
    saved = 0
    try:
        with conn.cursor() as cur:
            for t in trends:
                cur.execute("""
                    INSERT INTO trends (keyword, platform, search_volume, trend_score, crawled_at)
                    VALUES (%s,%s,%s,%s,%s)
                    ON CONFLICT (keyword, platform, crawled_at) DO NOTHING
                """, (
                    t["keyword"], t.get("platform", "tiktok"),
                    t.get("search_volume", 0), t.get("trend_score", 0),
                    t.get("crawled_at", "now"),
                ))
                saved += cur.rowcount
        conn.commit()
    finally:
        conn.close()
    print(f"Saved {saved} trend records")
    return saved


def save_benchmarks(accounts: list[dict]):
    conn = get_connection()
    saved = 0
    try:
        with conn.cursor() as cur:
            for a in accounts:
                cur.execute("""
                    INSERT INTO benchmark_accounts
                        (platform, username, followers, avg_plays, avg_likes, category, tags)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (platform, username) DO UPDATE SET
                        followers=EXCLUDED.followers,
                        avg_plays=EXCLUDED.avg_plays,
                        avg_likes=EXCLUDED.avg_likes,
                        category=EXCLUDED.category,
                        tags=EXCLUDED.tags
                """, (
                    a["platform"], a["username"],
                    a.get("followers", 0), a.get("avg_plays", 0),
                    a.get("avg_likes", 0), a.get("category", ""),
                    a.get("tags", "[]"),
                ))
                saved += 1
        conn.commit()
    finally:
        conn.close()
    print(f"Saved {saved} benchmark accounts")
    return saved


def save_category_keywords(keywords: list[dict]):
    conn = get_connection()
    saved = 0
    try:
        with conn.cursor() as cur:
            for k in keywords:
                cur.execute("""
                    INSERT INTO category_keywords
                        (category, keyword, lang, source_platform)
                    VALUES (%s,%s,%s,%s)
                    ON CONFLICT (category, keyword, source_platform) DO NOTHING
                """, (
                    k["category"], k["keyword"],
                    k.get("lang", "en"), k.get("source_platform", "tiktok"),
                ))
                saved += cur.rowcount
        conn.commit()
    finally:
        conn.close()
    print(f"Saved {saved} category keywords")
    return saved


def get_comments_for_video(video_id: str) -> list[dict]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM comments WHERE video_id=%s ORDER BY like_count DESC",
                (video_id,)
            )
            rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_trends_by_keyword(keyword: str, limit: int = 30) -> list[dict]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT * FROM trends WHERE keyword=%s
                   ORDER BY crawled_at DESC LIMIT %s""",
                (keyword, limit)
            )
            rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_benchmarks_by_category(category: str) -> list[dict]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM benchmark_accounts WHERE category=%s ORDER BY followers DESC",
                (category,)
            )
            rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


if __name__ == "__main__":
    init_all_tables()
