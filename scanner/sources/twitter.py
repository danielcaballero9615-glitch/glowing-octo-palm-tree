"""Twitter/X source scanner.

Uses the Twitter API v2 to search for recent viral tweets in the
configured niche. Requires a TWITTER_BEARER_TOKEN environment variable.

Falls back to the Nitter public instances if no API key is configured.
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


class TwitterSource(BaseSource):
    name = "twitter"

    async def _search_api(self, client: httpx.AsyncClient) -> list[ContentItem]:
        """Search Twitter using the official v2 API."""
        bearer = self.config.twitter_bearer_token
        if not bearer:
            return []

        items: list[ContentItem] = []
        cutoff = self._cutoff_time()
        start_time = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")

        for query_text in self.config.niche.twitter_queries[:5]:
            # Build a search query that filters for popular/viral tweets
            search_q = f"{query_text} min_faves:100 -is:retweet lang:en"

            try:
                resp = await client.get(
                    "https://api.twitter.com/2/tweets/search/recent",
                    params={
                        "query": search_q,
                        "max_results": str(min(self.config.max_results_per_source, 100)),
                        "start_time": start_time,
                        "tweet.fields": "created_at,public_metrics,author_id,entities",
                        "expansions": "author_id",
                        "user.fields": "name,username,public_metrics",
                        "sort_order": "relevancy",
                    },
                    headers={
                        "Authorization": f"Bearer {bearer}",
                    },
                )
                resp.raise_for_status()
                data = resp.json()

                # Build author lookup
                authors: dict[str, dict] = {}
                for user in data.get("includes", {}).get("users", []):
                    authors[user["id"]] = user

                for tweet in data.get("data", []):
                    metrics = tweet.get("public_metrics", {})
                    created = tweet.get("created_at", "")
                    try:
                        published = datetime.fromisoformat(created.replace("Z", "+00:00"))
                    except (ValueError, AttributeError):
                        continue

                    if not self._is_recent(published):
                        continue

                    author_id = tweet.get("author_id", "")
                    author_data = authors.get(author_id, {})
                    username = author_data.get("username", "")
                    author_metrics = author_data.get("public_metrics", {})

                    # Extract hashtags
                    entities = tweet.get("entities", {})
                    hashtags = [h["tag"] for h in entities.get("hashtags", [])]

                    text = tweet.get("text", "")
                    tweet_id = tweet.get("id", "")

                    items.append(ContentItem(
                        title=text[:140],
                        platform=Platform.TWITTER,
                        content_type=ContentType.TEXT,
                        url=f"https://twitter.com/{username}/status/{tweet_id}" if username else "",
                        published_at=published,
                        views=metrics.get("impression_count", 0),
                        likes=metrics.get("like_count", 0),
                        comments=metrics.get("reply_count", 0),
                        shares=metrics.get("retweet_count", 0) + metrics.get("quote_count", 0),
                        saves=metrics.get("bookmark_count", 0),
                        author=f"@{username}" if username else "",
                        author_followers=author_metrics.get("followers_count", 0),
                        description=text,
                        hashtags=hashtags,
                    ))

            except Exception as exc:
                logger.warning("Twitter API search failed for '%s': %s", query_text, exc)
                continue

        return items

    async def _search_nitter_fallback(self, client: httpx.AsyncClient) -> list[ContentItem]:
        """Fallback: try to get trending data from public Nitter instances."""
        items: list[ContentItem] = []
        nitter_instances = [
            "https://nitter.privacydev.net",
            "https://nitter.poast.org",
        ]

        for instance in nitter_instances:
            for query in self.config.niche.twitter_queries[:3]:
                try:
                    encoded = quote_plus(query)
                    resp = await client.get(
                        f"{instance}/search",
                        params={"f": "tweets", "q": encoded},
                        timeout=10.0,
                    )
                    if resp.status_code != 200:
                        continue

                    # Basic HTML parsing for tweet data
                    # This is intentionally simple — Nitter availability varies
                    html = resp.text
                    if "No items found" in html or len(html) < 1000:
                        continue

                    # If we get HTML back, create a general trend indicator
                    items.append(ContentItem(
                        title=f"Twitter trend: {query}",
                        platform=Platform.TWITTER,
                        content_type=ContentType.TREND,
                        url=f"https://twitter.com/search?q={encoded}&src=typed_query&f=live",
                        published_at=datetime.now(timezone.utc),
                        description=f"Active Twitter/X discussion around '{query}'. "
                                    f"Check the link for latest tweets.",
                        hashtags=self.config.niche.hashtags[:5],
                    ))
                    break  # Found working instance
                except Exception:
                    continue

            if items:
                break  # Found working instance

        return items

    async def scan(self) -> list[ContentItem]:
        items: list[ContentItem] = []

        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            # Try official API first
            api_items = await self._search_api(client)
            if api_items:
                items.extend(api_items)
            else:
                # Fallback to Nitter
                fallback_items = await self._search_nitter_fallback(client)
                items.extend(fallback_items)

        return items
