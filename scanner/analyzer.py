"""Virality scoring engine.

Scores each content item based on engagement velocity, raw reach,
engagement rate, and recency — prioritizing content that is gaining
traction *right now* rather than old posts with accumulated views.
"""

from __future__ import annotations

import math

from .models import ContentItem, Platform


# ── Weights per scoring component ───────────────────────────────────────────

WEIGHT_VELOCITY = 0.35      # Engagement per hour (rewards fast-growing content)
WEIGHT_ENGAGEMENT = 0.25    # Raw engagement numbers (absolute reach)
WEIGHT_ENG_RATE = 0.20      # Engagement-to-view ratio (content quality signal)
WEIGHT_RECENCY = 0.20       # Newer content gets a boost


# ── Platform-specific normalization baselines ────────────────────────────────
# These represent "typical good performance" to normalize across platforms.

PLATFORM_BASELINES: dict[Platform, dict] = {
    Platform.REDDIT: {
        "views": 50_000,
        "engagement": 1_000,
        "velocity": 200,     # engagements per hour for a hot post
    },
    Platform.YOUTUBE: {
        "views": 500_000,
        "engagement": 10_000,
        "velocity": 2_000,
    },
    Platform.TIKTOK: {
        "views": 1_000_000,
        "engagement": 50_000,
        "velocity": 5_000,
    },
    Platform.TWITTER: {
        "views": 100_000,
        "engagement": 5_000,
        "velocity": 500,
    },
    Platform.GOOGLE_TRENDS: {
        "views": 100,       # Google Trends uses relative interest (0-100)
        "engagement": 100,
        "velocity": 50,
    },
}


def _log_normalize(value: float, baseline: float) -> float:
    """Logarithmic normalization: maps value to 0-1 range relative to baseline.

    Uses log scale so that 10x the baseline scores ~2x, not 10x.
    This prevents a single mega-viral post from dominating everything.
    """
    if value <= 0 or baseline <= 0:
        return 0.0
    return min(math.log1p(value) / math.log1p(baseline), 2.0) / 2.0


def _recency_score(age_hours: float) -> float:
    """Exponential decay: content loses recency value over time.

    - 0 hours old  → 1.0
    - 6 hours old  → ~0.78
    - 24 hours old → ~0.37
    - 72 hours old → ~0.05
    - 168 hours (1 week) → ~0.001
    """
    decay_rate = 0.04  # Controls how fast recency drops off
    return math.exp(-decay_rate * age_hours)


def score_item(item: ContentItem) -> ContentItem:
    """Compute virality, velocity, and engagement rate scores for a content item."""

    baseline = PLATFORM_BASELINES.get(item.platform, PLATFORM_BASELINES[Platform.REDDIT])

    # ── Velocity: engagement per hour ───────────────────────────────────
    velocity_raw = item.total_engagement / item.age_hours
    velocity_norm = _log_normalize(velocity_raw, baseline["velocity"])
    item.velocity_score = round(velocity_raw, 1)

    # ── Raw engagement reach ────────────────────────────────────────────
    engagement_norm = _log_normalize(item.total_engagement, baseline["engagement"])

    # ── Engagement rate (engagement / views) ────────────────────────────
    if item.views > 0:
        item.engagement_rate = round(item.total_engagement / item.views * 100, 2)
        eng_rate_norm = min(item.engagement_rate / 10.0, 1.0)  # 10%+ engagement is exceptional
    else:
        item.engagement_rate = 0.0
        eng_rate_norm = engagement_norm * 0.5  # Fallback: assume moderate if no view data

    # ── Recency boost ───────────────────────────────────────────────────
    recency = _recency_score(item.age_hours)

    # ── Final composite score (0-100) ───────────────────────────────────
    raw_score = (
        WEIGHT_VELOCITY * velocity_norm
        + WEIGHT_ENGAGEMENT * engagement_norm
        + WEIGHT_ENG_RATE * eng_rate_norm
        + WEIGHT_RECENCY * recency
    )
    item.virality_score = round(raw_score * 100, 1)

    return item


def score_results(items: list[ContentItem]) -> list[ContentItem]:
    """Score and rank a list of content items."""
    return sorted(
        [score_item(item) for item in items],
        key=lambda x: x.virality_score,
        reverse=True,
    )
