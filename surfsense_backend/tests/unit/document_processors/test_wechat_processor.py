"""Unit tests for the WeChat article document processor's pure helpers.

The full `add_wechat_article_document` flow touches the DB + LLM and is
covered by integration tests once a real lite stack is running. The pure
content-shaping helper is what's most likely to silently break, so it gets
its own coverage here.
"""

from __future__ import annotations

import pytest

from app.connectors.wechat import WeChatArticle
from app.tasks.document_processors.wechat_processor import build_document_envelope


@pytest.fixture
def sample_article() -> WeChatArticle:
    return WeChatArticle(
        url="https://mp.weixin.qq.com/s/abc123XYZ",
        title="量化研报：因子拥挤度的最新观察",  # noqa: RUF001
        body_markdown="## 核心结论\n\n价值因子拥挤度上升。",
        author="某券商金工研究",
        publish_date="2024-11-15",
        image_urls=["https://mmbiz.qpic.cn/foo.png"],
    )


def test_envelope_contains_metadata_and_content_sections(sample_article):
    envelope = build_document_envelope(sample_article)
    assert envelope.startswith("<DOCUMENT>")
    assert envelope.endswith("</DOCUMENT>")
    assert "<METADATA>" in envelope and "</METADATA>" in envelope
    assert "<CONTENT>" in envelope and "</CONTENT>" in envelope


def test_envelope_preserves_cjk_title_and_body(sample_article):
    envelope = build_document_envelope(sample_article)
    assert "量化研报：因子拥挤度的最新观察" in envelope  # noqa: RUF001
    assert "价值因子拥挤度上升" in envelope


def test_envelope_includes_author_publish_date_url(sample_article):
    envelope = build_document_envelope(sample_article)
    assert "AUTHOR: 某券商金工研究" in envelope
    assert "PUBLISH_DATE: 2024-11-15" in envelope
    assert "URL: https://mp.weixin.qq.com/s/abc123XYZ" in envelope


def test_envelope_image_count_reflects_extracted_images(sample_article):
    envelope = build_document_envelope(sample_article)
    assert "IMAGE_COUNT: 1" in envelope


def test_envelope_falls_back_to_unknown_when_author_and_date_missing():
    article = WeChatArticle(
        url="https://mp.weixin.qq.com/s/xyz",
        title="标题",
        body_markdown="body",
    )
    envelope = build_document_envelope(article)
    assert "AUTHOR: Unknown" in envelope
    assert "PUBLISH_DATE: Unknown" in envelope


def test_envelope_uses_markdown_format_marker(sample_article):
    envelope = build_document_envelope(sample_article)
    # Distinguishes WeChat output (markdown) from YouTube output (transcript).
    assert "FORMAT: markdown" in envelope
    assert "TEXT_START" in envelope and "TEXT_END" in envelope
