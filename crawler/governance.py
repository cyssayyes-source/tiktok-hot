"""Persistent admission control and upstream observability for scrapes."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable
from urllib.parse import urlencode

from loguru import logger
from psycopg2.extras import Json

from db import connection


PLATFORM = "tiktok"
BREAKER_SIGNALS = frozenset(
    {"http_403", "http_429", "challenge", "login_page", "empty_data", "proxy_failure", "ip_ban"}
)


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be greater than zero")
    return value


def _nonnegative_float(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a number") from exc
    if value < 0:
        raise RuntimeError(f"{name} must not be negative")
    return value


GLOBAL_CONCURRENCY = _positive_int("SCRAPE_GLOBAL_CONCURRENCY", 2)
PLATFORM_CONCURRENCY = _positive_int("SCRAPE_PLATFORM_CONCURRENCY", 1)
IP_CONCURRENCY = _positive_int("SCRAPE_IP_CONCURRENCY", 1)
PROXY_CONCURRENCY = _positive_int("SCRAPE_PROXY_CONCURRENCY", 1)
ACCESS_LEASE_SECONDS = _positive_int("SCRAPE_ACCESS_LEASE_SECONDS", 720)
TARGET_COOLDOWN_SECONDS = _positive_int("SCRAPE_TARGET_COOLDOWN_SECONDS", 300)
CACHE_TTL_SECONDS = _positive_int("SCRAPE_CACHE_TTL_SECONDS", 900)
FAILURE_COOLDOWN_SECONDS = _positive_int("SCRAPE_FAILURE_COOLDOWN_SECONDS", 300)
DAILY_REQUEST_BUDGET = _positive_int("SCRAPE_DAILY_REQUEST_BUDGET", 100)
DAILY_RECORD_BUDGET = _positive_int("SCRAPE_DAILY_RECORD_BUDGET", 10000)
DAILY_WORKSPACE_REQUEST_BUDGET = _positive_int("SCRAPE_DAILY_WORKSPACE_REQUEST_BUDGET", 20)
DAILY_WORKSPACE_RECORD_BUDGET = _positive_int("SCRAPE_DAILY_WORKSPACE_RECORD_BUDGET", 2000)
CIRCUIT_FAILURE_THRESHOLD = _positive_int("SCRAPE_CIRCUIT_FAILURE_THRESHOLD", 1)
CIRCUIT_OPEN_SECONDS = _positive_int("SCRAPE_CIRCUIT_OPEN_SECONDS", 1800)
JITTER_MIN_SECONDS = _nonnegative_float("SCRAPE_JITTER_MIN_SECONDS", 1.0)
JITTER_MAX_SECONDS = _nonnegative_float("SCRAPE_JITTER_MAX_SECONDS", 3.0)
if JITTER_MAX_SECONDS < JITTER_MIN_SECONDS:
    raise RuntimeError("SCRAPE_JITTER_MAX_SECONDS must be greater than or equal to SCRAPE_JITTER_MIN_SECONDS")


class GovernancePause(RuntimeError):
    """A job must pause and must not be retried automatically."""

    def __init__(self, reason: str, resume_at: datetime | None = None):
        super().__init__(reason)
        self.reason = reason
        self.resume_at = resume_at


@dataclass(frozen=True)
class AccessAdmission:
    target_url: str
    platform: str
    ip_key: str
    proxy_key: str
    cached_result_count: int | None = None

    @property
    def acquired(self) -> bool:
        return self.cached_result_count is None


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def proxy_key_for(proxy: str | None) -> str:
    value = (proxy or "").strip()
    if not value:
        return "direct"
    return "proxy:" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


def egress_ip_key() -> str:
    value = os.getenv("CRAWL_EGRESS_IP", "direct").strip()
    return value or "direct"


def target_url_for(mode: str, region: str, keyword: str) -> str:
    if mode == "search":
        query = urlencode(
            {
                "q": keyword.strip(),
                "t": "video",
                "lang": "en",
                "region": (region or "US").upper(),
            }
        )
        return f"https://www.tiktok.com/search?{query}"
    query = urlencode({"lang": "en", "region": (region or "US").upper()})
    return f"https://www.tiktok.com/tag/trending?{query}"


def _admission_lock(cur: Any) -> None:
    cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("tiktok-pulse:scrape-admission",))


def _budget_day() -> str:
    return utc_now().date().isoformat()


def _reserve_budget(cur: Any, scope_key: str, request_limit: int, record_limit: int, requested_count: int) -> None:
    day = _budget_day()
    cur.execute(
        """
        INSERT INTO scrape_budget_usage (budget_day, scope_key)
        VALUES (%s, %s)
        ON CONFLICT (budget_day, scope_key) DO NOTHING
        """,
        (day, scope_key),
    )
    cur.execute(
        """
        SELECT requests_used, records_reserved
        FROM scrape_budget_usage
        WHERE budget_day=%s AND scope_key=%s
        FOR UPDATE
        """,
        (day, scope_key),
    )
    usage = cur.fetchone()
    if not usage:
        raise RuntimeError("Scrape budget row could not be created")
    if usage["requests_used"] + 1 > request_limit:
        raise GovernancePause(f"Daily scrape request budget reached for {scope_key}")
    if usage["records_reserved"] + requested_count > record_limit:
        raise GovernancePause(f"Daily scrape record budget reached for {scope_key}")
    cur.execute(
        """
        UPDATE scrape_budget_usage
        SET requests_used=requests_used+1,
            records_reserved=records_reserved+%s,
            updated_at=CURRENT_TIMESTAMP
        WHERE budget_day=%s AND scope_key=%s
        """,
        (requested_count, day, scope_key),
    )


def acquire_access(
    *,
    job_id: str,
    workspace_id: str,
    mode: str,
    region: str,
    keyword: str,
    proxy: str,
    requested_count: int,
    platform: str = PLATFORM,
) -> AccessAdmission:
    target_url = target_url_for(mode, region, keyword)
    ip_key = egress_ip_key()
    proxy_key = proxy_key_for(proxy)
    now = utc_now()

    with connection() as conn:
        with conn.cursor() as cur:
            _admission_lock(cur)
            cur.execute("DELETE FROM scrape_access_leases WHERE expires_at < %s", (now,))

            cur.execute(
                """
                SELECT opened_until, last_reason
                FROM scrape_circuit_breakers
                WHERE platform=%s AND ip_key=%s AND proxy_key=%s
                FOR UPDATE
                """,
                (platform, ip_key, proxy_key),
            )
            breaker = cur.fetchone()
            if breaker and breaker["opened_until"] and breaker["opened_until"] > now:
                raise GovernancePause(
                    f"Scrape circuit is open for {platform}/{ip_key}/{proxy_key}: {breaker['last_reason'] or 'upstream protection triggered'}",
                    breaker["opened_until"],
                )

            cur.execute(
                """
                SELECT last_success_at, cooldown_until, result_count
                FROM scrape_target_cache
                WHERE target_url=%s
                FOR UPDATE
                """,
                (target_url,),
            )
            target = cur.fetchone()
            if target and target["cooldown_until"] and target["cooldown_until"] > now:
                if target["last_success_at"]:
                    return AccessAdmission(target_url, platform, ip_key, proxy_key, int(target["result_count"]))
                raise GovernancePause(
                    f"Target URL is cooling down: {target_url}",
                    target["cooldown_until"],
                )

            cur.execute("SELECT COUNT(*) AS count FROM scrape_access_leases")
            if int(cur.fetchone()["count"]) >= GLOBAL_CONCURRENCY:
                raise GovernancePause("Global scrape concurrency limit reached")
            cur.execute("SELECT COUNT(*) AS count FROM scrape_access_leases WHERE platform=%s", (platform,))
            if int(cur.fetchone()["count"]) >= PLATFORM_CONCURRENCY:
                raise GovernancePause(f"Platform scrape concurrency limit reached for {platform}")
            cur.execute("SELECT COUNT(*) AS count FROM scrape_access_leases WHERE ip_key=%s", (ip_key,))
            if int(cur.fetchone()["count"]) >= IP_CONCURRENCY:
                raise GovernancePause(f"IP scrape concurrency limit reached for {ip_key}")
            cur.execute("SELECT COUNT(*) AS count FROM scrape_access_leases WHERE proxy_key=%s", (proxy_key,))
            if int(cur.fetchone()["count"]) >= PROXY_CONCURRENCY:
                raise GovernancePause(f"Proxy scrape concurrency limit reached for {proxy_key}")

            _reserve_budget(cur, "global", DAILY_REQUEST_BUDGET, DAILY_RECORD_BUDGET, requested_count)
            _reserve_budget(
                cur,
                f"workspace:{workspace_id}",
                DAILY_WORKSPACE_REQUEST_BUDGET,
                DAILY_WORKSPACE_RECORD_BUDGET,
                requested_count,
            )
            cur.execute(
                """
                INSERT INTO scrape_access_leases
                    (job_id, platform, ip_key, proxy_key, acquired_at, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (job_id) DO UPDATE SET
                    platform=EXCLUDED.platform,
                    ip_key=EXCLUDED.ip_key,
                    proxy_key=EXCLUDED.proxy_key,
                    acquired_at=EXCLUDED.acquired_at,
                    expires_at=EXCLUDED.expires_at
                """,
                (job_id, platform, ip_key, proxy_key, now, now + timedelta(seconds=ACCESS_LEASE_SECONDS)),
            )
            cur.execute(
                """
                INSERT INTO scrape_target_cache
                    (target_url, platform, last_started_at, cooldown_until, last_status, updated_at)
                VALUES (%s, %s, %s, %s, 'running', CURRENT_TIMESTAMP)
                ON CONFLICT (target_url) DO UPDATE SET
                    platform=EXCLUDED.platform,
                    last_started_at=EXCLUDED.last_started_at,
                    cooldown_until=EXCLUDED.cooldown_until,
                    last_status='running',
                    last_error=NULL,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (target_url, platform, now, now + timedelta(seconds=TARGET_COOLDOWN_SECONDS)),
            )
        conn.commit()
    return AccessAdmission(target_url, platform, ip_key, proxy_key)


