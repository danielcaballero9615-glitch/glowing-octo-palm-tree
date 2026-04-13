"""Base class for all source scanners."""

from __future__ import annotations

import abc
from datetime import datetime, timezone, timedelta

from ..config import ScannerConfig, TimeWindow
from ..models import ContentItem


class BaseSource(abc.ABC):
    """Abstract base for a platform source scanner."""

    name: str = "unknown"

    def __init__(self, config: ScannerConfig):
        self.config = config

    @abc.abstractmethod
    async def scan(self) -> list[ContentItem]:
        """Fetch trending content from this source. Returns raw items (unscored)."""

    def _cutoff_time(self) -> datetime:
        """Compute the earliest publication time we care about."""
        now = datetime.now(timezone.utc)
        deltas = {
            TimeWindow.DAY: timedelta(days=1),
            TimeWindow.WEEK: timedelta(days=7),
            TimeWindow.MONTH: timedelta(days=30),
        }
        return now - deltas[self.config.time_window]

    def _is_recent(self, published_at: datetime) -> bool:
        """Check if a publication time falls within the configured time window."""
        cutoff = self._cutoff_time()
        pub = published_at if published_at.tzinfo else published_at.replace(tzinfo=timezone.utc)
        return pub >= cutoff
