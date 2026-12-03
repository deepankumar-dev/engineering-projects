"""
get_category_panel() is the ONLY function outside this package that
should be called - it's the single integration point run_ranking.py and
run_holdings_snapshot.py import from. Implements the failure mode locked
in docs/category-news-panel-design.md:

  - live fetch succeeds -> fresh items, cached, is_stale=False
  - live fetch fails, a cache exists -> cached items, is_stale=True,
    labeled with the ORIGINAL fetch time so the reader knows exactly how stale
  - live fetch fails, no cache exists -> empty items, an explicit `message`
    explaining why - never a silently empty panel, never a raw exception
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from category_news.mapper import CATEGORY_FEED_URL, CATEGORY_TOPICS
from category_news.models import CategoryNewsPanel, NewsItem
from category_news.sources import fetch_feed
from config.settings import NEWS_CACHE_DIR


def _cache_path(category: str, cache_dir: Path) -> Path:
    return cache_dir / f"{category}.json"


def _save_cache(panel: CategoryNewsPanel, cache_dir: Path) -> None:
    path = _cache_path(panel.category, cache_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "fetched_at": panel.fetched_at.isoformat(),
        "items": [
            {
                "title": i.title,
                "source": i.source,
                "published_at": i.published_at.isoformat() if i.published_at else None,
                "url": i.url,
                "topic": i.topic,
            }
            for i in panel.items
        ],
    }
    path.write_text(json.dumps(data, indent=2))


def _load_cache(category: str, cache_dir: Path):
    path = _cache_path(category, cache_dir)
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    items = [
        NewsItem(
            title=i["title"],
            source=i["source"],
            published_at=datetime.fromisoformat(i["published_at"]) if i["published_at"] else None,
            url=i["url"],
            topic=i["topic"],
        )
        for i in data["items"]
    ]
    return CategoryNewsPanel(
        category=category,
        items=items,
        fetched_at=datetime.fromisoformat(data["fetched_at"]),
        is_stale=True,
        message=None,
    )


def get_category_panel(
    category: str,
    feed_url_map: dict = CATEGORY_FEED_URL,
    topic_map: dict = CATEGORY_TOPICS,
    cache_dir: Path = NEWS_CACHE_DIR,
    max_items: int = 5,
) -> CategoryNewsPanel:
    """
    Never raises. Always returns a CategoryNewsPanel - see module docstring
    for the three possible outcomes (fresh / stale-with-timestamp / no-data).
    """
    url = feed_url_map.get(category)
    if url is None:
        return CategoryNewsPanel(
            category=category,
            items=[],
            fetched_at=None,
            is_stale=False,
            message=f"No news feed configured for category '{category}' - add one to category_news/mapper.py",
        )

    topic = topic_map.get(category, "")

    try:
        items = fetch_feed(url, topic=topic, max_items=max_items)
        panel = CategoryNewsPanel(
            category=category, items=items, fetched_at=datetime.now(timezone.utc), is_stale=False, message=None
        )
        _save_cache(panel, cache_dir)
        return panel
    except Exception:  # noqa: BLE001 - any fetch/parse failure falls back the same way
        cached = _load_cache(category, cache_dir)
        if cached is not None:
            return cached
        return CategoryNewsPanel(
            category=category,
            items=[],
            fetched_at=None,
            is_stale=False,
            message=f"No news available for '{category}' - live fetch failed and no cached snapshot exists yet",
        )


def format_panel(panel: CategoryNewsPanel) -> str:
    """Human-readable "Recent context" block for run_ranking.py / run_holdings_snapshot.py to print."""
    lines = [f"  Recent context ({panel.category}):"]
    if panel.message:
        lines.append(f"    {panel.message}")
        return "\n".join(lines)

    if panel.is_stale and panel.fetched_at:
        lines.append(f"    (showing news as of {panel.fetched_at.isoformat()} - live fetch failed)")

    for item in panel.items:
        date_str = item.published_at.strftime("%Y-%m-%d %H:%M") if item.published_at else "date unknown"
        lines.append(f"    - [{date_str}] {item.title} ({item.source}) {item.url}")

    return "\n".join(lines)
