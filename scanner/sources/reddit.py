"""Reddit source scanner.

Uses Reddit's public JSON API (no auth required for read-only access to
public subreddits). Falls back to OAuth if REDDIT_CLIENT_ID is set.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from ..config import ScannerConfig, TimeWindow
from ..models import ContentItem, ContentType, Platform
from .base import BaseSource

logger = logging.getLogger(__name__)

# Reddit time filter mapping
TIME_FILTERS = {
    TimeWindow.DAY: "day",
    TimeWindow.WEEK: "week",
    TimeWindow.MONTH: "month",
}


class RedditSource(BaseSource):
    name = "reddit"

    def __init__(self, config: ScannerConfig):
        super().__init__(config)
        self._token: str | None = None

    async def _get_oauth_token(self, client: httpx.AsyncClient) -> str | None:
        """Get OAuth token if credentials are configured."""
        cid = self.config.reddit_client_id
        secret = self.config.reddit_client_secret
        if not cid or not secret:
            return None
        try:
            resp = await client.post(
                "https://www.reddit.com/api/v1/access_token",
                data={"grant_type": "client_credentials"},
                auth=(cid, secret),
                headers={"User-Agent": "ViralScanner/1.0"},
            )
            resp.raise_for_status()
            self._token = resp.json()["access_token"]
            return self._token
        except Exception as exc:
            logger.warning("Reddit OAuth failed, falling back to public API: %s", exc)
            return None

    async def _fetch_subreddit(
        self, client: httpx.AsyncClient, subreddit: str, sort: str, time_filter: str,
    ) -> list[dict]:
        """Fetch posts from a single subreddit."""
        headers = {
            "User-Agent": "ViralScanner/1.0 (content research tool)",
            "Accept": "application/json",
        }

        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
            base_url = f"https://oauth.reddit.com/r/{subreddit}/{sort}"
        else:
            base_url = f"https://www.reddit.com/r/{subreddit}/{sort}.json"

        params = {
            "t": time_filter,
            "limit": str(min(self.config.max_results_per_source, 25)),
            "raw_json": "1",
        }

        # Try primary URL, then fallback to old.reddit.com
        urls_to_try = [base_url]
        if not self._token:
            urls_to_try.append(f"https://old.reddit.com/r/{subreddit}/{sort}.json")

        for url in urls_to_try:
            try:
                resp = await client.get(url, params=params, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                children = data.get("data", {}).get("children", [])
                return [child["data"] for child in children if child.get("data")]
            except Exception as exc:
                logger.debug("Failed to fetch %s: %s", url, exc)
                continue

        logger.warning("All endpoints failed for r/%s (Reddit OAuth credentials recommended)", subreddit)
        return []

    def _post_to_item(self, post: dict) -> ContentItem | None:
        """Convert a Reddit post dict to a ContentItem."""
        created_utc = post.get("created_utc", 0)
        if not created_utc:
            return None

        published = datetime.fromtimestamp(created_utc, tz=timezone.utc)
        if not self._is_recent(published):
            return None

        # Determine content type
        url = post.get("url", "")
        is_video = post.get("is_video", False) or "v.redd.it" in url
        is_image = any(ext in url for ext in [".jpg", ".png", ".gif", "i.redd.it", "imgur.com"])
        if post.get("is_gallery"):
            content_type = ContentType.CAROUSEL
        elif is_video:
            content_type = ContentType.VIDEO
        elif is_image:
            content_type = ContentType.IMAGE
        elif url and not url.startswith(("https://www.reddit.com", "https://old.reddit.com")):
            content_type = ContentType.LINK
        else:
            content_type = ContentType.TEXT

        permalink = f"https://www.reddit.com{post.get('permalink', '')}"
        subreddit = post.get("subreddit", "")

        return ContentItem(
            title=post.get("title", "")[:200],
            platform=Platform.REDDIT,
            content_type=content_type,
            url=permalink,
            published_at=published,
            views=post.get("view_count") or 0,
            likes=post.get("ups", 0),
            comments=post.get("num_comments", 0),
            shares=post.get("num_crossposts", 0),
            author=f"u/{post.get('author', '[deleted]')}",
            description=post.get("selftext", "")[:500],
            hashtags=[subreddit],
            thumbnail_url=post.get("thumbnail", ""),
        )

    async def scan(self) -> list[ContentItem]:
        items: list[ContentItem] = []
        time_filter = TIME_FILTERS[self.config.time_window]

        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            await self._get_oauth_token(client)

            for subreddit in self.config.niche.subreddits:
                # Fetch "hot" (currently trending) and "top" (highest performing)
                for sort in ("hot", "top"):
                    posts = await self._fetch_subreddit(client, subreddit, sort, time_filter)
                    for post in posts:
                        item = self._post_to_item(post)
                        if item:
                            items.append(item)

        # Deduplicate by URL
        seen: set[str] = set()
        unique: list[ContentItem] = []
        for item in items:
            if item.url not in seen:
                seen.add(item.url)
                unique.append(item)
        return unique
