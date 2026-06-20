#!/usr/bin/env python3
"""Synchronize Search Level 2 document embeddings into the graph vector store.

The CLI is intentionally thin: it wires infrastructure adapters and delegates
the workflow to `SyncSearchLevel2EmbeddingsUseCase`, so Search Level 2 can later
swap Neo4j for another vector-capable store without rewriting application logic.

Usage:
    python3 tooling/sync_document_embeddings.py --dry-run
    python3 tooling/sync_document_embeddings.py --limit 20
    python3 tooling/sync_document_embeddings.py --force --model text-embedding-3-large --dimensions 1024
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.application.dtos.search_level2_embedding_sync_dto import (
    SearchLevel2EmbeddingSyncRequestDto,
)
from src.application.use_cases.sync_search_level2_embeddings_use_case import (
    SyncSearchLevel2EmbeddingsUseCase,
)
from src.infrastructure.adapters.search_level2.neo4j_search_level2_repository import Neo4jSearchLevel2Repository
from src.infrastructure.adapters.search_level2_unavailable_embedding_provider import (
    SearchLevel2UnavailableEmbeddingProvider,
)
from src.infrastructure.config.settings import Settings
from src.infrastructure.llm_providers.openai_embedding_provider import OpenAIEmbeddingProvider


DEFAULT_OUTPUT_PATH = ROOT_DIR / "tmp" / "search_level2_embedding_sync.json"


def build_arg_parser() -> argparse.ArgumentParser:
    """Return command line options for Search Level 2 embedding synchronization."""

    parser = argparse.ArgumentParser(description="Synchronize Search Level 2 document embeddings.")
    parser.add_argument("--dry-run", action="store_true", help="List stale embedding sources without calling OpenAI.")
    parser.add_argument("--limit", type=int, default=50, help="Maximum embedding sources to inspect.")
    parser.add_argument("--force", action="store_true", help="Regenerate vectors even when existing vectors look current.")
    parser.add_argument("--model", default=None, help="Embedding model. Defaults to OPENAI_EMBEDDING_MODEL.")
    parser.add_argument("--dimensions", type=int, default=None, help="Embedding vector dimensions.")
    parser.add_argument(
        "--content-type",
        action="append",
        choices=["abstract", "reviews_summary"],
        dest="content_types",
        help="Embedding content type to sync. May be repeated.",
    )
    parser.add_argument("--embedding-version", default="v1", help="Version label stored with generated vectors.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH, help="JSON summary output path.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run Search Level 2 embedding synchronization from local environment settings."""

    args = build_arg_parser().parse_args(argv)
    settings = Settings()
    model = args.model or settings.openai_embedding_model
    dimensions = args.dimensions or settings.openai_embedding_dimensions
    content_types = args.content_types or ["abstract", "reviews_summary"]

    try:
        from neo4j import GraphDatabase
    except ImportError as exc:
        print("Install neo4j to synchronize Search Level 2 embeddings.", file=sys.stderr)
        raise SystemExit(1) from exc

    if args.dry_run or not settings.openai_api_key:
        embedding_provider = SearchLevel2UnavailableEmbeddingProvider()
    else:
        embedding_provider = OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )

    if not args.dry_run and not settings.openai_api_key:
        print("OPENAI_API_KEY is required unless --dry-run is used.", file=sys.stderr)
        return 1

    driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_username, settings.neo4j_password),
    )
    try:
        repository = Neo4jSearchLevel2Repository(driver=driver, database=settings.neo4j_database)
        use_case = SyncSearchLevel2EmbeddingsUseCase(
            embedding_provider=embedding_provider,
            embedding_repository=repository,
        )
        result = use_case.run(
            request=SearchLevel2EmbeddingSyncRequestDto(
                model=model,
                dimensions=dimensions,
                content_types=content_types,
                limit=args.limit,
                force=args.force,
                dry_run=args.dry_run,
                embedding_version=args.embedding_version,
            )
        )
    finally:
        driver.close()

    payload = result.model_dump()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"Saved JSON: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
