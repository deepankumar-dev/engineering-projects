"""
Data model for category_news. See docs/category-news-panel-design.md.

NewsItem carries no numeric/derived field of any kind (no score, no
sentiment) - only the facts a reader needs to judge relevance themselves:
title, source, when it was published, and a link to read it. That's a
deliberate part of the "informational, not predictive" boundary this
module exists to keep - there's nothing here for a future scoring change
to accidentally pick up and use as a feature.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class NewsItem:
    title: str
    source: str
    published_at: datetime | None  # None if the feed didn't provide a parseable pubDate
    url: str
    topic: str  # the mapper.py topic this item was fetched under, e.g. "RBI monetary policy..."


@dataclass(frozen=True)
class CategoryNewsPanel:
    """
    The result of asking for one category's news - always returned, never
    raises. See panel.py's get_category_panel() for how `is_stale` and
    `message` get set (docs/category-news-panel-design.md's "Failure mode").
    """

    category: str
    items: list = field(default_factory=list)
    fetched_at: datetime | None = None  # when THIS data was originally fetched (may be in the past if stale)
    is_stale: bool = False
    message: str | None = None  # set when items is empty, explaining why - never an empty panel with no reason given
