"""CLI entry point for the Viral Content Scanner."""

from __future__ import annotations

import asyncio
import logging
import sys
import time
from datetime import datetime, timezone

import click
from rich.console import Console
from rich.live import Live
from rich.spinner import Spinner
from rich.text import Text

from .analyzer import score_results
from .config import NICHE_PRESETS, ScannerConfig, TimeWindow
from .models import ContentItem, ScanResult
from .output import export_csv, export_json, print_results
from .sources.base import BaseSource
from .sources.google_trends import GoogleTrendsSource
from .sources.reddit import RedditSource
from .sources.tiktok import TikTokSource
from .sources.twitter import TwitterSource
from .sources.youtube import YouTubeSource

console = Console()

# ── Source registry ──────────────────────────────────────────────────────────

SOURCE_CLASSES: dict[str, type[BaseSource]] = {
    "reddit": RedditSource,
    "youtube": YouTubeSource,
    "google_trends": GoogleTrendsSource,
    "tiktok": TikTokSource,
    "twitter": TwitterSource,
}


async def run_scan(config: ScannerConfig) -> ScanResult:
    """Run the full scan pipeline: fetch from all sources, score, and compile."""
    result = ScanResult(
        niche=config.niche.name,
        time_window=config.time_window.value,
    )

    all_items: list[ContentItem] = []
    sources_to_run: list[BaseSource] = []

    for source_name in config.enabled_sources:
        if source_name not in SOURCE_CLASSES:
            result.errors.append(f"Unknown source: {source_name}")
            continue

        source_cls = SOURCE_CLASSES[source_name]
        source = source_cls(config)

        # Check if source needs API keys that aren't configured
        if source_name == "youtube" and not config.youtube_api_key:
            # YouTube has a fallback, so still include it
            result.source_stats[source_name] = {
                "status": "fallback",
                "note": "No YOUTUBE_API_KEY — using public fallback (limited data)",
            }
        elif source_name == "twitter" and not config.twitter_bearer_token:
            result.source_stats[source_name] = {
                "status": "skipped",
                "note": "Set TWITTER_BEARER_TOKEN to enable",
            }
            continue

        sources_to_run.append(source)

    # Run all sources concurrently
    console.print()
    with console.status("[bold bright_blue]Scanning for viral content...[/]") as status:
        tasks = []
        for source in sources_to_run:
            status.update(f"[bold bright_blue]Scanning {source.name}...[/]")
            tasks.append(_scan_source(source, result))

        results = await asyncio.gather(*tasks)

    for source_items in results:
        all_items.extend(source_items)

    # Score all items
    if all_items:
        scored = score_results(all_items)
        # Apply minimum score filter
        result.items = [
            item for item in scored
            if item.virality_score >= config.min_virality_score
        ]
    else:
        result.items = []

    return result


async def _scan_source(source: BaseSource, result: ScanResult) -> list[ContentItem]:
    """Scan a single source, handling errors gracefully."""
    try:
        items = await source.scan()
        result.source_stats[source.name] = {
            "status": "ok",
            "count": len(items),
        }
        console.print(f"  [green]✓[/] {source.name}: found {len(items)} items")
        return items
    except Exception as exc:
        error_msg = f"{source.name} scan failed: {exc}"
        result.errors.append(error_msg)
        result.source_stats[source.name] = {"status": "error", "error": str(exc)}
        console.print(f"  [red]✗[/] {source.name}: {exc}")
        return []


# ── CLI ──────────────────────────────────────────────────────────────────────

@click.command()
@click.argument("niche", default="fitness")
@click.option(
    "-t", "--time-window",
    type=click.Choice(["day", "week", "month"]),
    default="week",
    help="How far back to look (default: week)",
)
@click.option(
    "-n", "--max-results",
    type=int,
    default=20,
    help="Max results per source (default: 20)",
)
@click.option(
    "--min-score",
    type=float,
    default=0.0,
    help="Minimum virality score to show (0-100, default: 0)",
)
@click.option(
    "--sources",
    type=str,
    default=None,
    help="Comma-separated list of sources to use (default: all). Options: reddit,youtube,google_trends,tiktok,twitter",
)
@click.option(
    "--export-json",
    "json_path",
    type=str,
    default=None,
    help="Export results to JSON file",
)
@click.option(
    "--export-csv",
    "csv_path",
    type=str,
    default=None,
    help="Export results to CSV file",
)
@click.option(
    "--show-max",
    type=int,
    default=30,
    help="Maximum items to show in terminal output (default: 30)",
)
@click.option(
    "-v", "--verbose",
    is_flag=True,
    default=False,
    help="Enable verbose logging",
)
@click.option(
    "--list-niches",
    is_flag=True,
    default=False,
    help="List all available niche presets and exit",
)
def main(
    niche: str,
    time_window: str,
    max_results: int,
    min_score: float,
    sources: str | None,
    json_path: str | None,
    csv_path: str | None,
    show_max: int,
    verbose: bool,
    list_niches: bool,
):
    """Scan for viral trending content in a specific niche.

    NICHE is the content niche to scan (default: fitness).
    Use --list-niches to see all built-in presets.

    Examples:

      \b
      python -m scanner fitness
      python -m scanner fitness -t day --min-score 30
      python -m scanner cooking --sources reddit,youtube --export-csv results.csv
      python -m scanner tech -t month --export-json tech_trends.json
    """
    if verbose:
        logging.basicConfig(level=logging.DEBUG)
    else:
        logging.basicConfig(level=logging.WARNING)

    if list_niches:
        console.print("\n[bold]Available niche presets:[/]\n")
        for name, preset in NICHE_PRESETS.items():
            console.print(f"  [bold bright_cyan]{name:<12}[/] — {preset.name}")
            console.print(f"               Keywords: {', '.join(preset.keywords[:5])}...")
            console.print(f"               Subreddits: {', '.join('r/' + s for s in preset.subreddits[:4])}...")
            console.print()
        console.print("[dim]Create custom niches at ~/.viral-scanner/niches/<name>.json[/]")
        return

    try:
        config = ScannerConfig.from_env(
            niche_name=niche,
            time_window=time_window,
            max_results_per_source=max_results,
            min_virality_score=min_score,
        )
    except ValueError as exc:
        console.print(f"[red]Error:[/] {exc}")
        sys.exit(1)

    if sources:
        config.enabled_sources = [s.strip() for s in sources.split(",")]

    # Run the async scan
    result = asyncio.run(run_scan(config))

    # Display results
    print_results(result, console, max_items=show_max)

    # Export if requested
    if json_path:
        export_json(result, json_path)
        console.print(f"\n[green]Exported JSON to {json_path}[/]")

    if csv_path:
        export_csv(result, csv_path)
        console.print(f"\n[green]Exported CSV to {csv_path}[/]")


if __name__ == "__main__":
    main()
