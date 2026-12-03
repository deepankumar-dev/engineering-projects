"""
Tests for category_news/panel.py - the failure-mode decision locked in
docs/category-news-panel-design.md: fresh on success, stale-with-timestamp
on failure-with-cache, explicit no-data message on failure-without-cache.
Never a silent empty panel, never a raised exception reaching the caller.
"""

from datetime import datetime, timezone
from unittest.mock import patch

from category_news.models import NewsItem
from category_news.panel import get_category_panel


def _sample_items():
    return [NewsItem(title="Headline", source="Economic Times", published_at=datetime.now(timezone.utc), url="https://x", topic="t")]


def test_unconfigured_category_returns_explicit_message_not_empty_silence():
    panel = get_category_panel("nonexistent_category", feed_url_map={}, cache_dir=None)

    assert panel.items == []
    assert panel.message is not None
    assert "No news feed configured" in panel.message


def test_successful_fetch_caches_and_returns_fresh_items(tmp_path):
    with patch("category_news.panel.fetch_feed", return_value=_sample_items()):
        panel = get_category_panel("debt", feed_url_map={"debt": "http://fake"}, cache_dir=tmp_path)

    assert panel.is_stale is False
    assert panel.message is None
    assert len(panel.items) == 1
    assert (tmp_path / "debt.json").exists()


def test_failed_fetch_with_cache_returns_stale_data_with_timestamp(tmp_path):
    # First: a successful fetch populates the cache.
    with patch("category_news.panel.fetch_feed", return_value=_sample_items()):
        first = get_category_panel("debt", feed_url_map={"debt": "http://fake"}, cache_dir=tmp_path)
    assert first.is_stale is False

    # Second: the live fetch fails - should fall back to the cached snapshot.
    with patch("category_news.panel.fetch_feed", side_effect=ConnectionError("feed is down")):
        second = get_category_panel("debt", feed_url_map={"debt": "http://fake"}, cache_dir=tmp_path)

    assert second.is_stale is True
    assert second.message is None
    assert len(second.items) == 1
    assert second.fetched_at == first.fetched_at  # the cache's ORIGINAL fetch time, not "now"


def test_failed_fetch_with_no_cache_returns_explicit_no_data_message(tmp_path):
    with patch("category_news.panel.fetch_feed", side_effect=ConnectionError("feed is down")):
        panel = get_category_panel("debt", feed_url_map={"debt": "http://fake"}, cache_dir=tmp_path)

    assert panel.items == []
    assert panel.is_stale is False
    assert panel.message is not None
    assert "No news available" in panel.message


def test_get_category_panel_never_raises_even_on_unexpected_exception(tmp_path):
    with patch("category_news.panel.fetch_feed", side_effect=RuntimeError("something weird")):
        panel = get_category_panel("debt", feed_url_map={"debt": "http://fake"}, cache_dir=tmp_path)

    assert panel is not None
    assert panel.message is not None
