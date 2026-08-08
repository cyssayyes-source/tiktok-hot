"""Scraper-side upstream response and protection-signal collection."""

from __future__ import annotations

import os
from typing import Any

from governance import PLATFORM, record_upstream_summary


class ScrapeTelemetry:
    def __init__(self, target_url: str, proxy: str = "", platform: str = PLATFORM):
        self.target_url = target_url
        self.proxy = proxy
        self.platform = platform
        self.status_counts: dict[str, int] = {}
        self.signals: set[str] = set()
        self.challenge_hits = 0
        self.proxy_failure_hits = 0
        self.ip_ban_hits = 0

    def observe_response(self, status: int, url: str = "") -> None:
        status_key = str(int(status))
        self.status_counts[status_key] = self.status_counts.get(status_key, 0) + 1
        if status == 403:
            self.signals.add("http_403")
        elif status == 429:
            self.signals.add("http_429")
        elif status == 451:
            self.signals.add("ip_ban")
            self.ip_ban_hits += 1
        lowered = (url or "").lower()
        if any(token in lowered for token in ("/captcha", "captcha/", "/verify", "/login")):
            self.challenge_hits += 1
            self.signals.add("challenge" if "captcha" in lowered or "verify" in lowered else "login_page")

    async def observe_page(self, page: Any) -> None:
        final_url = (getattr(page, "url", "") or "").lower()
        if "/login" in final_url:
            self.signals.add("login_page")
        try:
            title = (await page.title()).lower()
            body = (await page.locator("body").inner_text(timeout=3000)).lower()
        except Exception:
            return
        content = f"{title}\n{body}"
        if any(token in content for token in ("verify you are human", "security verification", "captcha")):
            self.challenge_hits += 1
            self.signals.add("challenge")

    def mark_empty_data(self) -> None:
        self.signals.add("empty_data")

    def mark_signal(self, signal: str) -> None:
        self.signals.add(signal)

    def mark_proxy_failure(self) -> None:
        if self.proxy:
            self.proxy_failure_hits += 1
            self.signals.add("proxy_failure")

    def mark_network_error(self) -> None:
        self.signals.add("network_error")

    def flush(self, *, result_count: int = 0, success: bool = False, error: str = "") -> None:
        record_upstream_summary(
            job_id=os.getenv("SCRAPE_JOB_ID", "").strip() or None,
            target_url=self.target_url,
            platform=self.platform,
            proxy=self.proxy,
            status_counts=self.status_counts,
            signals=self.signals,
            details={
                "result_count": result_count,
                "success": success,
                "error": error[-2000:],
                "challenge_hits": self.challenge_hits,
                "proxy_failure_hits": self.proxy_failure_hits,
                "ip_ban_hits": self.ip_ban_hits,
            },
        )
