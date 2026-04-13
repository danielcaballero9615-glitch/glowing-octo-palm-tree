"""Google Trends source scanner.

Uses the pytrends library to find trending search queries related to
the configured niche, revealing what topics people are searching for
right now.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta

from ..config import ScannerConfig, TimeWindow
from ..models import ContentItem, ContentType, Platform
from .base import BaseSource

logger = logging.getLogger(__name__)

TIMEFRAME_MAP = {
    TimeWindow.DAY: "now 1-d",
    TimeWindow.WEEK: "now 7-d",
    TimeWindow.MONTH: "today 1-m",
}


class GoogleTrendsSource(BaseSource):
    name = "google_trends"

    async def scan(self) -> list[ContentItem]:
        items: list[ContentItem] = []
        timeframe = TIMEFRAME_MAP[self.config.time_window]

        try:
            from pytrends.request import TrendReq
        except ImportError:
            logger.warning("pytrends not installed, skipping Google Trends source")
            return []

        try:
            pytrends = TrendReq(hl="en-US", tz=360)

            # Get interest over time for main keywords (batch of 5 max)
            keywords = self.config.niche.keywords[:5]
            pytrends.build_payload(keywords, timeframe=timeframe)

            # Get related queries — these show what's *rising* in this niche
            related = pytrends.related_queries()
            now = datetime.now(timezone.utc)

            for keyword, data in related.items():
                # "rising" queries are what we want — they show breakout trends
                rising = data.get("rising")
                if rising is not None and not rising.empty:
                    for _, row in rising.head(self.config.max_results_per_source).iterrows():
                        query_text = row.get("query", "")
                        value = row.get("value", 0)

                        items.append(ContentItem(
                            title=f"Rising trend: {query_text}",
                            platform=Platform.GOOGLE_TRENDS,
                            content_type=ContentType.TREND,
                            url=f"https://trends.google.com/trends/explore?q={query_text.replace(' ', '+')}&date={timeframe.replace(' ', '%20')}",
                            published_at=now,
                            views=int(value) if value else 0,
                            likes=int(value) if value else 0,
                            description=f"Rising search trend for '{keyword}' niche. "
                                        f"Relative interest: {value}%",
                            hashtags=[keyword, query_text.replace(" ", "")],
                        ))

                # Also include top queries for context
                top = data.get("top")
                if top is not None and not top.empty:
                    for _, row in top.head(5).iterrows():
                        query_text = row.get("query", "")
                        value = row.get("value", 0)

                        items.append(ContentItem(
                            title=f"Top search: {query_text}",
                            platform=Platform.GOOGLE_TRENDS,
                            content_type=ContentType.TREND,
                            url=f"https://trends.google.com/trends/explore?q={query_text.replace(' ', '+')}&date={timeframe.replace(' ', '%20')}",
                            published_at=now,
                            views=int(value) if value else 0,
                            likes=int(value) if value else 0,
                            description=f"Top search query in '{keyword}' niche. "
                                        f"Relative interest: {value}/100",
                            hashtags=[keyword],
                        ))

            # Also get trending searches (real-time trending)
            try:
                trending = pytrends.trending_searches(pn="united_states")
                niche_keywords_lower = {k.lower() for k in self.config.niche.keywords}
                if trending is not None and not trending.empty:
                    for _, row in trending.iterrows():
                        trend_text = str(row.iloc[0]).lower()
                        # Check if this trending search is relevant to our niche
                        if any(kw in trend_text for kw in niche_keywords_lower):
                            items.append(ContentItem(
                                title=f"Trending now: {row.iloc[0]}",
                                platform=Platform.GOOGLE_TRENDS,
                                content_type=ContentType.TREND,
                                url=f"https://trends.google.com/trends/explore?q={str(row.iloc[0]).replace(' ', '+')}",
                                published_at=now,
                                views=100,
                                likes=100,
                                description="Currently trending in Google Search",
                                hashtags=list(self.config.niche.hashtags[:3]),
                            ))
            except Exception as exc:
                logger.debug("Trending searches failed: %s", exc)

        except Exception as exc:
            logger.warning("Google Trends scan failed: %s", exc)

        return items