def release_access(job_id: str) -> None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM scrape_access_leases WHERE job_id=%s", (job_id,))
        conn.commit()


def record_scrape_outcome(
    *,
    job_id: str,
    target_url: str,
    platform: str,
    ip_key: str,
    proxy_key: str,
    success: bool,
    result_count: int,
    signals: Iterable[str] = (),
    error: str = "",
) -> dict[str, Any]:
    signal_set = set(signals)
    now = utc_now()
    reason = ",".join(sorted(signal_set)) or ("success" if success else "scrape_failure")
    opened_until = None
    with connection() as conn:
        with conn.cursor() as cur:
            _admission_lock(cur)
            cur.execute(
                """
                INSERT INTO scrape_circuit_breakers
                    (platform, ip_key, proxy_key, consecutive_failures, total_failures, last_reason, updated_at)
                VALUES (%s, %s, %s, 0, 0, '', CURRENT_TIMESTAMP)
                ON CONFLICT (platform, ip_key, proxy_key) DO NOTHING
                """,
                (platform, ip_key, proxy_key),
            )
            cur.execute(
                """
                SELECT consecutive_failures, total_failures, opened_until
                FROM scrape_circuit_breakers
                WHERE platform=%s AND ip_key=%s AND proxy_key=%s
                FOR UPDATE
                """,
                (platform, ip_key, proxy_key),
            )
            breaker = cur.fetchone()
            if success:
                cur.execute(
                    """
                    UPDATE scrape_circuit_breakers
                    SET consecutive_failures=0, opened_until=NULL, last_reason='', updated_at=CURRENT_TIMESTAMP
                    WHERE platform=%s AND ip_key=%s AND proxy_key=%s
                    """,
                    (platform, ip_key, proxy_key),
                )
                cur.execute(
                    """
                    UPDATE scrape_target_cache
                    SET last_success_at=%s, result_count=%s, cooldown_until=%s,
                        last_status='success', last_error=NULL, updated_at=CURRENT_TIMESTAMP
                    WHERE target_url=%s
                    """,
                    (now, result_count, now + timedelta(seconds=CACHE_TTL_SECONDS), target_url),
                )
            else:
                consecutive = int(breaker["consecutive_failures"] if breaker else 0) + (1 if signal_set & BREAKER_SIGNALS else 0)
                if signal_set & BREAKER_SIGNALS and consecutive >= CIRCUIT_FAILURE_THRESHOLD:
                    opened_until = now + timedelta(seconds=CIRCUIT_OPEN_SECONDS)
                cur.execute(
                    """
                    UPDATE scrape_circuit_breakers
                    SET consecutive_failures=%s,
                        total_failures=total_failures+1,
                        opened_until=%s,
                        last_reason=%s,
                        last_failure_at=%s,
                        updated_at=CURRENT_TIMESTAMP
                    WHERE platform=%s AND ip_key=%s AND proxy_key=%s
                    """,
                    (consecutive, opened_until, reason, now, platform, ip_key, proxy_key),
                )
                cur.execute(
                    """
                    UPDATE scrape_target_cache
                    SET cooldown_until=%s, last_status='failure', last_error=%s, updated_at=CURRENT_TIMESTAMP
                    WHERE target_url=%s
                    """,
                    (now + timedelta(seconds=FAILURE_COOLDOWN_SECONDS), error[:2000], target_url),
                )
        conn.commit()
    return {"opened": opened_until is not None, "resume_at": opened_until, "reason": reason}


