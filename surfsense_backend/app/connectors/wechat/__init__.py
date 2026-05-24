"""WeChat 公众号 article connector."""

from app.connectors.wechat.wechat_connector import (
    WeChatArticle,
    WeChatArticleConnector,
    WeChatFetchError,
)

__all__ = [
    "WeChatArticle",
    "WeChatArticleConnector",
    "WeChatFetchError",
]
