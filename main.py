import argparse
import logging
import os
import time
from .cleaner import clean_html_to_markdown, slugify
from .client import create_session, fetch_json, iter_articles_summaries
from .guard import evaluate_article_guard, load_existing_state
from .logger import setup_logging
from .writer import resolve_unique_slug, write_article_markdown

LIST_URL = (
    "https://support.optisigns.com/api/v2/"
    "help_center/en-us/articles?per_page=50"
)
OUTPUT_DIR = "articles_md"
logger = logging.getLogger("scraper.main")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch OptiSigns Zendesk articles as Markdown."
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable verbose HTTP and HTML-parsing logs."
    )
    args = parser.parse_args()

    setup_logging(logging.DEBUG if args.debug else logging.INFO)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    session = create_session()

    existing_by_id, used_slugs = load_existing_state(OUTPUT_DIR)
    seen_urls: set[str] = set()
    created_count = 0
    updated_count = 0
    skipped_count = 0
    for summary in iter_articles_summaries(session, LIST_URL):
        article_url = summary.get("url")
        if not article_url or article_url in seen_urls:
            continue
        seen_urls.add(article_url)

        article_id = summary.get("id")
        title = summary.get("title") or f"Article {article_id}"
        summary_updated_at = summary.get("updated_at")
        base_slug = slugify(title, article_id)

        action, reason = evaluate_article_guard(
            OUTPUT_DIR,
            article_id,
            base_slug,
            summary_updated_at,
            existing_by_id
        )

        if action == "skip":
            skipped_count += 1
            logger.debug("Skipping article %s: %s", article_id, reason)
            continue

        logger.info("%s article %s: %s (%s)", action.capitalize(),
                    article_id, article_url, reason)
        detail_payload = fetch_json(session, article_url)
        article = detail_payload.get("article", detail_payload)

        article_id = article.get("id", article_id)
        title = article.get("title", title)
        html_url = article.get("html_url", summary.get("html_url", ""))
        updated_at = article.get("updated_at", summary_updated_at or "")

        action, reason = evaluate_article_guard(
            OUTPUT_DIR,
            article_id,
            slugify(title, article_id),
            updated_at,
            existing_by_id
        )
        if action == "skip":
            skipped_count += 1
            logger.debug("Skipping article %s after detail check: %s",
                         article_id, reason)
            continue

        id_key = str(article_id) if article_id is not None else None
        existing = existing_by_id.get(id_key) if id_key else None
        preferred_slug = existing.slug if existing else None

        base_slug = slugify(title, article_id)
        slug = resolve_unique_slug(
            base_slug,
            article_id,
            used_slugs,
            preferred_slug=preferred_slug
        )

        logger.debug(
            "Parsing HTML -> Markdown for article %s (%s)",
            article_id,
            title
        )
        markdown_body = clean_html_to_markdown(
            article.get("body"),
            article_id=article_id
        )
        file_path = write_article_markdown(
            output_dir=OUTPUT_DIR,
            slug=slug,
            article_id=article_id,
            title=title,
            html_url=html_url,
            updated_at=updated_at,
            markdown_body=markdown_body,
        )

        if id_key:
            existing_by_id[id_key] = type(existing)(
                article_id=id_key,
                slug=slug,
                path=file_path,
                updated_at=updated_at,
            ) if existing else \
                __import__("scraper.guard",
                           fromlist=["ExistingArticle"]).ExistingArticle(
                article_id=id_key,
                slug=slug,
                path=file_path,
                updated_at=updated_at,
            )

        if action == "update":
            updated_count += 1
        else:
            created_count += 1

        time.sleep(0.2)

    logger.info(
        "Done: created %d, updated %d, skipped %d in ./%s/",
        created_count,
        updated_count,
        skipped_count,
        OUTPUT_DIR,
    )


if __name__ == "__main__":
    main()
