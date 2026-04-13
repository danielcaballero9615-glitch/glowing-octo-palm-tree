"""YouTube source scanner.

Uses the YouTube Data API v3 to search for recent trending videos
in the configured niche. Requires a YOUTUBE_API_KEY environment variable.

Falls back to RSS feed scraping if no API key is configured.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from urllib.parse import quote_plus

import httpx

from ..config import ScannerConfig, TimeWindow
from ..models import ContentItem, ContentType, Platform
from .base import BaseSource

logger = logging.getLogger(__name__)

# YouTube API time window mapping (ISO 8601 relative to now)
PUBLISHED_AFTER = {
    TimeWindow.DAY: 1,
    TimeWindow.WEEK: 7,
    TimeWindow.MONTH: 30,
}


class YouTubeSource(BaseSource):
    name = "youtube"

    async def _search_api(
        self, client: httpx.AsyncClient, query: str, published_after: str,
    ) -> list[dict]:
        """Search YouTube using the Data API v3."""
        api_key = self.config.youtube_api_key
        if not api_key:
            return []

        params = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "order": "viewCount",
            "publishedAfter": published_after,
            "maxResults": str(min(self.config.max_results_per_source, 15)),
            "key": api_key,
        }
        try:
            resp = await client.get(
                "https://www.googleapis.com/youtube/v3/search",
                params=params,
            )
            resp.raise_for_status()
            return resp.json().get("items", [])
        except Exception as exc:
            logger.warning("YouTube API search failed for '%s': %s", query, exc)
            return []

    async def _get_video_stats(
        self, client: httpx.AsyncClient, video_ids: list[str],
    ) -> dict[str, dict]:
        """Fetch view/like/comment counts for a batch of video IDs."""
        api_key = self.config.youtube_api_key
        if not api_key or not video_ids:
            return {}

        params = {
            "part": "statistics",
            "id": ",".join(video_ids),
            "key": api_key,
        }
        try:
            resp = await client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params=params,
            )
            resp.raise_for_status()
            stats = {}
            for item in resp.json().get("items", []):
                vid_id = item["id"]
                s = item.get("statistics", {})
                stats[vid_id] = {
                    "views": int(s.get("viewCount", 0)),
                    "likes": int(s.get("likeCount", 0)),
                    "comments": int(s.get("commentCount", 0)),
                }
            return stats
        except Exception as exc:
            logger.warning("YouTube stats fetch failed: %s", exc)
            return {}

    async def _search_rss_fallback(
        self, client: httpx.AsyncClient, query: str,
    ) -> list[ContentItem]:
        """Fallback: scrape YouTube search results page for basic data."""
        # Use the invidious API as a public fallback (no key needed)
        encoded = quote_plus(query)
        instances = [
            "https://vid.puffyan.us",
            "https://invidious.fdn.fr",
        ]
        for instance in instances:
            try:
                resp = await client.get(
                    f"{instance}/api/v1/search",
                    params={
                        "q": encoded,
                        "sort_by": "upload_date",
                        "type": "video",
                    },
                    timeout=10.0,
                )
                if resp.status_code != 200:
                    continue
                results = resp.json()
                items = []
                for r in results[:self.config.max_results_per_source]:
                    if r.get("type") != "video":
                        continue
                    published = datetime.fromtimestamp(
                        r.get("published", 0), tz=timezone.utc
                    )
                    if not self._is_recent(published):
                        continue
                    vid_id = r.get("videoId", "")
                    items.append(ContentItem(
                        title=r.get("title", ""),
                        platform=Platform.YOUTUBE,
                        content_type=ContentType.VIDEO,
                        url=f"https://www.youtube.com/watch?v={vid_id}",
                        published_at=published,
                        views=r.get("viewCount", 0),
                        author=r.get("author", ""),
                        author_followers=r.get("subCountText", 0) if isinstance(r.get("subCountText"), int) else 0,
                        description=r.get("description", "")[:500],
                    ))
                if items:
                    return items
            except Exception as exc:
                logger.debug("Invidious instance %s failed: %s", instance, exc)
                continue
        return []

    async def scan(self) -> list[ContentItem]:
        items: list[ContentItem] = []
        cutoff = self._cutoff_time()
        published_after = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")

        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            if self.config.youtube_api_key:
                # Use official API
                all_search_results = []
                for query in self.config.niche.youtube_topics:
                    results = await self._search_api(client, query, published_after)
                    all_search_results.extend(results)

                # Collect video IDs and fetch stats in batch
                video_map: dict[str, dict] = {}
                for r in all_search_results:
                    vid_id = r.get("id", {}).get("videoId")
                    if vid_id:
                        video_map[vid_id] = r

                stats = await self._get_video_stats(client, list(video_map.keys()))

                for vid_id, search_data in video_map.items():
                    snippet = search_data.get("snippet", {})
                    pub_str = snippet.get("publishedAt", "")
                    try:
                        published = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                    except (ValueError, AttributeError):
                        continue

                    if not self._is_recent(published):
                        continue

                    vid_stats = stats.get(vid_id, {})
                    items.append(ContentItem(
                        title=snippet.get("title", ""),
                        platform=Platform.YOUTUBE,
                        content_type=ContentType.VIDEO,
                        url=f"https://www.youtube.com/watch?v={vid_id}",
                        published_at=published,
                        views=vid_stats.get("views", 0),
                        likes=vid_stats.get("likes", 0),
                        comments=vid_stats.get("comments", 0),
                        author=snippet.get("channelTitle", ""),
                        description=snippet.get("description", "")[:500],
                        thumbnail_url=snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
                    ))
            else:
                # Fallback to Invidious
                for query in self.config.niche.youtube_topics[:3]:
                    fallback_items = await self._search_rss_fallback(client, query)
                    items.extend(fallback_items)

        # Deduplicate
        seen: set[str] = set()
        unique: list[ContentItem] = []
        for item in items:
            if item.url not in seen:
                seen.add(item.url)
                unique.append(item)
        return unique
