"""Data models for viral content items and scan results."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum


class Platform(Enum):
    REDDIT = "Reddit"
    YOUTUBE = "YouTube"
    TIKTOK = "TikTok"
    TWITTER = "Twitter/X"
    GOOGLE_TRENDS = "Google Trends"


class ContentType(Enum):
    VIDEO = "video"
    IMAGE = "image"
    TEXT = "text"
    CAROUSEL = "carousel"
    LINK = "link"
    TREND = "trend"


@dataclass
class ContentItem:
    """A single piece of viral/trending content found by a source scanner."""

    title: str
    platform: Platform
    content_type: ContentType
    url: str
    published_at: datetime

    # Engagement metrics (not all platforms provide all of these)
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0

    # Metadata
    author: str = ""
    author_followers: int = 0
    description: str = ""
    hashtags: list[str] = field(default_factory=list)
    thumbnail_url: str = ""

    # Computed scores (filled in by the analyzer)
    virality_score: float = 0.0
    velocity_score: float = 0.0  # How fast it's gaining traction
    engagement_rate: float = 0.0

    @property
    def age_hours(self) -> float:
        """Hours since publication."""
        now = datetime.now(timezone.utc)
        pub = self.published_at if self.published_at.tzinfo else self.published_at.replace(tzinfo=timezone.utc)
        return max((now - pub).total_seconds() / 3600, 0.01)

    @property
    def total_engagement(self) -> int:
        return self.likes + self.comments + self.shares + self.saves

    def to_dict(self) -> dict:
        d = asdict(self)
        d["platform"] = self.platform.value
        d["content_type"] = self.content_type.value
        d["published_at"] = self.published_at.isoformat()
        d["age_hours"] = round(self.age_hours, 1)
        d["total_engagement"] = self.total_engagement
        return d


@dataclass
class ScanResult:
    """Aggregated results from all source scanners."""

    niche: str
    time_window: str
    scanned_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    items: list[ContentItem] = field(default_factory=list)
    source_stats: dict[str, dict] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def top_items(self) -> list[ContentItem]:
        """Items sorted by virality score, highest first."""
        return sorted(self.items, key=lambda x: x.virality_score, reverse=True)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps({
            "niche": self.niche,
            "time_window": self.time_window,
            "scanned_at": self.scanned_at.isoformat(),
            "total_items": len(self.items),
            "source_stats": self.source_stats,
            "errors": self.errors,
            "items": [item.to_dict() for item in self.top_items],
        }, indent=indent)

    def to_csv(self) -> str:
        if not self.items:
            return ""
        output = io.StringIO()
        fields = [
            "rank", "title", "platform", "content_type", "author",
            "views", "likes", "comments", "shares", "total_engagement",
            "virality_score", "velocity_score", "engagement_rate",
            "age_hours", "published_at", "url", "hashtags",
        ]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for rank, item in enumerate(self.top_items, 1):
            d = item.to_dict()
            d["rank"] = rank
            d["hashtags"] = " ".join(f"#{t}" for t in item.hashtags)
            writer.writerow({k: d.get(k, "") for k in fields})
        return output.getvalue()
