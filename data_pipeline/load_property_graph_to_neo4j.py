#!/usr/bin/env python3
"""Load generated Property Graph CSVs into Neo4j Aura.

Document metadata is loaded as node properties, including optional lifecycle,
source system, encryption method, tags, and metadata_extra fields.

Usage:
    python3 -m data_pipeline.load_property_graph_to_neo4j --dry-run
    python3 -m data_pipeline.load_property_graph_to_neo4j
    python3 -m data_pipeline.load_property_graph_to_neo4j --reset

Required .env variables:
    NEO4J_URI
    NEO4J_USERNAME
    NEO4J_PASSWORD
    NEO4J_DATABASE
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = ROOT_DIR / "data" / "output"
BATCH_SIZE = 500
RUNTIME_NODE_LABELS = ["OrgUnit", "AccessRequest", "SecurityAlert"]


@dataclass(frozen=True)
class NodeSpec:
    file_name: str
    label: str
    key: str


@dataclass(frozen=True)
class EdgeSpec:
    file_name: str
    rel_type: str
    start_label: str
    start_key: str
    start_field: str
    end_label: str
    end_key: str
    end_field: str
    rel_key: str | None = None


NODE_SPECS = [
    NodeSpec("nodes_documents.csv", "Document", "doc_id"),
    NodeSpec("nodes_persons.csv", "Person", "person_id"),
    NodeSpec("nodes_topics.csv", "Topic", "topic_id"),
    NodeSpec("nodes_domains.csv", "Domain", "domain_id"),
    NodeSpec("nodes_departments.csv", "Department", "dept_id"),
    NodeSpec("nodes_reviews.csv", "Review", "review_id"),
    NodeSpec("nodes_review_summaries.csv", "ReviewSummary", "summary_id"),
    NodeSpec("nodes_review_topics.csv", "ReviewTopic", "review_topic_id"),
    NodeSpec("nodes_embeddings.csv", "Embedding", "embedding_id"),
    NodeSpec("nodes_collections.csv", "Collection", "collection_id"),
    NodeSpec("nodes_embeddings_vectors.csv", "EmbeddingVector", "embedding_id"),
]

EDGE_SPECS = [
    EdgeSpec("edges_owned_by.csv", "OWNED_BY", "Document", "doc_id", "doc_id", "Person", "person_id", "person_id"),
    EdgeSpec("edges_authored_by.csv", "AUTHORED_BY", "Document", "doc_id", "doc_id", "Person", "person_id", "person_id"),
    EdgeSpec("edges_has_access.csv", "HAS_ACCESS", "Person", "person_id", "person_id", "Document", "doc_id", "doc_id"),
    EdgeSpec("edges_access_overrides.csv", "ACCESS_OVERRIDE", "Person", "person_id", "person_id", "Document", "doc_id", "doc_id", "override_id"),
    EdgeSpec("edges_review_written_by.csv", "WROTE_REVIEW", "Person", "person_id", "person_id", "Review", "review_id", "review_id"),
    EdgeSpec("edges_reviewed_document.csv", "REVIEWS", "Review", "review_id", "review_id", "Document", "doc_id", "doc_id"),
    EdgeSpec("edges_review_votes.csv", "VOTED_ON", "Person", "person_id", "voter_person_id", "Review", "review_id", "review_id", "vote_id"),
    EdgeSpec("edges_review_summary_document.csv", "SUMMARIZES_REVIEWS", "ReviewSummary", "summary_id", "summary_id", "Document", "doc_id", "doc_id"),
    EdgeSpec("edges_review_mentions_topic.csv", "MENTIONS_REVIEW_TOPIC", "Review", "review_id", "review_id", "ReviewTopic", "review_topic_id", "review_topic_id"),
    EdgeSpec("edges_document_embeddings.csv", "HAS_EMBEDDING", "Document", "doc_id", "doc_id", "Embedding", "embedding_id", "embedding_id"),
    EdgeSpec("edges_embedding_vectors.csv", "HAS_VECTOR", "Embedding", "embedding_id", "embedding_id", "EmbeddingVector", "embedding_id", "embedding_id"),
    EdgeSpec("edges_has_topic.csv", "HAS_TOPIC", "Document", "doc_id", "doc_id", "Topic", "topic_id", "topic_id"),
    EdgeSpec("edges_belongs_to_domain.csv", "BELONGS_TO_DOMAIN", "Document", "doc_id", "doc_id", "Domain", "domain_id", "domain_id"),
    EdgeSpec("edges_belongs_to_dept.csv", "BELONGS_TO_DEPT", "Document", "doc_id", "doc_id", "Department", "dept_id", "dept_id"),
    EdgeSpec("edges_in_collection.csv", "IN_COLLECTION", "Document", "doc_id", "doc_id", "Collection", "collection_id", "collection_id"),
    EdgeSpec("edges_references.csv", "REFERENCES", "Document", "doc_id", "from_doc_id", "Document", "doc_id", "to_doc_id"),
    EdgeSpec("edges_previous_version.csv", "PREVIOUS_VERSION", "Document", "doc_id", "new_doc_id", "Document", "doc_id", "old_doc_id"),
    EdgeSpec("edges_accessible_by_org.csv", "ORG_ACCESS_POLICY", "Document", "doc_id", "doc_id", "OrgUnit", "org_id", "org_id"),
]

INT_FIELDS = {
    "file_size_bytes",
    "view_count",
    "retention_days_remaining",
    "image_count",
    "word_count",
    "priority_score",
    "review_count",
    "vector_dims",
}

FLOAT_FIELDS = {
    "title_content_match_score",
    "avg_rating",
    "rating",
}

BOOL_FIELDS = {
    "marked_for_deletion",
    "has_pii",
    "is_scanned",
    "legal_hold",
    "is_externally_visible",
    "review_required",
    "active",
}

LIST_FIELDS = {
    "tags",
}


def load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        return
    load_dotenv(env_path)


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Missing CSV file: {path}")
    with path.open(newline="", encoding="utf-8") as csv_file:
        return [normalize_row(row) for row in csv.DictReader(csv_file)]


def normalize_row(row: dict[str, str]) -> dict[str, Any]:
    return {key: normalize_value(key, value) for key, value in row.items()}


def normalize_value(key: str, value: str) -> Any:
    value = value.strip() if isinstance(value, str) else value
    if value == "":
        return None
    if key in BOOL_FIELDS:
        return str(value).lower() in {"true", "1", "yes", "y"}
    if key in LIST_FIELDS:
        try:
            parsed = json.loads(str(value))
        except json.JSONDecodeError:
            return [item.strip() for item in str(value).split("|") if item.strip()]
        if isinstance(parsed, list):
            return parsed
        return value
    if key in INT_FIELDS:
        try:
            return int(str(value))
        except ValueError:
            return value
    if key in FLOAT_FIELDS:
        try:
            return float(str(value))
        except ValueError:
            return value
    return value


def clean_props(row: dict[str, Any], excluded_keys: set[str]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if key not in excluded_keys and value is not None}


def chunks(rows: list[dict[str, Any]], batch_size: int) -> list[list[dict[str, Any]]]:
    return [rows[index : index + batch_size] for index in range(0, len(rows), batch_size)]


def constraint_cypher(spec: NodeSpec) -> str:
    name = f"{spec.label.lower()}_{spec.key}_unique"
    return f"CREATE CONSTRAINT {name} IF NOT EXISTS FOR (n:{spec.label}) REQUIRE n.{spec.key} IS UNIQUE"


def node_upsert_cypher(spec: NodeSpec) -> str:
    return f"""
