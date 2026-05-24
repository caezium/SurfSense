"""WeChat 公众号 (Official Account) article connector.

Fetches a `mp.weixin.qq.com/s/...` URL and parses the article body into a
structured `WeChatArticle` (title, author, publish date, markdown body,
image URLs).

Scope (issue 0004):
- Single-URL ingest. No historical crawl.
- No image download / embedding — only URL extraction.
- Login-walled, video-only, and image-only articles are surfaced as failure
  modes via `WeChatFetchError` rather than silently returning empty content.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import httpx
from bs4 import BeautifulSoup, Tag
from markdownify import markdownify

WECHAT_HOST_PATTERN = re.compile(r"^https?://mp\.weixin\.qq\.com/s/", re.IGNORECASE)

# Realistic mobile-Safari UA — desktop UAs sometimes trigger the
# "open in WeChat client" interstitial instead of the article HTML.
_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 "
        "Mobile/15E148 Safari/604.1"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

_DEFAULT_TIMEOUT = 10.0


class WeChatFetchError(Exception):
    """Raised when a WeChat article cannot be fetched or parsed.

    The `reason` attribute is a short machine-readable tag
    (e.g. ``"login_required"``, ``"empty_body"``) suitable for logging /
    metrics; the message is human-readable.
    """

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass
class WeChatArticle:
    """Parsed WeChat article ready for the SurfSense indexing pipeline."""

    url: str
    title: str
    body_markdown: str
    author: str | None = None
    publish_date: str | None = None
    image_urls: list[str] = field(default_factory=list)

    def to_metadata(self) -> dict[str, Any]:
        return {
            "source": "wechat_official_account",
            "url": self.url,
            "author": self.author,
            "publish_date": self.publish_date,
            "image_urls": self.image_urls,
        }


class WeChatArticleConnector:
    """Fetch + parse a single 公众号 article.

    Usage:
        connector = WeChatArticleConnector()
        article = await connector.fetch_article("https://mp.weixin.qq.com/s/...")
        # article.title, article.body_markdown, article.image_urls, ...
    """

    def __init__(
        self,
        *,
        timeout: float = _DEFAULT_TIMEOUT,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.timeout = timeout
        self.headers = {**_DEFAULT_HEADERS, **(headers or {})}

    async def fetch_article(self, url: str) -> WeChatArticle:
        """Fetch a WeChat 公众号 article URL and return a parsed `WeChatArticle`.

        Raises `WeChatFetchError` on network failure, non-200 response, or
        when the page is not a parseable article (login wall, video-only).
        """
        if not WECHAT_HOST_PATTERN.match(url):
            raise WeChatFetchError(
                f"Not a WeChat 公众号 article URL: {url}",
                reason="invalid_url",
            )

        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=True,
                headers=self.headers,
            ) as client:
                response = await client.get(url)
                response.raise_for_status()
                html = response.text
        except httpx.HTTPError as exc:
            raise WeChatFetchError(
                f"HTTP error fetching {url}: {exc}",
                reason="http_error",
            ) from exc

        return self.parse_html(html, url=url)

    @staticmethod
    def parse_html(html: str, *, url: str) -> WeChatArticle:
        """Parse already-fetched WeChat article HTML into a `WeChatArticle`.

        Kept as a pure function so it's trivially testable against cached
        fixtures (CI must not hit live mp.weixin.qq.com).
        """
        soup = BeautifulSoup(html, "html.parser")

        if _looks_like_login_wall(soup):
            raise WeChatFetchError(
                "Article requires WeChat client login or has been deleted",
                reason="login_required",
            )

        body_node = soup.find(id="js_content")
        if not isinstance(body_node, Tag):
            raise WeChatFetchError(
                "Article body (#js_content) not found — likely a video-only "
                "or image-only article, or an unsupported page layout",
                reason="missing_body",
            )

        title = _extract_title(soup)
        author = _extract_author(soup)
        publish_date = _extract_publish_date(soup)
        image_urls = _extract_image_urls(body_node)
        body_markdown = _body_to_markdown(body_node)

        if not body_markdown.strip():
            raise WeChatFetchError(
                "Article body is empty after markdown conversion",
                reason="empty_body",
            )

        return WeChatArticle(
            url=url,
            title=title,
            body_markdown=body_markdown,
            author=author,
            publish_date=publish_date,
            image_urls=image_urls,
        )


def _extract_title(soup: BeautifulSoup) -> str:
    for selector in ("#activity-name", "h1.rich_media_title", "h2.rich_media_title"):
        node = soup.select_one(selector)
        if node and node.get_text(strip=True):
            return node.get_text(strip=True)
    og = soup.find("meta", attrs={"property": "og:title"})
    if isinstance(og, Tag) and og.get("content"):
        return str(og["content"]).strip()
    return "Untitled WeChat Article"


def _extract_author(soup: BeautifulSoup) -> str | None:
    node = soup.find(id="js_name")
    if isinstance(node, Tag):
        text = node.get_text(strip=True)
        if text:
            return text
    og = soup.find("meta", attrs={"property": "og:article:author"})
    if isinstance(og, Tag) and og.get("content"):
        return str(og["content"]).strip()
    return None


def _extract_publish_date(soup: BeautifulSoup) -> str | None:
    # New layout: <em id="publish_time">2024-01-15</em>
    node = soup.find(id="publish_time")
    if isinstance(node, Tag):
        text = node.get_text(strip=True)
        if text:
            return text
    # Old layout: date in a JS variable `var publish_time = "2024-01-15"`
    scripts = soup.find_all("script")
    for script in scripts:
        text = script.string or ""
        match = re.search(
            r'(?:var|const|let)\s+publish_time\s*=\s*["\']([^"\']+)["\']',
            text,
        )
        if match:
            return match.group(1)
    return None


def _extract_image_urls(body_node: Tag) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for img in body_node.find_all("img"):
        if not isinstance(img, Tag):
            continue
        # WeChat lazy-loads images: real URL lives in `data-src`, not `src`.
        candidate = img.get("data-src") or img.get("src")
        if not candidate:
            continue
        url = str(candidate).strip()
        if url and url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def _body_to_markdown(body_node: Tag) -> str:
    # Normalize lazy-loaded images so markdown output has real URLs.
    # WeChat's HTML uses `src` for a placeholder (1px gif / data: URI) and
    # `data-src` for the real CDN URL — so always prefer data-src when present.
    for img in body_node.find_all("img"):
        if not isinstance(img, Tag):
            continue
        data_src = img.get("data-src")
        if data_src:
            img["src"] = data_src

    markdown = markdownify(str(body_node), heading_style="ATX")
    # Collapse runs of >2 blank lines that WeChat's <section> nesting produces.
    return re.sub(r"\n{3,}", "\n\n", markdown).strip()


def _looks_like_login_wall(soup: BeautifulSoup) -> bool:
    """Heuristic for the WeChat login / interstitial pages.

    These pages have no #js_content but contain a `weui_msg` or
    `global_error_msg` shell with prompts like 请使用微信客户端打开.
    """
    if soup.find(id="js_content"):
        return False
    for cls in ("weui-msg", "global_error_msg", "msg_content_wrp"):
        if soup.find(class_=cls):
            return True
    return False
