# WeChat 公众号 Article Connector — Known Limits

The WeChat connector (`surfsense_backend/app/connectors/wechat/`) ingests a
single `https://mp.weixin.qq.com/s/...` URL as a SurfSense source. This
document lists failure modes the connector handles explicitly and the ones
that are out of scope.

## Handled failure modes (raise `WeChatFetchError` with `.reason`)

| Reason            | When                                                                            |
| ----------------- | ------------------------------------------------------------------------------- |
| `invalid_url`     | URL is not `mp.weixin.qq.com/s/...`.                                            |
| `http_error`      | Network error, non-2xx status, redirect loop, or timeout (10s default).         |
| `login_required`  | WeChat returned the "请在微信客户端打开链接" interstitial / `weui-msg` page.    |
| `missing_body`    | `#js_content` is absent — typically video-only, image-only, or removed posts.   |
| `empty_body`      | `#js_content` exists but markdown conversion produced no text.                  |

Callers should map these `.reason` codes to a `DocumentStatus.failed(...)`
record so the user can see *why* a specific URL didn't ingest, without
retrying losers forever.

## Known unsupported article types

These currently fall through as `missing_body` or `empty_body` — they parse
without crashing, but the resulting `WeChatArticle` is not useful:

- **Pure video articles** — body is a single video player iframe; no
  CJK text to retrieve against.
- **Pure image-set articles** (图集 / 九宫格) — body is only `<img>` tags,
  with no caption text. We extract `image_urls` but `body_markdown` is empty.
- **Deleted /违规 articles** — WeChat returns a `global_error_msg` page;
  detected as `login_required`.
- **Subscription-walled articles** (付费内容 preview) — first paragraph is
  visible, paywall replaces the rest. Ingest succeeds but content is partial.

## Out of scope (per issue 0004)

- **Image download / embedding**: only `image_urls` are extracted; the
  binaries are not fetched, stored, or embedded.
- **公众号 historical crawl**: this connector ingests one URL at a time. A
  separate issue covers walking a 公众号's history (requires the WeChat
  Open Platform credentials, not a simple HTTP scrape).
- **Login-required reposts**: SurfSense never logs into WeChat. Anything
  that needs a WeChat session cookie is intentionally not supported.
- **JavaScript-rendered articles**: WeChat occasionally A/B-tests a layout
  whose body is JS-injected. The current `httpx` + `BeautifulSoup` pipeline
  cannot execute JS; if these become common, switch to Playwright.

## Real-world URL test coverage

CI runs against cached HTML fixtures under
`surfsense_backend/tests/fixtures/wechat_*.html` — **CI must not hit
mp.weixin.qq.com** (rate-limited and prone to interstitials when called
from datacenter IPs).

For local validation against real URLs, the issue calls for 2+ articles.
Drop a fresh snapshot under `tests/fixtures/wechat_<slug>.html` and either
add a parametrized test case or run the connector ad-hoc:

```python
import asyncio
from app.connectors.wechat import WeChatArticleConnector

article = asyncio.run(
    WeChatArticleConnector().fetch_article("https://mp.weixin.qq.com/s/...")
)
print(article.title, len(article.body_markdown), article.image_urls[:3])
```

## Headers

Default request headers (override via `WeChatArticleConnector(headers=...)`):

- `User-Agent`: iPhone Safari (mobile UA — desktop UAs trigger the "open
  in WeChat" interstitial more often).
- `Accept-Language`: `zh-CN,zh;q=0.9,en;q=0.5`.
- `Accept`: `text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8`.
- Timeout: 10s.
