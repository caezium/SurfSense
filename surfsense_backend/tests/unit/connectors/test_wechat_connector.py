"""Unit tests for the WeChat 公众号 article connector.

CI must NEVER hit mp.weixin.qq.com — all parsing is exercised against
cached HTML fixtures under `tests/fixtures/`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.connectors.wechat import (
    WeChatArticle,
    WeChatArticleConnector,
    WeChatFetchError,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
SAMPLE_URL = "https://mp.weixin.qq.com/s/abc123XYZ"


def _read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_parse_article_extracts_title_author_date():
    article = WeChatArticleConnector.parse_html(
        _read_fixture("wechat_article_sample.html"),
        url=SAMPLE_URL,
    )
    assert isinstance(article, WeChatArticle)
    assert article.url == SAMPLE_URL
    assert article.title == "量化研报：因子拥挤度的最新观察"  # noqa: RUF001
    assert article.author == "某券商金工研究"
    assert article.publish_date == "2024-11-15"


def test_parse_article_preserves_cjk_in_body():
    article = WeChatArticleConnector.parse_html(
        _read_fixture("wechat_article_sample.html"),
        url=SAMPLE_URL,
    )
    assert "价值因子拥挤度" in article.body_markdown
    assert "动量因子" in article.body_markdown
    # Heading converted to ATX style
    assert "核心结论" in article.body_markdown


def test_parse_article_keeps_table_structure_in_markdown():
    article = WeChatArticleConnector.parse_html(
        _read_fixture("wechat_article_sample.html"),
        url=SAMPLE_URL,
    )
    # markdownify should render the table; both cells must survive intact.
    assert "价值" in article.body_markdown
    assert "30%" in article.body_markdown
    assert "动量" in article.body_markdown
    assert "75%" in article.body_markdown


def test_parse_article_resolves_lazy_loaded_image_urls():
    article = WeChatArticleConnector.parse_html(
        _read_fixture("wechat_article_sample.html"),
        url=SAMPLE_URL,
    )
    assert article.image_urls == [
        "https://mmbiz.qpic.cn/sample-figure-1.png",
    ]
    # The placeholder data:image src must NOT leak through; the data-src
    # should have been promoted into the markdown body.
    assert "data:image/gif;base64" not in article.body_markdown
    assert "sample-figure-1.png" in article.body_markdown


def test_to_metadata_includes_source_url_author_date_images():
    article = WeChatArticleConnector.parse_html(
        _read_fixture("wechat_article_sample.html"),
        url=SAMPLE_URL,
    )
    meta = article.to_metadata()
    assert meta["source"] == "wechat_official_account"
    assert meta["url"] == SAMPLE_URL
    assert meta["author"] == "某券商金工研究"
    assert meta["publish_date"] == "2024-11-15"
    assert meta["image_urls"] == ["https://mmbiz.qpic.cn/sample-figure-1.png"]


def test_login_wall_raises_with_reason():
    with pytest.raises(WeChatFetchError) as exc_info:
        WeChatArticleConnector.parse_html(
            _read_fixture("wechat_login_wall.html"),
            url=SAMPLE_URL,
        )
    assert exc_info.value.reason == "login_required"


def test_missing_body_raises_with_reason():
    html = "<html><body><div>no js_content here</div></body></html>"
    with pytest.raises(WeChatFetchError) as exc_info:
        WeChatArticleConnector.parse_html(html, url=SAMPLE_URL)
    assert exc_info.value.reason == "missing_body"


def test_empty_body_raises_with_reason():
    html = '<html><body><div id="js_content">   </div></body></html>'
    with pytest.raises(WeChatFetchError) as exc_info:
        WeChatArticleConnector.parse_html(html, url=SAMPLE_URL)
    assert exc_info.value.reason == "empty_body"


@pytest.mark.asyncio
async def test_fetch_article_rejects_non_wechat_url():
    connector = WeChatArticleConnector()
    with pytest.raises(WeChatFetchError) as exc_info:
        await connector.fetch_article("https://example.com/some/article")
    assert exc_info.value.reason == "invalid_url"


def test_connector_default_headers_include_zh_cn():
    connector = WeChatArticleConnector()
    assert connector.headers["Accept-Language"].startswith("zh-CN")
    assert "Mobile" in connector.headers["User-Agent"]


def test_connector_custom_timeout_and_header_override():
    connector = WeChatArticleConnector(
        timeout=5.0,
        headers={"X-Custom": "1", "Accept-Language": "zh-TW"},
    )
    assert connector.timeout == 5.0
    assert connector.headers["X-Custom"] == "1"
    # Override wins over default
    assert connector.headers["Accept-Language"] == "zh-TW"
