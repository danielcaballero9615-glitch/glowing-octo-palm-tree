# Viral Content Scanner

Find what's **actually trending right now** in any content niche — across Reddit, YouTube, TikTok, Twitter/X, and Google Trends.

Solves the problem of platforms like Instagram showing outdated viral content with no way to filter by date. This scanner aggregates multiple sources, scores content by **engagement velocity** (not just total views), and surfaces what's gaining traction *right now*.

## How It Works

```
                    ┌─────────────┐
                    │  Your Niche │
                    │  "fitness"  │
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
        ┌──────────┐ ┌──────────┐ ┌──────────┐
        │  Reddit  │ │ YouTube  │ │  TikTok  │  ...
        │  (hot +  │ │ (recent  │ │ (Creative│
        │   top)   │ │  viral)  │ │  Center) │
        └────┬─────┘ └────┬─────┘ └────┬─────┘
             │            │            │
             └────────────┼────────────┘
                          ▼
                 ┌─────────────────┐
                 │ Virality Scorer │
                 │                 │
                 │  velocity  35%  │
                 │  engagement 25% │
                 │  eng. rate  20% │
                 │  recency   20%  │
                 └────────┬────────┘
                          ▼
              ┌───────────────────────┐
              │  Ranked Results +     │
              │  Content Insights     │
              │  (terminal/JSON/CSV)  │
              └───────────────────────┘
```

The key innovation: content is scored by **engagement velocity** (engagement per hour) rather than total engagement. A post with 5K likes in 3 hours ranks higher than one with 50K likes over 2 years.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Scan fitness niche (default)
python -m scanner fitness

# Scan what's trending TODAY only
python -m scanner fitness -t day

# Only show high-scoring content
python -m scanner fitness --min-score 30

# Scan cooking niche, export to CSV
python -m scanner cooking --export-csv cooking_trends.csv

# Scan tech, only Reddit + YouTube
python -m scanner tech --sources reddit,youtube

# See all available niches
python -m scanner --list-niches
```

## Built-in Niches

| Niche | Keywords | Sources |
|-------|----------|---------|
| `fitness` | workout, gym, muscle building, strength training... | r/fitness, r/bodybuilding, YouTube, TikTok |
| `cooking` | recipe, meal prep, air fryer, baking... | r/cooking, r/MealPrepSunday, YouTube, TikTok |
| `tech` | AI, startup, coding, gadgets... | r/technology, r/programming, YouTube, TikTok |
| `finance` | investing, passive income, side hustle... | r/personalfinance, r/investing, YouTube |
| `beauty` | skincare, makeup, glow up... | r/SkincareAddiction, r/MakeupAddiction, YouTube |

## API Keys (Optional)

The scanner works **without any API keys** using public endpoints and fallbacks. API keys unlock more data:

```bash
# YouTube Data API v3 — more results + view/like counts
export YOUTUBE_API_KEY="your-key"

# Reddit OAuth — higher rate limits
export REDDIT_CLIENT_ID="your-id"
export REDDIT_CLIENT_SECRET="your-secret"

# Twitter/X API v2 — tweet search with full metrics
export TWITTER_BEARER_TOKEN="your-token"
```

### Getting API Keys

- **YouTube**: [Google Cloud Console](https://console.cloud.google.com/) → APIs & Services → YouTube Data API v3
- **Reddit**: [Reddit Apps](https://www.reddit.com/prefs/apps) → Create a "script" app
- **Twitter**: [Twitter Developer Portal](https://developer.twitter.com/) → Create a project with Basic access

## Data Sources

### Reddit (no key required)
Scans configured subreddits for "hot" (currently trending) and "top" (time-filtered) posts. Uses the public JSON API, upgrades to OAuth if credentials are set.

### YouTube (optional key)
Searches for videos matching niche topics, sorted by view count, filtered to the configured time window. Falls back to Invidious public API when no key is set.

### TikTok (no key required)
Queries TikTok's Creative Center API for trending hashtags and creators in the niche. No authentication needed.

### Google Trends (no key required)
Uses pytrends to find rising and top search queries related to the niche, plus checks real-time trending searches for niche-relevant topics.

### Twitter/X (key required)
Searches for tweets with minimum engagement thresholds using the v2 API. Falls back to Nitter public instances when no key is set.

## Virality Scoring

Each piece of content is scored 0-100 based on four weighted factors:

| Factor | Weight | What It Measures |
|--------|--------|-----------------|
| **Velocity** | 35% | Engagements per hour — how fast it's growing |
| **Engagement** | 25% | Total engagement (likes + comments + shares) |
| **Engagement Rate** | 20% | Engagement-to-view ratio — content quality signal |
| **Recency** | 20% | Exponential decay — newer content scores higher |

Scores are normalized using logarithmic scaling so platforms with different engagement scales (TikTok millions vs Reddit thousands) are compared fairly.

## Custom Niches

Create a JSON file at `~/.viral-scanner/niches/<name>.json`:

```json
{
  "name": "Photography",
  "keywords": ["photography", "photo editing", "lightroom", "camera gear", "portrait"],
  "hashtags": ["photography", "photooftheday", "cameragear", "editing"],
  "subreddits": ["photography", "photocritique", "EditMyRaw", "cameras"],
  "youtube_topics": ["photography tips", "camera review", "photo editing tutorial"],
  "twitter_queries": ["photography tips viral", "camera gear review"]
}
```

Then run:
```bash
python -m scanner photography
```

## Export Formats

```bash
# JSON with full metadata
python -m scanner fitness --export-json results.json

# CSV for spreadsheets
python -m scanner fitness --export-csv results.csv

# Both at once
python -m scanner fitness --export-json results.json --export-csv results.csv
```

## CLI Reference

```
Usage: python -m scanner [OPTIONS] [NICHE]

Arguments:
  NICHE                 Content niche to scan (default: fitness)

Options:
  -t, --time-window     day|week|month — how far back to look (default: week)
  -n, --max-results     Max results per source (default: 20)
  --min-score           Minimum virality score 0-100 (default: 0)
  --sources             Comma-separated sources: reddit,youtube,google_trends,tiktok,twitter
  --export-json PATH    Export results to JSON file
  --export-csv PATH     Export results to CSV file
  --show-max N          Max items in terminal output (default: 30)
  -v, --verbose         Enable debug logging
  --list-niches         List available niche presets
  --help                Show help message
```
