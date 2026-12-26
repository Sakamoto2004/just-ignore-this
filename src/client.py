import logging
import time
from typing import Any, Iterator
import requests

logger = logging.getLogger("scraper.client")


def create_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": "OptiSigns-Article-Fetcher/1.0",
        "Accept": "application/json",
    })
    return session


def fetch_json(
    session: requests.Session,
    url: str,
    retries: int = 3,
    timeout: int = 30
) -> dict[str, Any]:
    resp: requests.Response | None = None
    for attempt in range(1, retries + 1):
        logger.info("GET %s (attempt %d/%d)", url, attempt, retries)
        resp = session.get(url, timeout=timeout)
        if resp.status_code == 429:
            retry_after = int(resp.headers.get("Retry-After", 5))
            logger.warning("Rate limited (429) on %s; sleeping %ds",
                           url, retry_after)
            time.sleep(retry_after)
            continue
        if resp.status_code >= 400:
            logger.error("HTTP %s for %s", resp.status_code, url)
        resp.raise_for_status()
        return resp.json()

    if resp is not None:
        resp.raise_for_status()
    return {}


def iter_articles_summaries(
    session: requests.Session,
    start_url: str,
    include_next_page: bool = True,
) -> Iterator[dict[str, Any]]:
    """Yield article summary dicts across offset or cursor pagination."""
    url: str | None = start_url
    page = 0
    while url:
        page += 1
        logger.info("Fetching article list page %d: %s", page, url)
        data = fetch_json(session, url)
        articles = data.get("articles", [])
        logger.info("Page %d returned %d article summaries",
                    page, len(articles))

        for article in articles:
            yield article

        if include_next_page is False:
            break
        next_page = data.get("next_page")
        if next_page:
            url = next_page
        else:
            url = None
