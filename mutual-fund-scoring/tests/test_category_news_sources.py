"""
Tests for category_news/sources.py's RSS parsing - no network calls,
using sample RSS XML fixtures.
"""

from category_news.sources import parse_rss

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>Sample Feed</title>
<item>
  <title><![CDATA[Gold ticks up on easing Treasury yields]]></title>
  <link>https://example.com/gold-story</link>
  <pubDate>Tue, 22 Sep 2026 07:37:57 +0530</pubDate>
  <description><![CDATA[Some description text]]></description>
</item>
<item>
  <title>RBI conducts VRRR auction</title>
  <link>https://example.com/rbi-story</link>
  <pubDate>Tue, 22 Sep 2026 22:00:00 +0530</pubDate>
</item>
<item>
  <title>Item with malformed date</title>
  <link>https://example.com/bad-date</link>
  <pubDate>not-a-real-date</pubDate>
</item>
</channel></rss>"""


def test_parse_rss_extracts_title_link_pubdate():
    items = parse_rss(SAMPLE_RSS, topic="Precious metals", source="Economic Times")

    assert len(items) == 3
    assert items[0].title == "Gold ticks up on easing Treasury yields"
    assert items[0].url == "https://example.com/gold-story"
    assert items[0].source == "Economic Times"
    assert items[0].topic == "Precious metals"
    assert items[0].published_at is not None
    assert items[0].published_at.year == 2026
    assert items[0].published_at.month == 9
    assert items[0].published_at.day == 22


def test_parse_rss_handles_cdata_and_plain_titles_the_same_way():
    items = parse_rss(SAMPLE_RSS, topic="t", source="s")
    assert items[0].title == "Gold ticks up on easing Treasury yields"  # CDATA-wrapped
    assert items[1].title == "RBI conducts VRRR auction"  # plain text


def test_parse_rss_malformed_pubdate_does_not_drop_the_item():
    items = parse_rss(SAMPLE_RSS, topic="t", source="s")
    assert len(items) == 3
    assert items[2].title == "Item with malformed date"
    assert items[2].published_at is None  # timestamp dropped, item kept


def test_parse_rss_respects_max_items():
    items = parse_rss(SAMPLE_RSS, topic="t", source="s", max_items=1)
    assert len(items) == 1


def test_parse_rss_empty_feed_returns_empty_list():
    empty = """<?xml version="1.0"?><rss version="2.0"><channel><title>Empty</title></channel></rss>"""
    assert parse_rss(empty, topic="t", source="s") == []


def test_parse_rss_handles_utf8_bom_before_xml_declaration():
    # Confirmed against real data: RBI's press-releases RSS feed ships a
    # UTF-8 BOM before the <?xml declaration. Parsing response.text (a
    # decoded str) leaves that BOM character in place and ElementTree
    # rejects it ("not well-formed (invalid token)"); parsing raw bytes
    # lets ElementTree detect and strip the BOM correctly.
    bom_prefixed = "﻿" + SAMPLE_RSS
    xml_bytes = bom_prefixed.encode("utf-8")

    items = parse_rss(xml_bytes, topic="t", source="s")

    assert len(items) == 3
    assert items[0].title == "Gold ticks up on easing Treasury yields"
