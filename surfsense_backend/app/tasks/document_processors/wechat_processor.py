"""WeChat 公众号 article document processor.

Pulls an article via `WeChatArticleConnector`, wraps the parsed markdown in
the standard SurfSense ``<DOCUMENT>...</DOCUMENT>`` envelope, generates a
summary + chunks, and persists a `Document` row.

Mirrors the 2-phase status flow used by `youtube_processor` so the UI sees
a pending row immediately and transitions through processing → ready/failed.
"""

from __future__ import annotations

import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.wechat import (
    WeChatArticle,
    WeChatArticleConnector,
    WeChatFetchError,
)
from app.db import Document, DocumentStatus, DocumentType
from app.services.llm_service import get_user_long_context_llm
from app.services.task_logging_service import TaskLoggingService
from app.utils.document_converters import (
    create_document_chunks,
    generate_content_hash,
    generate_document_summary,
    generate_unique_identifier_hash,
)

from .base import (
    check_document_by_unique_identifier,
    get_current_timestamp,
    safe_set_chunks,
)


def build_document_envelope(article: WeChatArticle) -> str:
    """Wrap a parsed WeChat article in the standard SurfSense METADATA/CONTENT envelope.

    Pure function — kept separate from `add_wechat_article_document` so it
    can be unit-tested without a DB / LLM.
    """
    metadata_sections = [
        (
            "METADATA",
            [
                f"TITLE: {article.title}",
                f"URL: {article.url}",
                f"AUTHOR: {article.author or 'Unknown'}",
                f"PUBLISH_DATE: {article.publish_date or 'Unknown'}",
                "SOURCE: WeChat 公众号 (Official Account)",
                f"IMAGE_COUNT: {len(article.image_urls)}",
            ],
        ),
        (
            "CONTENT",
            ["FORMAT: markdown", "TEXT_START", article.body_markdown, "TEXT_END"],
        ),
    ]
    parts = ["<DOCUMENT>"]
    for section_title, section_content in metadata_sections:
        parts.append(f"<{section_title}>")
        parts.extend(section_content)
        parts.append(f"</{section_title}>")
    parts.append("</DOCUMENT>")
    return "\n".join(parts)


