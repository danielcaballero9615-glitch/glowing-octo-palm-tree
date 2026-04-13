"""Rich terminal output and export formatters for scan results."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.columns import Columns
from rich.rule import Rule

from .models import ContentItem, Platform, ScanResult


# ── Platform colors ──────────────────────────────────────────────────────────

PLATFORM_COLORS = {
    Platform.REDDIT: "bright_red",
    Platform.YOUTUBE: "red",
    Platform.TIKTOK: "bright_magenta",
    Platform.TWITTER: "bright_cyan",
    Platform.GOOGLE_TRENDS: "bright_green",
}

PLATFORM_ICONS = {
    Platform.REDDIT: "[bright_red]Reddit[/]",
    Platform.YOUTUBE: "[red]YouTube[/]",
    Platform.TIKTOK: "[bright_magenta]TikTok[/]",
    Platform.TWITTER: "[bright_cyan]Twitter/X[/]",
    Platform.GOOGLE_TRENDS: "[bright_green]Trends[/]",
}


def _format_number(n: int) -> str:
    """Format large numbers for display."""
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _score_bar(score: float, width: int = 20) -> str:
    """Create a visual bar for the virality score."""
    filled = int(score / 100 * width)
    empty = width - filled
    if score >= 70:
        color = "bright_green"
    elif score >= 40:
        color = "bright_yellow"
    else:
        color = "bright_red"
    return f"[{color}]{'█' * filled}{'░' * empty}[/] {score:.1f}"


def _age_label(hours: float) -> str:
    """Human-readable age string."""
    if hours < 1:
        return f"{int(hours * 60)}m ago"
    if hours < 24:
        return f"{int(hours)}h ago"
    days = int(hours / 24)
    if days == 1:
        return "1 day ago"
    return f"{days} days ago"


def print_results(result: ScanResult, console: Console | None = None, max_items: int = 30):
    """Print a rich formatted display of scan results to the terminal."""
    console = console or Console()

    # ── Header ───────────────────────────────────────────────────────────
    console.print()
    console.print(Panel(
        f"[bold bright_white]VIRAL CONTENT SCANNER[/]\n"
        f"[dim]Niche:[/] [bold]{result.niche}[/]  "
        f"[dim]Window:[/] [bold]{result.time_window}[/]  "
        f"[dim]Found:[/] [bold]{len(result.items)} items[/]  "
        f"[dim]Scanned:[/] [bold]{result.scanned_at.strftime('%Y-%m-%d %H:%M UTC')}[/]",
        border_style="bright_blue",
        padding=(1, 2),
    ))

    # ── Source stats ─────────────────────────────────────────────────────
    if result.source_stats:
        stats_parts = []
        for source, stats in result.source_stats.items():
            count = stats.get("count", 0)
            status = stats.get("status", "ok")
            if status == "ok":
                stats_parts.append(f"[bold]{source}[/]: {count} items")
            elif status == "skipped":
                stats_parts.append(f"[dim]{source}: skipped (no API key)[/]")
            else:
                stats_parts.append(f"[red]{source}: error[/]")
        console.print("  ".join(stats_parts))
        console.print()

    # ── Errors ───────────────────────────────────────────────────────────
    if result.errors:
        for err in result.errors:
            console.print(f"  [yellow]Warning:[/] {err}")
        console.print()

    if not result.items:
        console.print("[yellow]No trending content found. Try broadening your time window or niche keywords.[/]")
        return

    # ── Top content table ────────────────────────────────────────────────
    console.print(Rule("[bold]Top Trending Content[/]", style="bright_blue"))
    console.print()

    table = Table(
        show_header=True,
        header_style="bold bright_white",
        border_style="dim",
        pad_edge=True,
        expand=True,
    )
    table.add_column("#", style="dim", width=3, justify="right")
    table.add_column("Score", width=28)
    table.add_column("Platform", width=10)
    table.add_column("Title", min_width=30, max_width=60, no_wrap=False)
    table.add_column("Engagement", width=14, justify="right")
    table.add_column("Views", width=10, justify="right")
    table.add_column("Velocity", width=10, justify="right")
    table.add_column("Age", width=10, justify="right")

    for rank, item in enumerate(result.top_items[:max_items], 1):
        platform_label = PLATFORM_ICONS.get(item.platform, item.platform.value)
        score_display = _score_bar(item.virality_score)
        engagement = _format_number(item.total_engagement)
        views = _format_number(item.views) if item.views else "[dim]-[/]"
        velocity = f"{_format_number(int(item.velocity_score))}/hr"
        age = _age_label(item.age_hours)

        # Truncate title
        title = item.title[:80]
        if item.author:
            title += f"\n[dim]{item.author}[/]"

        table.add_row(
            str(rank),
            score_display,
            platform_label,
            title,
            engagement,
            views,
            velocity,
            age,
        )

    console.print(table)

    # ── Detailed view of top 5 ───────────────────────────────────────────
    console.print()
    console.print(Rule("[bold]Detailed Breakdown — Top 5[/]", style="bright_blue"))

    for rank, item in enumerate(result.top_items[:5], 1):
        color = PLATFORM_COLORS.get(item.platform, "white")
        console.print()
        console.print(Panel(
            f"[bold]{item.title}[/]\n\n"
            f"[dim]Platform:[/]    {PLATFORM_ICONS.get(item.platform, item.platform.value)}\n"
            f"[dim]Author:[/]      {item.author or 'N/A'}\n"
            f"[dim]Published:[/]   {_age_label(item.age_hours)} ({item.published_at.strftime('%b %d, %Y %H:%M')})\n"
            f"[dim]Views:[/]       {_format_number(item.views)}\n"
            f"[dim]Likes:[/]       {_format_number(item.likes)}  "
            f"[dim]Comments:[/] {_format_number(item.comments)}  "
            f"[dim]Shares:[/] {_format_number(item.shares)}\n"
            f"[dim]Eng. Rate:[/]   {item.engagement_rate:.2f}%\n"
            f"[dim]Velocity:[/]    {_format_number(int(item.velocity_score))} engagements/hour\n"
            f"[dim]Score:[/]       {_score_bar(item.virality_score)}\n"
            + (f"[dim]Tags:[/]        {' '.join('#' + t for t in item.hashtags[:8])}\n" if item.hashtags else "")
            + (f"[dim]Description:[/] {item.description[:200]}...\n" if len(item.description) > 10 else "")
            + f"\n[link={item.url}]{item.url}[/link]",
            title=f"[bold]#{rank}[/]",
            border_style=color,
            padding=(1, 2),
        ))

    # ── Content pattern insights ─────────────────────────────────────────
    console.print()
    console.print(Rule("[bold]Content Insights[/]", style="bright_blue"))
    console.print()

    _print_insights(result, console)


def _print_insights(result: ScanResult, console: Console):
    """Analyze patterns across the top content to surface actionable insights."""
    top_items = result.top_items[:20]
    if not top_items:
        return

    # Content type breakdown
    type_counts: dict[str, int] = {}
    for item in top_items:
        ct = item.content_type.value
        type_counts[ct] = type_counts.get(ct, 0) + 1

    console.print("[bold]Content Types Performing Best:[/]")
    for ct, count in sorted(type_counts.items(), key=lambda x: x[1], reverse=True):
        pct = count / len(top_items) * 100
        bar = "█" * int(pct / 5)
        console.print(f"  {ct:<12} {bar} {pct:.0f}% ({count} items)")

    # Platform breakdown
    console.print()
    console.print("[bold]Top Platforms by Virality:[/]")
    platform_scores: dict[str, list[float]] = {}
    for item in top_items:
        p = item.platform.value
        if p not in platform_scores:
            platform_scores[p] = []
        platform_scores[p].append(item.virality_score)

    for platform, scores in sorted(
        platform_scores.items(), key=lambda x: sum(x[1]) / len(x[1]), reverse=True
    ):
        avg = sum(scores) / len(scores)
        console.print(f"  {platform:<12} avg score: {avg:.1f}  ({len(scores)} items)")

    # Common hashtags/themes
    tag_counts: dict[str, int] = {}
    for item in top_items:
        for tag in item.hashtags:
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

    if tag_counts:
        console.print()
        console.print("[bold]Hot Topics/Hashtags:[/]")
        for tag, count in sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]:
            console.print(f"  [bright_cyan]#{tag}[/] — appears in {count} trending items")

    # Timing insights
    console.print()
    console.print("[bold]Timing Sweet Spot:[/]")
    if top_items:
        ages = [item.age_hours for item in top_items[:10]]
        avg_age = sum(ages) / len(ages)
        console.print(f"  Top content is averaging [bold]{_age_label(avg_age)}[/] old")
        youngest = min(ages)
        console.print(f"  Freshest trending item: [bold]{_age_label(youngest)}[/]")

    console.print()


def export_json(result: ScanResult, path: str):
    """Export scan results to a JSON file."""
    Path(path).write_text(result.to_json())


def export_csv(result: ScanResult, path: str):
    """Export scan results to a CSV file."""
    Path(path).write_text(result.to_csv())
