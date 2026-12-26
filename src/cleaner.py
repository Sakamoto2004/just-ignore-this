import logging
import re
from typing import Any
from bs4 import BeautifulSoup
from markdownify import markdownify as md

logger = logging.getLogger("scraper.cleaner")
REMOVE_TAGS = ["nav", "header", "footer", "aside", "script", "style",
               "noscript", "iframe"]
AD_NAV_PATTERN = re.compile(
    (
        r"(^|[-_])(ad|ads|advert|advertisement|promo|banner|nav|"
        r"navbar|sidebar|toc|breadcrumb|cookie|popup|modal)([-_]|$)"
    ),
    re.IGNORECASE,
)


def slugify(text: str, fallback_id: Any) -> str:
    """Create a filesystem-safe slug from the article title."""
    slug = text.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug or f"article-{fallback_id}"


def clean_html_to_markdown(
    html: str | None,
    article_id: str | None
) -> str:
    """Strip nav/ads/boilerplate and convert remaining HTML to clean Markdown."""
    if not html:
        logger.debug("Article %s has empty HTML body", article_id)
        return ""

    soup = BeautifulSoup(html, "html.parser")
    removed_tags = 0
    removed_boilerplate = 0

    for tag in soup.find_all(REMOVE_TAGS):
        tag.decompose()
        removed_tags += 1

    for el in soup.find_all(True):
        if el.decomposed or el.parent is None:
            continue
        attrs = el.attrs
        if not attrs:
            continue
        classes = el.get("class") or []
        el_id = el.get("id") or ""
        role = el.get("role") or ""

        if role in {"navigation", "banner", "complementary", "contentinfo"}:
            el.decompose()
            removed_boilerplate += 1
            continue

        tokens = list(classes) + ([el_id] if el_id else [])
        if any(AD_NAV_PATTERN.search(token) for token in tokens):
            el.decompose()
            removed_boilerplate += 1

    markdown = md(str(soup), heading_style="ATX", bullets="-")
    markdown = re.sub(r"\n{3,}", "\n\n", markdown).strip()

    logger.debug(
        (
            "Parsed article %s: stripped %d tags, "
            "%d boilerplate blocks -> %d chars MD"
        ),
        article_id,
        removed_tags,
        removed_boilerplate,
        len(markdown),
    )
    return markdown
