"""TikTok trending content scanner.

Scrapes TikTok's Creative Center trending page and public discovery
endpoints to find currently viral content in the configured niche.
No API key required — uses public web endpoints.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone, timedelta
from urllib.parse import quote_plus

import httpx

from ..config import ScannerConfig, TimeWindow
from ..models import ContentItem, ContentType, Platform
from .base import BaseSource

logger = logging.getLogger(__name__)


class TikTokSource(BaseSource):
    name = "tiktok"

    async def _fetch_creative_center(self, client: httpx.AsyncClient) -> list[ContentItem]:
        """Fetch trending content from TikTok Creative Center API."""
        items: list[ContentItem] = []
        period_map = {
            TimeWindow.DAY: 1,
            TimeWindow.WEEK: 7,
            TimeWindow.MONTH: 30,
        }
        period = period_map[self.config.time_window]

        # TikTok Creative Center trending hashtags endpoint
        for keyword in self.config.niche.keywords[:5]:
            try:
                resp = await client.get(
                    "https://ads.tiktok.com/creative_radar_api/v1/popular_trend/hashtag/list",
                    params={
                        "period": period,
                        "page": 1,
                        "limit": self.config.max_results_per_source,
                        "country_code": "",
                        "filter_by": "hashtag",
                        "sort_by": "popular",
                        "keyword": keyword,
                    },
                    headers={
                        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                        "Referer": "https://ads.tiktok.com/business/creativecenter/inspiration/popular/hashtag/pc/en",
                    },
                )
                if resp.status_code != 200:
                    continue

                data = resp.json()
                hashtag_list = data.get("data", {}).get("list", [])

                for tag_data in hashtag_list:
                    hashtag_name = tag_data.get("hashtag_name", "")
                    video_views = tag_data.get("video_views", 0)
                    trend_value = tag_data.get("trend", 0)
                    publish_cnt = tag_data.get("publish_cnt", 0)

                    now = datetime.now(timezone.utc)
                    items.append(ContentItem(
                        title=f"#{hashtag_name} — {self._format_number(video_views)} views",
                        platform=Platform.TIKTOK,
                        content_type=ContentType.TREND,
                        url=f"https://www.tiktok.com/tag/{hashtag_name}",
                        published_at=now,
                        views=video_views,
                        likes=publish_cnt,
                        description=f"Trending TikTok hashtag. "
                                    f"Video views: {self._format_number(video_views)}. "
                                    f"Posts using tag: {self._format_number(publish_cnt)}. "
                                    f"Trend direction: {'up' if trend_value > 0 else 'stable'}",
                        hashtags=[hashtag_name, keyword],
                    ))
            except Exception as exc:
                logger.debug("TikTok Creative Center failed for '%s': %s", keyword, exc)
                continue

        return items

    async def _fetch_trending_videos(self, client: httpx.AsyncClient) -> list[ContentItem]:
        """Fetch trending videos from TikTok Creative Center."""
        items: list[ContentItem] = []
        period_map = {
            TimeWindow.DAY: 1,
            TimeWindow.WEEK: 7,
            TimeWindow.MONTH: 30,
        }
        period = period_map[self.config.time_window]

        for keyword in self.config.niche.keywords[:3]:
            try:
                resp = await client.get(
                    "https://ads.tiktok.com/creative_radar_api/v1/popular_trend/creator/list",
                    params={
                        "period": period,
                        "page": 1,
                        "limit": self.config.max_results_per_source,
                        "country_code": "",
                        "keyword": keyword,
                        "sort_by": "follower",
                    },
                    headers={
                        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                        "Referer": "https://ads.tiktok.com/business/creativecenter/inspiration/popular/creator/pc/en",
                    },
                )
                if resp.status_code != 200:
                    continue

                data = resp.json()
                creator_list = data.get("data", {}).get("list", [])

                for creator in creator_list:
                    nickname = creator.get("nick_name", "")
                    followers = creator.get("follower_cnt", 0)
                    likes = creator.get("likes_cnt", 0)
                    tt_id = creator.get("tt_id", "")

                    now = datetime.now(timezone.utc)
                    items.append(ContentItem(
                        title=f"Trending creator: {nickname} ({self._format_number(followers)} followers)",
                        platform=Platform.TIKTOK,
                        content_type=ContentType.VIDEO,
                        url=f"https://www.tiktok.com/@{tt_id}" if tt_id else "",
                        published_at=now,
                        views=likes,
                        likes=likes,
                        author=nickname,
                        author_followers=followers,
                        description=f"Trending {self.config.niche.name} creator. "
                                    f"Followers: {self._format_number(followers)}. "
                                    f"Total likes: {self._format_number(likes)}",
                        hashtags=[keyword],
                    ))
            except Exception as exc:
                logger.debug("TikTok creators fetch failed for '%s': %s", keyword, exc)
                continue

        return items

    @staticmethod
    def _format_number(n: int) -> str:
        if n >= 1_000_000_000:
            return f"{n / 1_000_000_000:.1f}B"
        if n >= 1_000_000:
            return f"{n / 1_000_000:.1f}M"
        if n >= 1_000:
            return f"{n / 1_000:.1f}K"
        return str(n)

    async def scan(self) -> list[ContentItem]:
        items: list[ContentItem] = []

        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            hashtag_items = await self._fetch_creative_center(client)
            items.extend(hashtag_items)

            creator_items = await self._fetch_trending_videos(client)
            items.extend(creator_items)

        return items
