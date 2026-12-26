import logging
import os
from typing import Any

logger = logging.getLogger("scraper.writer")


def resolve_unique_slug(
    base_slug: str,
    article_id: Any,
    used_slugs: set[str],
    preferred_slug: str | None = None,
) -> str:
    if preferred_slug:
        used_slugs.add(preferred_slug)
        return preferred_slug

    slug = f"{base_slug}-{article_id}" if base_slug \
        in used_slugs else base_slug
    used_slugs.add(slug)
    return slug


def write_article_markdown(
    output_dir: str,
    slug: str,
    article_id: Any,
    title: str,
    html_url: str,
    updated_at: str,
    markdown_body: str,
) -> str:
    escaped_title = title.replace('"', '\\"')
    content = (
        f"---\n"
        f"id: {article_id}\n"
        f'title: "{escaped_title}"\n'
        f"url: {html_url}\n"
        f"updated_at: {updated_at}\n"
        f"---\n\n"
        f"# {title}\n\n"
        f"{markdown_body}\n"
    )
    file_path = os.path.join(output_dir, f"{slug}.md")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    logger.info("Wrote %s (%d chars)", file_path, len(content))
    return file_path
