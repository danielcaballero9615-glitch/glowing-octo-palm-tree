"""Configuration and niche presets for the viral content scanner."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class TimeWindow(Enum):
    """How far back to look for trending content."""
    DAY = "day"        # Last 24 hours
    WEEK = "week"      # Last 7 days
    MONTH = "month"    # Last 30 days


@dataclass
class NicheConfig:
    """Configuration for a specific content niche."""
    name: str
    keywords: list[str]
    hashtags: list[str]
    subreddits: list[str]
    youtube_topics: list[str]
    twitter_queries: list[str]


# ── Built-in niche presets ──────────────────────────────────────────────────

NICHE_PRESETS: dict[str, NicheConfig] = {
    "fitness": NicheConfig(
        name="Fitness",
        keywords=[
            "workout", "gym", "muscle building", "weight loss",
            "strength training", "bodybuilding", "calisthenics",
            "home workout", "fitness tips", "exercise routine",
            "lean muscle", "bulk", "cut", "protein", "gym motivation",
        ],
        hashtags=[
            "fitness", "gym", "workout", "fitnessmotivation",
            "bodybuilding", "training", "gymlife", "fit",
            "strengthtraining", "musclebuilding",
        ],
        subreddits=[
            "fitness", "bodybuilding", "weightroom", "naturalbodybuilding",
            "GYM", "strength_training", "homegym", "loseit",
        ],
        youtube_topics=[
            "workout routine", "gym tips", "muscle building",
            "fitness transformation", "home workout", "exercise",
        ],
        twitter_queries=[
            "gym workout viral", "fitness tips", "workout routine",
            "muscle building tips", "gym motivation",
        ],
    ),
    "cooking": NicheConfig(
        name="Cooking",
        keywords=[
            "recipe", "cooking", "meal prep", "easy recipe",
            "food hack", "kitchen tips", "baking", "healthy meals",
            "one pot meal", "budget cooking", "air fryer",
        ],
        hashtags=[
            "cooking", "recipe", "foodie", "mealprep",
            "easyrecipe", "homecooking", "foodhack", "baking",
        ],
        subreddits=[
            "cooking", "recipes", "MealPrepSunday", "EatCheapAndHealthy",
            "food", "Baking", "slowcooking", "AirFryer",
        ],
        youtube_topics=[
            "easy recipe", "cooking hack", "meal prep",
            "budget cooking", "air fryer recipe",
        ],
        twitter_queries=[
            "recipe viral", "cooking hack", "easy meal",
            "food trend", "meal prep tips",
        ],
    ),
    "tech": NicheConfig(
        name="Tech",
        keywords=[
            "AI", "artificial intelligence", "startup", "coding",
            "programming", "gadget", "app", "software", "tech review",
            "machine learning", "SaaS", "productivity app",
        ],
        hashtags=[
            "tech", "AI", "coding", "programming", "startup",
            "gadgets", "software", "machinelearning",
        ],
        subreddits=[
            "technology", "programming", "artificial", "MachineLearning",
            "gadgets", "startups", "webdev", "SideProject",
        ],
        youtube_topics=[
            "tech review", "AI tools", "programming tutorial",
            "startup", "gadget review", "productivity app",
        ],
        twitter_queries=[
            "AI tool viral", "tech startup", "coding tips",
            "new app launch", "AI trending",
        ],
    ),
    "finance": NicheConfig(
        name="Personal Finance",
        keywords=[
            "investing", "stocks", "passive income", "side hustle",
            "budgeting", "saving money", "financial freedom",
            "crypto", "real estate", "money tips",
        ],
        hashtags=[
            "finance", "investing", "money", "passiveincome",
            "sidehustle", "stocks", "financialfreedom", "budgeting",
        ],
        subreddits=[
            "personalfinance", "investing", "financialindependence",
            "stocks", "sidehustle", "passive_income", "Fire",
        ],
        youtube_topics=[
            "passive income ideas", "investing for beginners",
            "side hustle", "money tips", "stock market",
        ],
        twitter_queries=[
            "investing tips viral", "passive income", "side hustle ideas",
            "money hack", "financial freedom",
        ],
    ),
    "beauty": NicheConfig(
        name="Beauty & Skincare",
        keywords=[
            "skincare routine", "makeup tutorial", "beauty hack",
            "glow up", "skin care", "makeup review", "hair care",
            "beauty tips", "dermatologist", "sunscreen",
        ],
        hashtags=[
            "skincare", "beauty", "makeup", "glowup",
            "skincareroutine", "beautytips", "haircare", "beautyhack",
        ],
        subreddits=[
            "SkincareAddiction", "MakeupAddiction", "beauty",
            "AsianBeauty", "HaircareScience", "BeautyGuruChatter",
        ],
        youtube_topics=[
            "skincare routine", "makeup tutorial", "beauty review",
            "glow up transformation", "hair care tips",
        ],
        twitter_queries=[
            "skincare viral", "beauty hack", "makeup trend",
            "glow up tips", "skincare routine",
        ],
    ),
}


@dataclass
class ScannerConfig:
    """Global scanner configuration."""
    niche: NicheConfig
    time_window: TimeWindow = TimeWindow.WEEK
    max_results_per_source: int = 20
    min_virality_score: float = 0.0

    # API keys (loaded from environment)
    youtube_api_key: str | None = None
    reddit_client_id: str | None = None
    reddit_client_secret: str | None = None
    twitter_bearer_token: str | None = None

    # Which sources to enable
    enabled_sources: list[str] = field(default_factory=lambda: [
        "reddit", "youtube", "google_trends", "tiktok", "twitter",
    ])

    @classmethod
    def from_env(cls, niche_name: str, time_window: str = "week", **kwargs) -> ScannerConfig:
        """Build config from environment variables and a niche preset or custom config."""
        if niche_name in NICHE_PRESETS:
            niche = NICHE_PRESETS[niche_name]
        else:
            # Check for custom niche file
            custom_path = Path.home() / ".viral-scanner" / "niches" / f"{niche_name}.json"
            if custom_path.exists():
                data = json.loads(custom_path.read_text())
                niche = NicheConfig(**data)
            else:
                raise ValueError(
                    f"Unknown niche '{niche_name}'. "
                    f"Available: {', '.join(NICHE_PRESETS.keys())}. "
                    f"Or create a custom niche at {custom_path}"
                )

        return cls(
            niche=niche,
            time_window=TimeWindow(time_window),
            youtube_api_key=os.environ.get("YOUTUBE_API_KEY"),
            reddit_client_id=os.environ.get("REDDIT_CLIENT_ID"),
            reddit_client_secret=os.environ.get("REDDIT_CLIENT_SECRET"),
            twitter_bearer_token=os.environ.get("TWITTER_BEARER_TOKEN"),
            **kwargs,
        )
