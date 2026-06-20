"""LangGraph checkpoint resources."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CheckpointerResource:
    """Checkpoint saver plus the cleanup callback for owned resources."""

    checkpointer: Any | None
    close: Any


def build_langgraph_checkpointer_resource(
    *,
    postgres_dsn: str | None,
    postgres_pool_min_size: int = 1,
    postgres_pool_max_size: int = 5,
) -> CheckpointerResource:
    """Create a LangGraph checkpointer and its lifecycle cleanup hook."""

    if postgres_dsn:
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            from psycopg_pool import ConnectionPool
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "Install langgraph-checkpoint-postgres to use POSTGRES_DSN."
            ) from exc
        pool = ConnectionPool(
            postgres_dsn,
            min_size=postgres_pool_min_size,
            max_size=postgres_pool_max_size,
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "row_factory": dict_row,
            },
            open=True,
            name="bindex-langgraph-checkpoints",
        )
        checkpointer = PostgresSaver(pool)
        checkpointer.setup()
        return CheckpointerResource(checkpointer=checkpointer, close=pool.close)

    try:
        from langgraph.checkpoint.memory import InMemorySaver
    except ImportError:
        return CheckpointerResource(checkpointer=None, close=lambda: None)
    return CheckpointerResource(checkpointer=InMemorySaver(), close=lambda: None)
