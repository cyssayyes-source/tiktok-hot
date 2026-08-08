import asyncio
from datetime import datetime
from typing import Optional
from urllib.parse import urlencode
from loguru import logger
from playwright.async_api import async_playwright, Page
from telemetry import ScrapeTelemetry


class TikTokTrendingScraper:
    BASE_URL = "https://www.tiktok.com"

    def __init__(self, proxy: Optional[str] = None, headless: bool = True, telemetry: ScrapeTelemetry | None = None):
        self.proxy = proxy
        self.headless = headless
        self.telemetry = telemetry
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

    @staticmethod
    def _normalise_video_items(items: list[dict]) -> list[dict]:
        """Map TikTok's web response shape to the crawler's stable video contract."""
        videos = []
        for item in items:
            if "authorName" in item or "authorUsername" in item:
                videos.append(item)
                continue
            author = item.get("author") or {}
            stats = item.get("stats") or {}
            music = item.get("music") or {}
            video = item.get("video") or {}
            covers = video.get("cover") or video.get("dynamicCover") or video.get("originCover") or ""
            cover_url = covers[0] if isinstance(covers, list) and covers else covers
            challenges = item.get("challenges") or []
            videos.append(
                {
                    "id": str(item.get("id") or ""),
                    "desc": item.get("desc") or "",
                    "authorName": author.get("nickname") or "",
                    "authorUsername": author.get("uniqueId") or "",
                    "authorAvatar": author.get("avatarLarger") or author.get("avatarThumb") or "",
                    "playCount": stats.get("playCount") or 0,
                    "likeCount": stats.get("diggCount") or 0,
                    "commentCount": stats.get("commentCount") or 0,
                    "shareCount": stats.get("shareCount") or 0,
                    "saveCount": stats.get("collectCount") or 0,
                    "duration": video.get("duration") or 0,
                    "coverUrl": cover_url or "",
                    "musicTitle": music.get("title") or "",
                    "hashtags": [
                        challenge.get("title") or challenge.get("dashed") or ""
                        for challenge in challenges
                        if isinstance(challenge, dict)
                    ],
                    "createTime": item.get("createTime") or "",
                }
            )
        return [video for video in videos if video["id"]]

    def _capture_item_responses(self, page: Page) -> tuple[list[dict], list[asyncio.Task]]:
        """Capture the item-list API because the hydration script no longer contains feed items."""
        items: list[dict] = []
        tasks: list[asyncio.Task] = []

        async def read_response(response) -> None:
            try:
                payload = await response.json()
                if not isinstance(payload, dict):
                    return
                response_items = payload.get("itemList")
                if not isinstance(response_items, list):
                    response_items = (payload.get("data") or {}).get("itemList", [])
                if isinstance(response_items, list):
                    items.extend(response_items)
            except Exception:
                logger.debug("Unable to parse TikTok item response: {}", response.url)

        def handle_response(response) -> None:
            url = response.url
            if self.telemetry:
                self.telemetry.observe_response(response.status, url)
            if "/api/" not in url or not any(
                marker in url for marker in ("/item_list", "/search/item", "/feed")
            ):
                return
            tasks.append(asyncio.create_task(read_response(response)))

        page.on("response", handle_response)
        return items, tasks

    async def scrape_trending(self, region: str = "US", count: int = 30) -> list[dict]:
        await self._init_browser()
        page = await self.context.new_page()
        all_videos = []
        api_items, response_tasks = self._capture_item_responses(page)

        try:
            await page.goto(
                f"{self.BASE_URL}/tag/trending?lang=en",
                wait_until="domcontentloaded",
                timeout=30000,
            )
            if self.telemetry:
                await self.telemetry.observe_page(page)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(10000)
            if response_tasks:
                await asyncio.gather(*response_tasks, return_exceptions=True)
            videos = await self._extract_video_data(page)
            if not videos:
                videos = self._normalise_video_items(api_items)
            if videos:
                all_videos.extend(videos)
            else:
                if self.telemetry:
                    self.telemetry.mark_empty_data()
                raise RuntimeError("No video data extracted from TikTok trending page")
        except Exception as e:
            if self.telemetry:
                self.telemetry.mark_proxy_failure() if self.proxy else self.telemetry.mark_network_error()
            logger.error(f"Trending scrape failed: {e}")
            raise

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
        api_items, response_tasks = self._capture_item_responses(page)

        try:
            search_url = (
                f"{self.BASE_URL}/search?"
                f"{urlencode({'q': keyword, 't': 'video', 'lang': 'en'})}"
            )
            await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
            if self.telemetry:
                await self.telemetry.observe_page(page)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(10000)
            if response_tasks:
                await asyncio.gather(*response_tasks, return_exceptions=True)
            videos = await self._extract_video_data(page)
            if not videos:
                videos = self._normalise_video_items(api_items)
            if videos:
                all_videos.extend(videos)
            else:
                if self.telemetry:
                    self.telemetry.mark_empty_data()
                raise RuntimeError(f"No video data extracted for keyword: {keyword}")
        except Exception as e:
            if self.telemetry:
                self.telemetry.mark_proxy_failure() if self.proxy else self.telemetry.mark_network_error()
            logger.error(f"Search failed for {keyword}: {e}")
            raise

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
