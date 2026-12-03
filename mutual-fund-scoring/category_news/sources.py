"""
RSS fetching and parsing - one HTTP call, one parse, no category logic
(that lives in mapper.py) and no caching/fallback logic (that lives in
panel.py). Kept deliberately small and single-purpose so each concern is
independently testable.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import requests

from category_news.mapper import source_name_for_url
from category_news.models import NewsItem


def parse_rss(xml_content, topic: str, source: str, max_items: int = 5) -> list:
    """
    Parse an RSS 2.0 document's <item> elements into NewsItem objects.
    Uses real XML parsing (not string/regex matching) so CDATA-wrapped
    titles and descriptions are handled correctly without special-casing.

    `xml_content` should be raw bytes where possible (see fetch_feed) -
    confirmed against real data that RBI's feed ships a UTF-8 BOM before
    the `<?xml` declaration; decoding to `str` first (e.g. via
    `response.text`) leaves that BOM character in the string, and
    ElementTree requires `<?xml` to be the literal first character,
    raising "not well-formed (invalid token)". Parsing from bytes lets
    ElementTree detect and strip the BOM itself. A plain `str` is still
    accepted (e.g. from tests) for feeds that don't have this problem.
    """
    root = ET.fromstring(xml_content)
    items = []
    for item_el in root.findall(".//item")[:max_items]:
        title_el = item_el.find("title")
        link_el = item_el.find("link")
        pubdate_el = item_el.find("pubDate")

        title = (title_el.text or "").strip() if title_el is not None else ""
        url = (link_el.text or "").strip() if link_el is not None else ""

        published_at = None
        if pubdate_el is not None and pubdate_el.text:
            try:
                published_at = parsedate_to_datetime(pubdate_el.text.strip())
            except (TypeError, ValueError):
                published_at = None  # a malformed pubDate shouldn't drop the whole item, just its timestamp

        items.append(NewsItem(title=title, source=source, published_at=published_at, url=url, topic=topic))
    return items


def fetch_feed(url: str, topic: str, max_items: int = 5, timeout: int = 15) -> list:
    """Fetch and parse one RSS feed into up to `max_items` NewsItem objects. Raises on any HTTP/parse failure - panel.py handles fallback."""
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
    response.raise_for_status()
    return parse_rss(response.content, topic=topic, source=source_name_for_url(url), max_items=max_items)
