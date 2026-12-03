import httpx
import pytest

from helpers import ARTICLE_TEXT, api_response, fetcher_returning
from reelfactory.wikipedia import SourceError, fetch_article, http_fetcher

URL = "https://en.wikipedia.org/wiki/Kintsugi"


def test_normal_article():
    f = fetcher_returning(api_response(ARTICLE_TEXT))
    art = fetch_article(URL, f, 3000)
    assert art.title == "Kintsugi" and art.text == ARTICLE_TEXT and art.redirected_from is None
    api_url, params = f.calls[0]
    assert api_url == "https://en.wikipedia.org/w/api.php"
    assert params["titles"] == "Kintsugi" and params["redirects"] == "1"


def test_title_is_decoded_from_url():
    f = fetcher_returning(api_response(ARTICLE_TEXT))
    fetch_article("https://en.wikipedia.org/wiki/Caf%C3%A9_au_lait", f, 10)
    assert f.calls[0][1]["titles"] == "Café au lait"


def test_redirect_is_reported():
    data = api_response(ARTICLE_TEXT, title="Kintsugi")
    data["query"]["redirects"] = [{"from": "Kintsukuroi", "to": "Kintsugi"}]
    assert fetch_article(URL, fetcher_returning(data), 3000).redirected_from == "Kintsukuroi"


def test_disambiguation_is_a_failure():
    f = fetcher_returning(api_response(ARTICLE_TEXT, pageprops={"disambiguation": ""}))
    with pytest.raises(SourceError, match="disambiguation"):
        fetch_article(URL, f, 10)


def test_missing_page_is_a_failure():
    with pytest.raises(SourceError, match="no page titled"):
        fetch_article(URL, fetcher_returning({"query": {"pages": [{"title": "X", "missing": True}]}}), 10)


def test_thin_article_is_a_failure():
    with pytest.raises(SourceError, match="too thin"):
        fetch_article(URL, fetcher_returning(api_response("short text")), 3000)


@pytest.mark.parametrize(
    "url", ["https://example.com/wiki/X", "https://en.wikipedia.org/", "https://en.wikipedia.org/w/index.php"]
)
def test_unsupported_urls_rejected(url):
    with pytest.raises(SourceError):
        fetch_article(url, fetcher_returning({}), 10)


def test_http_fetcher_requires_contact(monkeypatch):
    monkeypatch.delenv("WIKI_CONTACT", raising=False)
    with pytest.raises(SourceError, match="WIKI_CONTACT"):
        http_fetcher()


def test_http_fetcher_sends_descriptive_user_agent(monkeypatch):
    monkeypatch.setenv("WIKI_CONTACT", "me@example.com")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["ua"] = request.headers["user-agent"]
        return httpx.Response(200, json={"ok": True})

    fetch = http_fetcher(client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert fetch("https://en.wikipedia.org/w/api.php", {}) == {"ok": True}
    assert "reel-factory" in seen["ua"] and "me@example.com" in seen["ua"]


def test_http_errors_become_source_errors(monkeypatch):
    monkeypatch.setenv("WIKI_CONTACT", "me@example.com")
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(SourceError, match="could not reach"):
        http_fetcher(client=client)("https://en.wikipedia.org/w/api.php", {})
