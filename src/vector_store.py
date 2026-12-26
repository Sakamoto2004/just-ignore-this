import argparse
import re
import logging
import json
import os
from .logger import setup_logging
from pathlib import Path
from typing import Any
from openai import OpenAI

logger = logging.getLogger("scraper.vector_store")

DEFAULT_INPUT_DIR = "article_md"
DEFAULT_STATE_FILE = os.path.join(
    DEFAULT_INPUT_DIR,
    ".vector_store_state.json"
)
FRONTMATTER_ID_RE = re.compile(r"^id:\s*(\d+)\s*$", re.MULTILINE)
FRONTMATTER_UPDATED_RE = re.compile(
    r'^updated_at:\s*["\']?([^"\'\r\n]+)["\']?\s*$', re.MULTILINE
)
DEFAULT_STORE_NAME = "Help Center Articles"

# Explicit static chunking strategy:
# - 800-token windows keep most Help Center sections intact in a single chunk
# - 200-token overlap preserves context across section/step boundaries
CHUNKING_STRATEGY: dict[str, Any] = {
    "type": "static",
    "static": {
        "max_chunk_size_tokens": 800,
        "chunk_overlap_tokens": 200,
    }
}


def _load_state(state_path: str) -> dict[str, Any]:
    if not os.path.exists(state_path):
        return {"vector_store_id": None, "articles": {}}
    with open(state_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_state(state_path: str, state: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(state_path) or ".", exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)


def _parse_frontmatter(path: Path) -> tuple[str | None, str | None]:
    header = path.read_text(encoding="utf-8")[:1024]
    id_match = FRONTMATTER_ID_RE.search(header)
    updated_match = FRONTMATTER_UPDATED_RE.search(header)
    return (
        id_match.group(1) if id_match else None,
        updated_match.group(1).strip() if updated_match else None
    )


def get_or_create_vector_store(
    client: OpenAI,
    name: str,
    vector_store_id: str | None = None
) -> Any:
    if vector_store_id:
        store = client.vector_stores.retrieve(vector_store_id=vector_store_id)
        logger.info(
            "Using existing Vector Store: %s (%s)",
            store.name,
            store.id
        )
        return store

    store = client.vector_stores.create(name=name)
    logger.info("created new Vector Store: %s (%s)", store.name, store.id)
    return store


def _detach_previous_file(
    client: OpenAI,
    vector_store_id: str,
    prev: dict[str, Any]
) -> None:
    prev_file_id = prev.get("file_id")
    if not prev_file_id:
        return
    try:
        client.vector_stores.files.delete(
            vector_store_id=vector_store_id,
            file_id=prev_file_id
        )
        logger.info(
            "Detached stale file %s from Vector Store %s",
            prev_file_id,
            vector_store_id
        )
    except Exception as exc:
        logger.warning("Could not detach stale file %s: %s", prev_file_id, exc)
    try:
        client.files.delete(prev_file_id)
    except Exception as exc:
        logger.debug(
            "Could not delete old OpenAI file %s: %s",
            prev_file_id,
            exc
        )


def sync_paths_to_vector_store(
    file_paths: list[str],
    vector_store_id: str | None = None,
    store_name: str = DEFAULT_STORE_NAME,
    state_path: str = DEFAULT_STATE_FILE,
    force_all: bool = False,
) -> None:
    paths = [Path(p) for p in file_paths if Path(p).exists()]
    if not paths:
        logger.info("No created or updated Markdown " +
                    "files to sync to Vector Store.")
        return

    state = _load_state(state_path)
    articles_state: dict[str, Any] = state.setdefault("articles", {})
    effective_store_id = vector_store_id or state.get("vector_store_id")

    client = OpenAI()
    store = get_or_create_vector_store(client, store_name, effective_store_id)
    state["vector_store_id"] = store.id

    embedded_files = 0
    failed_files = 0
    skipped_files = 0
    total_chunks = 0

    for path in paths:
        article_id, updated_at = _parse_frontmatter(path)
        state_key = article_id or path.name
        prev = articles_state.get(state_key)

        if not force_all and prev and updated_at \
                and prev.get("updated_at") == updated_at:
            skipped_files += 1
            logger.debug(
                "Skipping Vector Store upload for %s (already synced at %s)",
                path.name,
                updated_at
            )
            continue

        if prev:
            _detach_previous_file(client, store.id, prev)

        logger.info("Uploading changed file to OpenAI: %s", path.name)
        with path.open("rb") as f:
            file_obj = client.files.create(file=f, purpose="assistants")

        logger.info(
            "Attaching %s (%s) to Vector Store %s",
            path.name,
            file_obj.id,
            store.id
        )
        vs_file = client.vector_stores.files.create_and_poll(
            vector_store_id=store.id,
            file_id=file_obj.id,
            chunking_strategy=CHUNKING_STRATEGY
        )

        if vs_file.status == "completed":
            embedded_files += 1
            file_chunks = 0
            try:
                content_page = client.vector_stores.files.content(
                    vector_store_id=store.id,
                    file_id=file_obj.id
                )
                file_chunks = len(getattr(content_page, "data", []) or [])
            except Exception as exc:
                logger.debug(
                    "Could not fetch exact chunk count for %s: %s",
                    path.name,
                    exc
                )

            total_chunks += file_chunks
            articles_state[state_key] = {
                "path": str(path),
                "updated_at": updated_at,
                "file_id": file_obj.id
            }

            logger.info(
                "Embedded %s (%s): status=%s, chunks=%d",
                path.name,
                file_obj.id,
                vs_file.status,
                file_chunks,
            )
        else:
            failed_files += 1
            logger.error(
                "Failed to embed %s (%s): status=%s",
                path.name,
                file_obj.id,
                vs_file.status
            )

        _save_state(state_path, state)

    logger.info(
        (
            "Vector Store sync complete (%s): candidates=%d, "
            "embedded=%d, skipped=%d, failed=%d, total_chunks=%d"
        ),
        store.id,
        len(paths),
        embedded_files,
        skipped_files,
        failed_files,
        total_chunks,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sync changed Markdown files to OpenAI Vector Store."
    )
    parser.add_argument("--input-dir", default=DEFAULT_INPUT_DIR)
    parser.add_argument("--store-name", default=DEFAULT_STORE_NAME)
    parser.add_argument(
        "--vector-store-id",
        default=os.getenv("OPENAI_VECTOR_STORE_ID")
    )
    parser.add_argument("--state-file", default=DEFAULT_STATE_FILE)
    parser.add_argument(
        "--files",
        nargs="*",
        default=None,
        help="Specific .md paths to sync."
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Include all .md files in input-dir (still skips unchanged)."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-upload even if updated_at matches state."
    )
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    setup_logging(logging.DEBUG if args.debug else logging.INFO)

    if args.files:
        candidates = args.files
    elif args.all:
        candidates = [str(p) for p in
                      sorted(Path(args.input_dir).glob("*.md"))]
    else:
        state = _load_state(args.state_file)
        candidates = [
            str(p)
            for p in sorted(Path(args.input_dir).glob("*.md"))
            if (
                (aid := _parse_frontmatter(p)[0]) is None
                or state.get(
                    "articles",
                    {}
                ).get(aid, {}).get("updated_at") != _parse_frontmatter(p)[1]
            )
        ]

    sync_paths_to_vector_store(
        file_paths=candidates,
        vector_store_id=args.vector_store_id,
        store_name=args.store_name,
        state_path=args.state_file,
        force_all=args.force,
    )


if __name__ == "__main__":
    main()
