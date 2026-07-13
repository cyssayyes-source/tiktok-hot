import asyncio
import argparse
from loguru import logger
from scrapers.trending import TikTokTrendingScraper
from proxy.manager import ProxyManager
from db import init_db, save_videos
from schema import init_all_tables


async def scrape_trending(region: str = "US", count: int = 30, proxy: str = ""):
    scraper = TikTokTrendingScraper(proxy=proxy or None, headless=True)
    try:
        videos = await scraper.scrape_trending(region=region, count=count)
        if videos:
            saved = save_videos(videos)
            logger.info(f"Trending scrape complete: {saved} videos saved from {region}")
        else:
            logger.warning("No videos scraped")
        return videos
    finally:
        await scraper.close()


async def search_videos(keyword: str, region: str = "US", count: int = 30, proxy: str = ""):
    scraper = TikTokTrendingScraper(proxy=proxy or None, headless=True)
    try:
        videos = await scraper.search_by_keyword(keyword=keyword, region=region, count=count)
        if videos:
            saved = save_videos(videos)
            logger.info(f"Search complete: {saved} videos saved for keyword '{keyword}'")
        return videos
    finally:
        await scraper.close()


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