async def add_wechat_article_document(
    session: AsyncSession,
    url: str,
    search_space_id: int,
    user_id: str,
    notification=None,
    connector: WeChatArticleConnector | None = None,
) -> Document | None:
    """Fetch + parse a WeChat 公众号 article URL and persist it as a Document.

    Args:
        session: Database session.
        url: ``https://mp.weixin.qq.com/s/...`` URL.
        search_space_id: Target search space.
        user_id: Owning user id.
        notification: Optional notification row — its `notification_metadata`
            is updated with `document_id` once Phase 1 completes so the stale
            cleanup task can recover from worker crashes.
        connector: Override the WeChat connector (used by tests to inject a
            stub `fetch_article`).

    Returns:
        The created/updated `Document`, or ``None`` if the article was
        unchanged from an existing READY document.
    """
    task_logger = TaskLoggingService(session, search_space_id)
    log_entry = await task_logger.log_task_start(
        task_name="wechat_article_document",
        source="background_task",
        message=f"Starting WeChat article processing for: {url}",
        metadata={"url": url, "user_id": str(user_id)},
    )

    wechat_connector = connector or WeChatArticleConnector()
    document: Document | None = None
    is_new_document = False
    existing_document: Document | None = None

    try:
        # Use the URL itself as the stable identifier — WeChat article URLs
        # contain a unique `__biz` + `sn` pair so they're a fine dedupe key.
        unique_identifier_hash = generate_unique_identifier_hash(
            DocumentType.WECHAT_ARTICLE, url, search_space_id
        )

        existing_document = await check_document_by_unique_identifier(
            session, unique_identifier_hash
        )

        # PHASE 1: pending row visible in UI
        if existing_document:
            document = existing_document
            if DocumentStatus.is_state(
                existing_document.status, DocumentStatus.PENDING
            ) or DocumentStatus.is_state(
                existing_document.status, DocumentStatus.PROCESSING
            ):
                logging.info(
                    f"WeChat article {url} already pending/processing. Returning existing."
                )
                return existing_document
        else:
            document = Document(
                title=f"WeChat Article: {url}",
                document_type=DocumentType.WECHAT_ARTICLE,
                document_metadata={"url": url},
                content="Processing article...",
                content_hash=unique_identifier_hash,
                unique_identifier_hash=unique_identifier_hash,
                embedding=None,
                chunks=[],
                status=DocumentStatus.pending(),
                search_space_id=search_space_id,
                updated_at=get_current_timestamp(),
                created_by_id=user_id,
            )
            session.add(document)
            await session.commit()
            is_new_document = True

            if notification and notification.notification_metadata is not None:
                from sqlalchemy.orm.attributes import flag_modified

                notification.notification_metadata["document_id"] = document.id
                flag_modified(notification, "notification_metadata")
                await session.commit()

        # PHASE 2: processing
        document.status = DocumentStatus.processing()
        await session.commit()

        await task_logger.log_task_progress(
            log_entry,
            f"Fetching WeChat article: {url}",
            {"stage": "article_fetch"},
        )

        try:
            article = await wechat_connector.fetch_article(url)
        except WeChatFetchError as exc:
            # Surface the structured reason in the failure state so the UI
            # can show *why* a URL didn't ingest (login wall, missing body…).
            reason = f"{exc.reason}: {exc}"
            document.status = DocumentStatus.failed(reason[:200])
            document.updated_at = get_current_timestamp()
            await session.commit()
            await task_logger.log_task_failure(
                log_entry,
                f"Failed to fetch WeChat article: {url}",
                str(exc),
                {"error_type": "WeChatFetchError", "reason": exc.reason},
            )
            raise

        document.title = article.title
        await session.commit()

        combined_document_string = build_document_envelope(article)
        content_hash = generate_content_hash(combined_document_string, search_space_id)

        if (
            not is_new_document
            and existing_document is not None
            and existing_document.content_hash == content_hash
        ):
            logging.info(
                f"WeChat article {url} unchanged from existing READY copy. Marking ready."
            )
            document.status = DocumentStatus.ready()
            await session.commit()
            return document

        user_llm = await get_user_long_context_llm(session, user_id, search_space_id)
        if not user_llm:
            raise RuntimeError(
                f"No long context LLM configured for user {user_id} in search space {search_space_id}"
            )

        document_metadata_for_summary = {
            "url": url,
            "title": article.title,
            "author": article.author or "Unknown",
            "publish_date": article.publish_date or "Unknown",
            "document_type": "WeChat 公众号 Article",
            "image_count": len(article.image_urls),
        }
        summary_content, summary_embedding = await generate_document_summary(
            combined_document_string, user_llm, document_metadata_for_summary
        )

        chunks = await create_document_chunks(combined_document_string)

        # PHASE 3: ready
        document.content = summary_content
        document.content_hash = content_hash
        document.embedding = summary_embedding
        document.document_metadata = {
            "url": url,
            "title": article.title,
            "author": article.author,
            "publish_date": article.publish_date,
            "image_urls": article.image_urls,
        }
        await safe_set_chunks(session, document, chunks)
        document.source_markdown = combined_document_string
        document.status = DocumentStatus.ready()
        document.updated_at = get_current_timestamp()

        await session.commit()
        await session.refresh(document)

        await task_logger.log_task_success(
            log_entry,
            f"Successfully processed WeChat article: {article.title}",
            {
                "document_id": document.id,
                "title": document.title,
                "content_hash": content_hash,
                "chunks_count": len(chunks),
            },
        )
        return document

    except SQLAlchemyError as db_error:
        if document is not None:
            try:
                document.status = DocumentStatus.failed(
                    f"Database error: {str(db_error)[:150]}"
                )
                document.updated_at = get_current_timestamp()
                await session.commit()
            except Exception:
                await session.rollback()
        else:
            await session.rollback()
        await task_logger.log_task_failure(
            log_entry,
            f"Database error while processing WeChat article: {url}",
            str(db_error),
            {"error_type": "SQLAlchemyError"},
        )
        raise

    except Exception as exc:
        if document is not None:
            try:
                document.status = DocumentStatus.failed(str(exc)[:200])
                document.updated_at = get_current_timestamp()
                await session.commit()
            except Exception:
                await session.rollback()
        else:
            await session.rollback()
        await task_logger.log_task_failure(
            log_entry,
            f"Failed to process WeChat article: {url}",
            str(exc),
            {"error_type": type(exc).__name__},
        )
        logging.error(f"Failed to process WeChat article: {exc!s}")
        raise
