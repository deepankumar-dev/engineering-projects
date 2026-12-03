"""Fetch a Wikipedia article as plain text via the MediaWiki API.

The API (not HTML scraping) gives clean text, reports redirects, and flags
disambiguation pages. All network access goes through an injected `Fetcher`
so tests never touch the network.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

# (api_url, params) -> decoded JSON
Fetcher = Callable[[str, dict[str, str]], dict[str, Any]]


class SourceError(Exception):
    """The source can't be used: missing, ambiguous, unreachable or too thin."""


@dataclass(frozen=True)
class Article:
    title: str
    url: str
    text: str
    redirected_from: str | None = None


def http_fetcher(timeout_sec: float = 20.0, client: httpx.Client | None = None) -> Fetcher:
    """Real fetcher. Wikimedia requires a descriptive User-Agent with contact info."""
    contact = os.environ.get("WIKI_CONTACT", "").strip()
    if not contact:
        raise SourceError(
            "WIKI_CONTACT is not set. Wikimedia requires a User-Agent with contact info; "
            "set it to an email or URL, e.g. WIKI_CONTACT=you@example.com"
        )
    headers = {"User-Agent": f"reel-factory/0.1 ({contact})"}
    http = client or httpx.Client(timeout=timeout_sec, headers=headers)

    def fetch(api_url: str, params: dict[str, str]) -> dict[str, Any]:
        try:
            resp = http.get(api_url, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise SourceError(f"could not reach Wikipedia API: {type(e).__name__}: {e}") from e
        if not isinstance(data, dict):
            raise SourceError("unexpected Wikipedia API response")
        return data

    return fetch


def _title_from_url(source_url: str) -> tuple[str, str]:
    """-> (host, title). Only <lang>.wikipedia.org/wiki/<Title> URLs are supported."""
    parsed = urlparse(source_url)
    host = (parsed.hostname or "").lower()
    if not (host == "wikipedia.org" or host.endswith(".wikipedia.org")):
        raise SourceError(f"M2 can only fetch from wikipedia.org, got host {host!r}")
    prefix = "/wiki/"
    if not parsed.path.startswith(prefix) or len(parsed.path) == len(prefix):
        raise SourceError(f"expected a /wiki/<Title> URL, got {source_url!r}")
    return host, unquote(parsed.path[len(prefix) :]).replace("_", " ")


def fetch_article(source_url: str, fetcher: Fetcher, min_chars: int) -> Article:
    host, title = _title_from_url(source_url)
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "titles": title,
        "prop": "extracts|pageprops|info",
        "explaintext": "1",
        "exsectionformat": "plain",
        "ppprop": "disambiguation",
        "inprop": "url",
    }
    data = fetcher(f"https://{host}/w/api.php", params)

    pages = data.get("query", {}).get("pages", [])
    if not pages:
        raise SourceError(f"no page returned for {title!r}")
    page = pages[0]
    if page.get("missing") or page.get("invalid"):
        raise SourceError(f"Wikipedia has no page titled {title!r}")
    if "disambiguation" in (page.get("pageprops") or {}):
        raise SourceError(f"{page.get('title')!r} is a disambiguation page; pick a specific article")

    text = (page.get("extract") or "").strip()
    if len(text) < min_chars:
        raise SourceError(
            f"article {page.get('title')!r} has only {len(text)} characters "
            f"(minimum {min_chars}); too thin for a video"
        )
    redirects = data.get("query", {}).get("redirects") or []
    return Article(
        title=str(page.get("title", title)),
        url=str(page.get("fullurl", source_url)),
        text=text,
        redirected_from=str(redirects[0]["from"]) if redirects else None,
    )
