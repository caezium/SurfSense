# WeChat 公众号 article connector

Type: AFK

## What

Add a connector that ingests a WeChat article URL (mp.weixin.qq.com/s/...) as a SurfSense source.

## Approach

1. Create a new connector under `surfsense_backend/app/connectors/wechat/` following the existing connector pattern (read 1-2 existing connectors first — likely `file_upload` and `notion` are the closest analogues).
2. Connector input: a URL. Connector output: a parsed document with title, author (if available), publish date, body markdown, image URLs.
3. Use `httpx` with realistic User-Agent + Accept-Language: zh-CN. 10s timeout.
4. Parse HTML, extract `#js_content`, convert to markdown.
5. Pipe through the standard SurfSense indexing pipeline.

## Acceptance

- Works on 2+ different real 公众号 article URLs.
- Integration test against a CACHED HTML fixture (don't hit live URLs in CI).
- `docs/wechat-connector-limits.md` documenting login-walled / video-only / image-only article failure modes.

## Out of scope

- Downloading + embedding images.
- 公众号 historical crawl (separate later issue).