UNWIND $rows AS row
MERGE (n:{spec.label} {{{spec.key}: row.{spec.key}}})
SET n += row.props
""".strip()


def edge_upsert_cypher(spec: EdgeSpec) -> str:
    rel_merge = f"[r:{spec.rel_type}]"
    if spec.rel_key:
        rel_merge = f"[r:{spec.rel_type} {{{spec.rel_key}: row.{spec.rel_key}}}]"
    return f"""
UNWIND $rows AS row
MATCH (start:{spec.start_label} {{{spec.start_key}: row.{spec.start_field}}})
MATCH (end:{spec.end_label} {{{spec.end_key}: row.{spec.end_field}}})
MERGE (start)-{rel_merge}->(end)
SET r += row.props
""".strip()


def org_units_from_access_policies(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for row in rows:
        org_id = row.get("org_id")
        if org_id:
            seen[str(org_id)] = {"org_id": org_id, "org_level": row.get("org_level")}
    return list(seen.values())


def build_import_plan(output_dir: Path) -> tuple[list[tuple[NodeSpec, list[dict[str, Any]]]], list[tuple[EdgeSpec, list[dict[str, Any]]]], list[dict[str, Any]]]:
    node_plan = [(spec, read_csv_rows(output_dir / spec.file_name)) for spec in NODE_SPECS]
    edge_plan = [(spec, read_csv_rows(output_dir / spec.file_name)) for spec in EDGE_SPECS]
    org_policy_rows = next(rows for spec, rows in edge_plan if spec.file_name == "edges_accessible_by_org.csv")
    return node_plan, edge_plan, org_units_from_access_policies(org_policy_rows)


def get_neo4j_driver():
    try:
        from neo4j import GraphDatabase
    except ImportError as exc:
        raise RuntimeError("Falta instalar 'neo4j'. Ejecuta: python -m pip install -r requirements.txt") from exc

    uri = require_env("NEO4J_URI")
    username = require_env("NEO4J_USERNAME")
    password = require_env("NEO4J_PASSWORD")
    return GraphDatabase.driver(uri, auth=(username, password))


def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Falta variable de entorno requerida: {name}")
    return value


def execute_write_batches(session: Any, cypher: str, rows: list[dict[str, Any]], batch_size: int) -> int:
    total = 0
    for batch in chunks(rows, batch_size):
        session.execute_write(lambda tx, b: tx.run(cypher, rows=b).consume(), batch)
        total += len(batch)
    return total


def load_to_neo4j(output_dir: Path, batch_size: int, reset: bool = False) -> None:
    node_plan, edge_plan, org_units = build_import_plan(output_dir)
    database = os.getenv("NEO4J_DATABASE") or None
    driver = get_neo4j_driver()
    with driver:
        with driver.session(database=database) as session:
            if reset:
                reset_known_graph(session)

            for spec, _rows in node_plan:
                session.execute_write(lambda tx, q: tx.run(q).consume(), constraint_cypher(spec))
            session.execute_write(
                lambda tx: tx.run(
                    "CREATE CONSTRAINT orgunit_org_id_unique IF NOT EXISTS FOR (n:OrgUnit) REQUIRE n.org_id IS UNIQUE"
                ).consume()
            )

            for spec, rows in node_plan:
                prepared_rows = [
                    {**row, "props": clean_props(row, {spec.key})}
                    for row in rows
                    if row.get(spec.key) is not None
                ]
                count = execute_write_batches(session, node_upsert_cypher(spec), prepared_rows, batch_size)
                print(f"  nodes {spec.label}: {count}")

            org_rows = [
                {**row, "props": clean_props(row, {"org_id"})}
                for row in org_units
                if row.get("org_id") is not None
            ]
            count = execute_write_batches(
                session,
                "UNWIND $rows AS row MERGE (n:OrgUnit {org_id: row.org_id}) SET n += row.props",
                org_rows,
                batch_size,
            )
            print(f"  nodes OrgUnit: {count}")

            for spec, rows in edge_plan:
                excluded = {spec.start_field, spec.end_field}
                if spec.rel_key:
                    excluded.add(spec.rel_key)
                prepared_rows = [
                    {**row, "props": clean_props(row, excluded)}
                    for row in rows
                    if row.get(spec.start_field) is not None and row.get(spec.end_field) is not None
                ]
                count = execute_write_batches(session, edge_upsert_cypher(spec), prepared_rows, batch_size)
                print(f"  rels {spec.rel_type}: {count}")


def reset_known_graph(session: Any) -> None:
    labels = [spec.label for spec in NODE_SPECS] + RUNTIME_NODE_LABELS
    session.execute_write(
        lambda tx, known_labels: tx.run(
            "MATCH (n) WHERE any(label IN labels(n) WHERE label IN $labels) DETACH DELETE n",
            labels=known_labels,
        ).consume(),
        labels,
    )


def print_dry_run(output_dir: Path) -> None:
    node_plan, edge_plan, org_units = build_import_plan(output_dir)
    print("Neo4j import plan")
    print("Nodes:")
    for spec, rows in node_plan:
        print(f"  {spec.label:<16} {spec.file_name:<35} {len(rows)} rows")
    print(f"  {'OrgUnit':<16} {'derived from edges_accessible_by_org.csv':<35} {len(org_units)} rows")
    print("Relationships:")
    for spec, rows in edge_plan:
        print(f"  {spec.rel_type:<22} {spec.file_name:<35} {len(rows)} rows")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Load Bindex Property Graph CSVs into Neo4j Aura.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--dry-run", action="store_true", help="Print import plan without connecting to Neo4j.")
    parser.add_argument("--reset", action="store_true", help="Delete known Bindex labels before loading.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    load_env_file(ROOT_DIR / ".env")
    if args.dry_run:
        print_dry_run(args.output_dir)
        return 0
    load_to_neo4j(args.output_dir, args.batch_size, reset=args.reset)
    return 0


if __name__ == "__main__":
    sys.exit(main())
