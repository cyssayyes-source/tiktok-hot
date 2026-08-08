import asyncio
import argparse
import os
from loguru import logger
from scrapers.trending import TikTokTrendingScraper
from db import init_db, save_videos
from schema import init_all_tables
from governance import target_url_for
from telemetry import ScrapeTelemetry
from tiktok_official import TikTokOfficialApiError, TikTokResearchClient


def _data_source() -> str:
    configured = os.getenv("TIKTOK_DATA_SOURCE", "auto").strip().lower()
    if configured not in {"auto", "official", "browser"}:
        raise RuntimeError("TIKTOK_DATA_SOURCE must be auto, official, or browser")
    token = os.getenv("TIKTOK_RESEARCH_ACCESS_TOKEN", "").strip()
    if configured == "official" and not token:
        raise RuntimeError("TIKTOK_RESEARCH_ACCESS_TOKEN is required for the official data source")
    if configured == "official" or (configured == "auto" and token):
        return "official"
    if os.getenv("APP_ENV", "development").lower() == "production" and os.getenv("ALLOW_BROWSER_SCRAPING", "false").lower() != "true":
        raise RuntimeError("Browser scraping is disabled in production; configure an authorized TikTok API")
    return "browser"


async def _run_scrape(*, mode: str, region: str, count: int, keyword: str = "", proxy: str = ""):
    source = _data_source()
    target_url = os.getenv("SCRAPE_TARGET_URL", "").strip() or target_url_for(mode, region, keyword)
    browser_proxy = (proxy or os.getenv("SCRAPE_BROWSER_PROXY", "")).strip() if source == "browser" else ""
    telemetry = ScrapeTelemetry(target_url=target_url, proxy=browser_proxy)
    scraper = None
    videos = []
    try:
        if source == "official":
            if mode == "trending":
                logger.warning("The official Research API returns recent regional public videos, not TikTok's live trending feed")
            client = TikTokResearchClient(os.getenv("TIKTOK_RESEARCH_ACCESS_TOKEN", ""), telemetry)
            videos = await client.query_videos(region=region, keyword=keyword, count=count)
        else:
            scraper = TikTokTrendingScraper(proxy=browser_proxy or None, headless=True, telemetry=telemetry)
            if mode == "trending":
                videos = await scraper.scrape_trending(region=region, count=count)
            else:
                videos = await scraper.search_by_keyword(keyword=keyword, region=region, count=count)

        if not videos:
            telemetry.mark_empty_data()
            raise RuntimeError("No videos returned by the selected TikTok data source")
        saved = save_videos(videos)
        if saved <= 0:
            telemetry.mark_empty_data()
            raise RuntimeError("No videos were persisted after the TikTok response")
        telemetry.flush(result_count=saved, success=saved > 0)
        logger.info("SCRAPE_RESULT saved={} source={} signals={}", saved, source, sorted(telemetry.signals))
        return videos
    except (TikTokOfficialApiError, RuntimeError) as exc:
        telemetry.flush(result_count=0, success=False, error=str(exc))
        raise
    finally:
        if scraper:
            await scraper.close()


async def scrape_trending(region: str = "US", count: int = 30, proxy: str = ""):
    videos = await _run_scrape(mode="trending", region=region, count=count, proxy=proxy)
    logger.info(f"Trending scrape complete: {len(videos)} videos returned from {region}")
    return videos


async def search_videos(keyword: str, region: str = "US", count: int = 30, proxy: str = ""):
    videos = await _run_scrape(mode="search", region=region, count=count, keyword=keyword, proxy=proxy)
    logger.info(f"Search complete: {len(videos)} videos returned for keyword '{keyword}'")
    return videos


def main():
    parser = argparse.ArgumentParser(description="TikTok Hot Video Crawler")
    parser.add_argument("mode", choices=["trending", "search", "initdb"], default="trending", nargs="?")
    parser.add_argument("--keyword", default="", help="Search keyword")
    parser.add_argument("--region", default="US", help="Region code")
    parser.add_argument("--count", type=int, default=30, help="Number of videos")
    parser.add_argument("--proxy", default="", help="Proxy address")
    args = parser.parse_args()

    if args.mode == "initdb":
        init_all_tables()
        logger.info("All database tables initialized")
        return

    init_db()

    if args.mode == "trending":
        asyncio.run(scrape_trending(region=args.region, count=args.count, proxy=args.proxy))
    elif args.mode == "search":
        if not args.keyword:
            parser.error("Search mode requires --keyword")
        asyncio.run(search_videos(keyword=args.keyword, region=args.region, count=args.count, proxy=args.proxy))


if __name__ == "__main__":
    main()
