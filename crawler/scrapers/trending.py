import asyncio
from datetime import datetime
from typing import Optional
from urllib.parse import urlencode
from loguru import logger
from playwright.async_api import async_playwright, Page


class TikTokTrendingScraper:
    BASE_URL = "https://www.tiktok.com"

    def __init__(self, proxy: Optional[str] = None, headless: bool = True):
        self.proxy = proxy
        self.headless = headless
        self._playwright = None
        self.browser = None
        self.context = None

    async def _init_browser(self):
        self._playwright = await async_playwright().start()
        launch_args = {
            "headless": self.headless,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        }
        if self.proxy:
            launch_args["proxy"] = {"server": self.proxy}
        self.browser = await self._playwright.chromium.launch(**launch_args)
        self.context = await self.browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )

    async def _extract_video_data(self, page: Page) -> list[dict]:
        await page.wait_for_timeout(3000)
        data = await page.evaluate("""() => {
            try {
                const sig = document.querySelector('#__UNIVERSAL_DATA_FOR_REHYDRATION__');
                if (!sig) return null;
                const raw = JSON.parse(sig.innerText);
                const items = raw?.['__DEFAULT_SCOPE__']?.['webapp.video-feed']?.items || [];
                return items.map(item => {
                    const author = item.author || {};
                    const stats = item.stats || {};
                    const music = item.music || {};
                    const covers = item.video?.cover || {};
                    return {
                        id: item.id || '',
                        desc: item.desc || '',
                        authorName: author.nickname || '',
                        authorUsername: author.uniqueId || '',
                        authorAvatar: author.avatarLarger || author.avatarThumb || '',
                        playCount: stats.playCount || 0,
                        likeCount: stats.diggCount || 0,
                        commentCount: stats.commentCount || 0,
                        shareCount: stats.shareCount || 0,
                        saveCount: stats.collectCount || 0,
                        duration: item.video?.duration || 0,
                        coverUrl: covers?.[0] || '',
                        musicTitle: music?.title || '',
                        hashtags: (item.challenges || []).map(c => c.title || c.dashed),
                        createTime: item.createTime || '',
                    };
                });
            } catch(e) { return null; }
        }""")
        return data or []

    async def scrape_trending(self, region: str = "US", count: int = 30) -> list[dict]:
        await self._init_browser()
        page = await self.context.new_page()
        all_videos = []

        try:
            await page.goto(
                f"{self.BASE_URL}/tag/trending?lang=en",
                wait_until="networkidle",
                timeout=30000,
            )
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(2000)
            videos = await self._extract_video_data(page)
            if videos:
                all_videos.extend(videos)
            else:
                logger.warning("No video data extracted from trending page")
        except Exception as e:
            logger.error(f"Trending scrape failed: {e}")

        await self.close()

        seen = set()
        unique = []
        for v in all_videos:
            if v["id"] not in seen:
                seen.add(v["id"])
                v["crawled_at"] = datetime.now().isoformat()
                v["region"] = region
                v["platform"] = "tiktok"
                unique.append(v)
        return unique[:count]

    async def search_by_keyword(self, keyword: str, count: int = 30, region: str = "") -> list[dict]:
        await self._init_browser()
        page = await self.context.new_page()
        all_videos = []

        try:
            search_url = (
                f"{self.BASE_URL}/search?"
                f"{urlencode({'q': keyword, 't': 'video', 'lang': 'en'})}"
            )
            await page.goto(search_url, wait_until="networkidle", timeout=30000)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(3000)
            videos = await self._extract_video_data(page)
            if videos:
                all_videos.extend(videos)
            else:
                logger.warning(f"No video data extracted for keyword: {keyword}")
        except Exception as e:
            logger.error(f"Search failed for {keyword}: {e}")

        await self.close()

        seen = set()
        unique = []
        for v in all_videos:
            if v["id"] not in seen:
                seen.add(v["id"])
                v["crawled_at"] = datetime.now().isoformat()
                v["region"] = region
                v["platform"] = "tiktok"
                unique.append(v)
        return unique[:count]

    async def close(self):
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self._playwright:
            await self._playwright.stop()
        self.context = None
        self.browser = None
        self._playwright = None
