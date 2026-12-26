from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal
import logging
import os
import re

logger = logging.getLogger("scraper.guard")

FRONTMATTER_ID_RE = re.compile(r"^id:\s*(\d+)\s*$", re.MULTILINE)
FRONTMATTER_UPDATED_RE = re.compile(
    r'^updated_at:\s*["\']?([^"\'\r\n]+)["\']?\s*$', re.MULTILINE)

GuardAction = Literal["create", "skip", "update"]


@dataclass
class ExistingArticle:
    article_id: str
    slug: str
    path: str
    updated_at: str | None


def parse_timestamp(value: str | None) -> datetime | None:
    """Parse ISO-8601 timestamps (including trailing 'Z')"""
    """into UTC-aware datetimes."""
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def load_existing_state(
    output_dir: str
) -> tuple[dict[str, ExistingArticle], set[str]]:
    """Return (existing_by_id, used_slugs)"""
    """from Markdown files already on disk."""
    existing_by_id: dict[str, ExistingArticle] = {}
    used_slugs: set[str] = set()

    if not os.path.isdir(output_dir):
        logger.info("Output directory '%s' does not exist yet; starting fresh",
                    output_dir)
        return existing_by_id, used_slugs

    for name in os.listdir(output_dir):
        if not name.endswith(".md"):
            continue
        stem = name[:-3]
        used_slugs.add(stem)

        file_path = os.path.join(output_dir, name)
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                header = f.read(1024)
        except OSError as exc:
            logger.warning("Could not read existing file '%s': %s",
                           file_path, exc)
            continue
        id_match = FRONTMATTER_ID_RE.search(header)
        if not id_match:
            continue

        article_id = id_match.group(1)
        updated_match = FRONTMATTER_UPDATED_RE.search(header)
        updated_at = updated_match.group(1).strip() if updated_match else None

        existing_by_id[article_id] = ExistingArticle(
            article_id=article_id,
            slug=stem,
            path=file_path,
            updated_at=updated_at,
        )

    logger.info(
        "Loaded guard state from '%s': %d IDs, %d slugs",
        output_dir,
        len(existing_by_id),
        len(used_slugs),
    )
    return existing_by_id, used_slugs


def evaluate_article_guard(
    output_dir: str,
    article_id: Any,
    base_slug: str,
    remote_updated_at: str | None,
    existing_by_id: dict[str, ExistingArticle],
) -> tuple[GuardAction, str]:
    """Decide whether to create, skip, or update an article."""
    id_key = str(article_id) if article_id is not None else None
    existing = existing_by_id.get(id_key) if id_key else None

    if existing is None:
        candidate_path = os.path.join(output_dir, f"{base_slug}.md")
        if os.path.exists(candidate_path):
            return "update",
            f"matched existing file {candidate_path} without ID metadata"
        return "create", "not found on disk"

    local_dt = parse_timestamp(existing.updated_at)
    remote_dt = parse_timestamp(remote_updated_at)

    if remote_dt is not None and local_dt is not None:
        if remote_dt > local_dt:
            return "update", (
                f"remote updated_at ({remote_updated_at}) "
                f"> local ({existing.updated_at})"
            )
        return "skip", (
            f"up to date (remote={remote_updated_at}, "
            f"local={existing.updated_at})"
        )

    # Fallback to exact string comparison
    # if either timestamp could not be parsed
    if remote_updated_at and remote_updated_at != existing.updated_at:
        return "update", (
            f"updated_at changed ({existing.updated_at} "
            f"-> {remote_updated_at})"
        )
    return "skip", f"unchanged updated_at ({existing.updated_at})"