def record_upstream_summary(
    *,
    job_id: str | None,
    target_url: str,
    platform: str,
    proxy: str,
    status_counts: dict[str, int],
    signals: Iterable[str],
    details: dict[str, Any] | None = None,
) -> None:
    if not job_id:
        return
    signal_set = sorted(set(signals))
    response_count = sum(status_counts.values())
    extra = details or {}
    challenge_hits = int(extra.get("challenge_hits", int("challenge" in signal_set)))
    proxy_failure_hits = int(extra.get("proxy_failure_hits", int("proxy_failure" in signal_set)))
    ip_ban_hits = int(extra.get("ip_ban_hits", int("ip_ban" in signal_set)))
    payload = {
        "status_counts": status_counts,
        "response_count": response_count,
        "challenge_hits": challenge_hits,
        "challenge_hit_rate": challenge_hits / response_count if response_count else 0,
        "proxy_failure_hits": proxy_failure_hits,
        "proxy_failure_rate": proxy_failure_hits / response_count if response_count else float(proxy_failure_hits > 0),
        "ip_ban_hits": ip_ban_hits,
        "proxy_failed": "proxy_failure" in signal_set,
        "ip_banned": "ip_ban" in signal_set,
        "signals": signal_set,
        **extra,
    }
    try:
        with connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO scrape_upstream_events
                        (job_id, platform, target_url, ip_key, proxy_key, event_type, details)
                    VALUES (%s, %s, %s, %s, %s, 'response_summary', %s)
                    """,
                    (job_id, platform, target_url, egress_ip_key(), proxy_key_for(proxy), Json(payload)),
                )
            conn.commit()
    except Exception:
        logger.exception("Unable to persist upstream summary for scrape job {}", job_id)


def get_scrape_observation(job_id: str) -> dict[str, Any]:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT details
                FROM scrape_upstream_events
                WHERE job_id=%s AND event_type='response_summary'
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (job_id,),
            )
            row = cur.fetchone()
    return dict(row["details"]) if row and row.get("details") else {}
