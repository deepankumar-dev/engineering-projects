"""
Category -> topic -> feed URL mapping. Hand-maintained data, not
inference - see docs/category-news-panel-design.md for the full reasoning
and the live verification (2026-09-22) each URL was checked against.

Keyed to the REAL categories in config.settings.FUND_CATEGORIES /
GOLD_SILVER_HOLDINGS - not a generic sector table. All 5 configured
equity funds are diversified (Flexi/Large/Small Cap), not sector funds,
so `equity` intentionally maps to broad market news, not a sector feed.

Adding a category (e.g. if a sector-specific fund gets added later): add
one row here, referencing a feed already verified below or a newly
verified one - never point a category at an unverified URL.
"""

from __future__ import annotations

# category key (config.settings.FUND_CATEGORIES / GOLD_SILVER_HOLDINGS.category) -> human-readable topic label
CATEGORY_TOPICS: dict = {
    "debt": "RBI monetary policy, repo rate, money market operations",
    "equity": "Broad market moves (Nifty/Sensex, FII/DII flows)",
    "gold_silver": "Precious metals / bullion market",
}

# category key -> RSS feed URL. Verified live 2026-09-22 (see design doc for item counts/samples).
CATEGORY_FEED_URL: dict = {
    "debt": "https://www.rbi.org.in/pressreleases_rss.xml",
    "equity": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "gold_silver": "https://economictimes.indiatimes.com/rssfeeds/50991753.cms",
}

# Identified and verified, but not wired to any current category - the
# fund universe has no sector-specific fund to map them to yet. Kept here
# (not deleted) so adding one later is a one-line CATEGORY_FEED_URL edit,
# not a fresh feed-hunting exercise.
SECONDARY_FEED_URL: dict = {
    "banking_finance": "https://economictimes.indiatimes.com/industry/banking/finance/rssfeeds/13358319.cms",
    "tech": "https://economictimes.indiatimes.com/rssfeeds/13357270.cms",
    "top_stories": "https://economictimes.indiatimes.com/rssfeedstopstories.cms",
}


def source_name_for_url(url: str) -> str:
    """Human-readable publisher name for display, derived from the feed's domain."""
    if "rbi.org.in" in url:
        return "RBI"
    if "economictimes.indiatimes.com" in url:
        return "Economic Times"
    return "Unknown source"
