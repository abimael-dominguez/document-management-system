#!/usr/bin/env python3
"""Run diagnostic Cypher queries against the loaded Bindex graph.

Usage:
    python3 tooling/query_neo4j_diagnostics.py
    python3 tooling/query_neo4j_diagnostics.py --json tmp/neo4j_diagnostics.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from textwrap import dedent
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.load_property_graph_to_neo4j import get_neo4j_driver, load_env_file


DEFAULT_JSON_PATH = ROOT_DIR / "tmp" / "neo4j_diagnostics.json"


@dataclass(frozen=True)
class DiagnosticQuery:
    name: str
    cypher: str
    limit: int | None = None


QUERIES = [
    DiagnosticQuery(
        "node_counts",
        """
        MATCH (n)
        RETURN labels(n) AS labels, count(*) AS total
        ORDER BY total DESC, labels
        """,
    ),
    DiagnosticQuery(
        "relationship_counts",
        """
        MATCH ()-[r]->()
        RETURN type(r) AS relationship, count(*) AS total
        ORDER BY total DESC, relationship
        """,
    ),
    DiagnosticQuery(
        "documents_metadata",
        """
        MATCH (d:Document)
        OPTIONAL MATCH (d)-[:BELONGS_TO_DOMAIN]->(domain:Domain)
        OPTIONAL MATCH (d)-[:BELONGS_TO_DEPT]->(dept:Department)
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               domain.domain_name AS domain,
               dept.dept_name AS department,
               d.sensitivity_level AS sensitivity,
               d.compliance_policy AS compliance,
               d.lifecycle_status AS lifecycle_status,
               d.source_system AS source_system,
               d.encryption_method AS encryption_method,
               d.tags AS tags,
               d.has_pii AS has_pii,
               d.title_content_match_score AS title_match
        ORDER BY d.doc_id
        """,
        limit=25,
    ),
    DiagnosticQuery(
        "documents_by_lifecycle_status",
        """
        MATCH (d:Document)
        RETURN coalesce(d.lifecycle_status, "UNKNOWN") AS lifecycle_status,
               count(*) AS documents
        ORDER BY documents DESC, lifecycle_status
        """,
    ),
    DiagnosticQuery(
        "documents_by_source_system",
        """
        MATCH (d:Document)
        RETURN coalesce(d.source_system, "UNKNOWN") AS source_system,
               count(*) AS documents
        ORDER BY documents DESC, source_system
        """,
    ),
    DiagnosticQuery(
        "documents_by_encryption_method",
        """
        MATCH (d:Document)
        RETURN coalesce(d.encryption_method, "UNKNOWN") AS encryption_method,
               count(*) AS documents
        ORDER BY documents DESC, encryption_method
        """,
    ),
    DiagnosticQuery(
        "documents_by_tag",
        """
        MATCH (d:Document)
        UNWIND coalesce(d.tags, []) AS tag
        RETURN tag,
               count(*) AS documents
        ORDER BY documents DESC, tag
        """,
    ),
    DiagnosticQuery(
        "top_topics",
        """
        MATCH (d:Document)-[:HAS_TOPIC]->(t:Topic)
        RETURN t.topic_id AS topic_id,
               t.topic_name AS topic_name,
               t.topic_slug AS topic_slug,
               count(d) AS documents
        ORDER BY documents DESC, topic_name
        LIMIT 20
        """,
    ),
    DiagnosticQuery(
        "similar_documents_by_topics",
        """
        MATCH (d1:Document)-[:HAS_TOPIC]->(t:Topic)<-[:HAS_TOPIC]-(d2:Document)
        WHERE d1.doc_id < d2.doc_id
        RETURN d1.doc_id AS doc_a,
               d1.title AS title_a,
               d2.doc_id AS doc_b,
               d2.title AS title_b,
               count(t) AS shared_topics,
               collect(t.topic_name) AS topics
        ORDER BY shared_topics DESC, doc_a, doc_b
        LIMIT 15
        """,
    ),
    DiagnosticQuery(
        "org_access_policies",
        """
        MATCH (d:Document)-[policy:ORG_ACCESS_POLICY]->(org:OrgUnit)
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               org.org_id AS org_id,
               policy.org_level AS org_level,
               policy.policy AS policy
        ORDER BY d.doc_id
        """,
    ),
    DiagnosticQuery(
        "access_overrides",
        """
        MATCH (p:Person)-[override:ACCESS_OVERRIDE]->(d:Document)
        RETURN p.person_id AS person_id,
               p.name AS person_name,
               d.doc_id AS doc_id,
               d.title AS title,
               override.override_type AS override_type,
               override.access_level AS access_level,
               override.valid_from AS valid_from,
               override.valid_until AS valid_until,
               override.active AS active,
               override.reason AS reason
        ORDER BY d.doc_id
        """,
    ),
    DiagnosticQuery(
        "p007_access_case",
        """
        MATCH (p:Person {person_id: "P007"})
        OPTIONAL MATCH (p)-[access:HAS_ACCESS]->(d:Document)
        OPTIONAL MATCH (d)-[policy:ORG_ACCESS_POLICY]->(org:OrgUnit)
        OPTIONAL MATCH (p)-[override:ACCESS_OVERRIDE]->(d)
        RETURN p.person_id AS person_id,
               p.organization_unit AS organization_unit,
               d.doc_id AS doc_id,
               d.title AS title,
               access.access_level AS individual_access,
               org.org_id AS org_id,
               policy.policy AS org_policy,
               override.override_type AS override_type,
               override.access_level AS override_access,
               override.active AS override_active
        ORDER BY d.doc_id
        """,
        limit=25,
    ),
    DiagnosticQuery(
        "effective_access_decisions",
        """
        MATCH (p:Person {person_id: "P007"})
        MATCH (d:Document)
        OPTIONAL MATCH (p)-[access:HAS_ACCESS]->(d)
        OPTIONAL MATCH (p)-[override:ACCESS_OVERRIDE]->(d)
        WITH p, d, access, [item IN collect(override) WHERE item.active = true][0] AS active_override
        OPTIONAL MATCH (d)-[policy:ORG_ACCESS_POLICY]->(org:OrgUnit)
        WHERE org.org_id IN [p.organization_area, p.organization_unit, p.organization_subunit]
        WITH p,
             d,
             access,
             active_override,
             collect(policy.policy) AS org_policies
        WITH p,
             d,
             access,
             active_override,
             CASE
               WHEN "DENY" IN org_policies THEN "DENY"
               WHEN "ALLOW" IN org_policies THEN "ALLOW"
               ELSE null
             END AS org_policy
        RETURN p.person_id AS person_id,
               d.doc_id AS doc_id,
               d.title AS title,
               access.access_level AS individual_access,
               org_policy AS org_policy,
               active_override.override_type AS override_type,
               CASE
                 WHEN active_override IS NOT NULL THEN "ALLOWED_BY_OVERRIDE"
                 WHEN org_policy = "DENY" THEN "DENIED_BY_ORG_POLICY"
                 WHEN access IS NOT NULL THEN "ALLOWED_BY_DIRECT_ACCESS"
                 ELSE "NO_ACCESS"
               END AS effective_decision,
               CASE
                 WHEN active_override IS NOT NULL THEN "Active override allows access despite organizational policy."
                 WHEN org_policy = "DENY" THEN "Organizational DENY blocks normal individual access."
                 WHEN access IS NOT NULL THEN "Direct person access grants access."
                 ELSE "No direct access, active override, or applicable organizational allow policy."
               END AS decision_reason
        ORDER BY d.doc_id
        """,
        limit=25,
    ),
]


def run_query(session: Any, query: DiagnosticQuery) -> list[dict[str, Any]]:
    result = session.run(query.cypher)
    rows = [record.data() for record in result]
    if query.limit is not None:
        return rows[: query.limit]
    return rows


def to_jsonable(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: to_jsonable(item) for key, item in value.items()}
    return str(value)


def print_table(name: str, rows: list[dict[str, Any]], max_width: int = 90) -> None:
    print(f"\n## {name}")
    if not rows:
        print("(no rows)")
        return

    columns = list(rows[0].keys())
    widths = {
        column: min(
            max(len(column), *(len(format_cell(row.get(column))) for row in rows)),
            max_width,
        )
        for column in columns
    }
    print(" | ".join(column.ljust(widths[column]) for column in columns))
    print("-+-".join("-" * widths[column] for column in columns))
    for row in rows:
        print(" | ".join(format_cell(row.get(column), widths[column]).ljust(widths[column]) for column in columns))


def format_cell(value: Any, width: int | None = None) -> str:
    if isinstance(value, list):
        text = ", ".join(str(item) for item in value)
    else:
        text = "" if value is None else str(value)
    if width is not None and len(text) > width:
        return text[: max(0, width - 3)] + "..."
    return text


def clean_cypher(cypher: str) -> str:
    return "\n".join(line.rstrip() for line in dedent(cypher).strip().splitlines())


def write_diagnostics_json(json_path: Path, diagnostics: dict[str, dict[str, Any]]) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(diagnostics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_diagnostics(json_path: Path | None = DEFAULT_JSON_PATH) -> dict[str, dict[str, Any]]:
    load_env_file(ROOT_DIR / ".env")
    database = os.getenv("NEO4J_DATABASE") or None
    diagnostics: dict[str, dict[str, Any]] = {}
    driver = get_neo4j_driver()
    with driver:
        with driver.session(database=database) as session:
            for query in QUERIES:
                rows = run_query(session, query)
                jsonable_rows = [{key: to_jsonable(value) for key, value in row.items()} for row in rows]
                diagnostics[query.name] = {
                    "query": clean_cypher(query.cypher),
                    "result": jsonable_rows,
                }
                print_table(query.name, jsonable_rows)

    if json_path is not None:
        write_diagnostics_json(json_path, diagnostics)
        print(f"\nSaved JSON: {json_path.relative_to(ROOT_DIR) if json_path.is_absolute() else json_path}")
    return diagnostics


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Bindex Neo4j diagnostic queries.")
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON_PATH, help="Output JSON path.")
    parser.add_argument("--no-json", action="store_true", help="Do not write JSON output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    run_diagnostics(json_path=None if args.no_json else args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
