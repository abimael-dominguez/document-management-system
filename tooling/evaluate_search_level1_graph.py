#!/usr/bin/env python3
"""Evaluate Search Level 1 graph-search questions against Neo4j.

The script runs a curated set of controlled Cypher queries that act as
"golden queries" for the Search Level 1 backend and future text-to-Cypher work.
Each result includes the original question, the generated/debug Cypher with a
Neo4j Browser-style comment, rows returned, and a lightweight evaluation.

Usage:
    python3 tooling/evaluate_search_level1_graph.py
    python3 tooling/evaluate_search_level1_graph.py --json tmp/search_level1_graph_evaluation.json
    python3 tooling/evaluate_search_level1_graph.py --category seguridad --no-markdown
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from textwrap import dedent
from time import perf_counter
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data_pipeline.load_property_graph_to_neo4j import get_neo4j_driver, load_env_file
from tooling.query_neo4j_diagnostics import format_cell, to_jsonable


DEFAULT_JSON_PATH = ROOT_DIR / "tmp" / "search_level1_graph_evaluation.json"
DEFAULT_MARKDOWN_PATH = ROOT_DIR / "tmp" / "search_level1_graph_evaluation.md"


@dataclass(frozen=True)
class EvaluationQuery:
    """One Search Level 1 evaluation question and its controlled Cypher query."""

    name: str
    category: str
    question: str
    cypher: str
    min_rows: int = 1
    notes: str | None = None


QUERIES = [
    EvaluationQuery(
        name="documents_by_domain",
        category="generales",
        question="¿Cuántos documentos hay por dominio de negocio?",
        cypher="""
        MATCH (domain:Domain)<-[:BELONGS_TO_DOMAIN]-(d:Document)
        RETURN domain.domain_id AS domain_id,
               domain.domain_name AS domain_name,
               count(d) AS document_count
        ORDER BY document_count DESC, domain_name
        """,
    ),
    EvaluationQuery(
        name="top_topics",
        category="generales",
        question="¿Cuáles son los temas más frecuentes y cuántos documentos tiene cada uno?",
        cypher="""
        MATCH (d:Document)-[:HAS_TOPIC]->(t:Topic)
        RETURN t.topic_id AS topic_id,
               t.topic_name AS topic_name,
               t.topic_slug AS topic_slug,
               count(d) AS document_count
        ORDER BY document_count DESC, topic_name
        """,
    ),
    EvaluationQuery(
        name="debit_card_and_fees",
        category="generales",
        question="Muéstrame documentos relacionados con tarjeta de débito y comisiones.",
        cypher="""
        MATCH (d:Document)-[:HAS_TOPIC]->(topic:Topic)
        WHERE topic.topic_id IN ["TOP_TARJETA_DEBITO", "TOP_COMISIONES"]
        WITH d, collect(DISTINCT topic.topic_id) AS matched_topic_ids,
             collect(DISTINCT topic.topic_name) AS matched_topics
        WHERE all(topic_id IN ["TOP_TARJETA_DEBITO", "TOP_COMISIONES"] WHERE topic_id IN matched_topic_ids)
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.file_name AS file_name,
               d.sensitivity_level AS sensitivity_level,
               matched_topics AS matched_topics
        ORDER BY d.title
        """,
    ),
    EvaluationQuery(
        name="cuentas_tdd_internal",
        category="generales",
        question="¿Qué documentos pertenecen al dominio Cuentas y TDD y tienen sensibilidad Internal?",
        cypher="""
        MATCH (d:Document)-[:BELONGS_TO_DOMAIN]->(domain:Domain {domain_id: "DOM_CUENTAS_TDD"})
        WHERE d.sensitivity_level = "Internal"
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.file_name AS file_name,
               d.sensitivity_level AS sensitivity_level,
               domain.domain_name AS domain_name
        ORDER BY d.doc_id
        """,
    ),
    EvaluationQuery(
        name="pii_lfpdppp",
        category="generales",
        question="¿Qué documentos tienen datos personales y política LFPDPPP-MX?",
        cypher="""
        MATCH (d:Document)
        WHERE d.has_pii = true
          AND d.compliance_policy = "LFPDPPP-MX"
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.has_pii AS has_pii,
               d.compliance_policy AS compliance_policy,
               d.sensitivity_level AS sensitivity_level
        ORDER BY d.doc_id
        """,
    ),
    EvaluationQuery(
        name="public_deposit_accounts",
        category="generales",
        question="¿Qué documentos públicos están relacionados con cuentas de depósito?",
        cypher="""
        MATCH (d:Document)-[:HAS_TOPIC]->(topic:Topic {topic_id: "TOP_CUENTA_DEPOSITO"})
        WHERE d.sensitivity_level = "Public"
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.file_name AS file_name,
               d.file_type AS file_type,
               d.created_at AS created_at,
               d.last_modified_at AS last_modified_at
        ORDER BY d.doc_id
        """,
    ),
    EvaluationQuery(
        name="peer_product_domains",
        category="generales",
        question="¿Cuántos documentos hay en los dominios pares Cuentas, Crédito Automotriz y Tarjetas TdC?",
        cypher="""
        MATCH (domain:Domain)<-[:BELONGS_TO_DOMAIN]-(d:Document)
        WHERE domain.domain_id IN ["DOM_CUENTAS_TDD", "DOM_CREDITO_AUTO", "DOM_TARJETAS_TDC"]
        RETURN domain.domain_id AS domain_id,
               domain.domain_name AS domain_name,
               count(d) AS document_count,
               collect(d.file_type) AS file_types
        ORDER BY domain_name
        """,
        min_rows=0,
        notes="Este caso muestra los dominios pares cuando source_dummy_sample_v2.json ya fue cargado.",
    ),
    EvaluationQuery(
        name="credit_cards_pci",
        category="generales",
        question="¿Qué documentos de Tarjetas TdC están clasificados con cumplimiento PCI-DSS?",
        cypher="""
        MATCH (d:Document)-[:BELONGS_TO_DOMAIN]->(domain:Domain {domain_id: "DOM_TARJETAS_TDC"})
        WHERE d.compliance_policy = "PCI-DSS"
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.sensitivity_level AS sensitivity_level,
               d.compliance_policy AS compliance_policy
        ORDER BY d.sensitivity_level DESC, d.doc_id
        """,
        min_rows=0,
        notes="Requiere el dataset v2 con documentos TXT de Tarjetas de Crédito.",
    ),
    EvaluationQuery(
        name="auto_credit_insurance_down_payment",
        category="generales",
        question="¿Qué documentos de Crédito Automotriz hablan de enganche y seguros?",
        cypher="""
        MATCH (d:Document)-[:BELONGS_TO_DOMAIN]->(domain:Domain {domain_id: "DOM_CREDITO_AUTO"})
        MATCH (d)-[:HAS_TOPIC]->(topic:Topic)
        WHERE topic.topic_id IN ["TOP_ENGANCHE", "TOP_SEGURO_AUTO"]
        WITH d, collect(DISTINCT topic.topic_id) AS topic_ids,
             collect(DISTINCT topic.topic_name) AS topics
        WHERE all(topic_id IN ["TOP_ENGANCHE", "TOP_SEGURO_AUTO"] WHERE topic_id IN topic_ids)
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.sensitivity_level AS sensitivity_level,
               topics AS topics
        ORDER BY d.title
        """,
        min_rows=0,
        notes="Requiere el dataset v2 con documentos TXT de Crédito Automotriz.",
    ),
    EvaluationQuery(
        name="similar_to_cuenta_digital",
        category="graphrag_documental",
        question="Encuentra documentos similares a TCR_Cuenta_Digital_20230523_v1 usando temas compartidos.",
        cypher="""
        MATCH (seed:Document {title: "TCR_Cuenta_Digital_20230523_v1"})-[:HAS_TOPIC]->(topic:Topic)<-[:HAS_TOPIC]-(other:Document)
        WHERE other <> seed
        RETURN other.doc_id AS doc_id,
               other.title AS title,
               count(DISTINCT topic) AS shared_topic_count,
               collect(DISTINCT topic.topic_name) AS shared_topics
        ORDER BY shared_topic_count DESC, title
        LIMIT 10
        """,
    ),
    EvaluationQuery(
        name="shared_topics_with_contigo",
        category="graphrag_documental",
        question="¿Qué documentos comparten temas con TCR_Contigo_20230523_v1?",
        cypher="""
        MATCH (seed:Document {title: "TCR_Contigo_20230523_v1"})-[:HAS_TOPIC]->(topic:Topic)<-[:HAS_TOPIC]-(other:Document)
        WHERE other <> seed
        RETURN other.doc_id AS doc_id,
               other.title AS title,
               count(DISTINCT topic) AS shared_topic_count,
               collect(DISTINCT topic.topic_name) AS shared_topics
        ORDER BY shared_topic_count DESC, title
        LIMIT 10
        """,
    ),
    EvaluationQuery(
        name="cross_domain_recommendation_topics",
        category="graphrag_documental",
        question="¿Qué documentos fuera de Tarjetas TdC comparten topics con el top de tarjetas?",
        cypher="""
        MATCH (seed:Document)-[:BELONGS_TO_DOMAIN]->(:Domain {domain_id: "DOM_TARJETAS_TDC"})
        WITH collect(seed.doc_id)[0..3] AS seedDocIds
        MATCH (seed:Document)-[:HAS_TOPIC]->(seedTopic:Topic)
        WHERE seed.doc_id IN seedDocIds
        WITH seedDocIds, collect(DISTINCT seedTopic.topic_id) AS seedTopicIds
        MATCH (candidate:Document)-[:HAS_TOPIC]->(topic:Topic)
        WHERE NOT candidate.doc_id IN seedDocIds
        WITH candidate, seedTopicIds,
             collect(DISTINCT topic.topic_id) AS candidateTopicIds,
             collect(DISTINCT topic.topic_name) AS candidateTopics
        WITH candidate, candidateTopics,
             [topic_id IN candidateTopicIds WHERE topic_id IN seedTopicIds] AS sharedTopicIds
        WHERE size(sharedTopicIds) > 0
        OPTIONAL MATCH (candidate)-[:BELONGS_TO_DOMAIN]->(domain:Domain)
        WHERE domain.domain_id <> "DOM_TARJETAS_TDC"
        RETURN candidate.doc_id AS doc_id,
               candidate.title AS title,
               domain.domain_name AS domain_name,
               size(sharedTopicIds) AS shared_topic_count,
               candidateTopics AS candidate_topics
        ORDER BY shared_topic_count DESC, candidate.title
        LIMIT 10
        """,
        min_rows=0,
        notes="Este caso ayuda a revisar recomendaciones cross-domain cuando v2 está cargado.",
    ),
    EvaluationQuery(
        name="references_or_previous_versions",
        category="graphrag_documental",
        question="¿Qué documentos referencian a otros documentos o tienen versiones anteriores?",
        cypher="""
        MATCH (d:Document)
        OPTIONAL MATCH (d)-[:REFERENCES]->(referenced:Document)
        OPTIONAL MATCH (d)-[:PREVIOUS_VERSION]->(previous:Document)
        WITH d,
             collect(DISTINCT referenced.doc_id) AS referenced_doc_ids,
             collect(DISTINCT previous.doc_id) AS previous_version_doc_ids
        WHERE size(referenced_doc_ids) > 0
           OR size(previous_version_doc_ids) > 0
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               referenced_doc_ids AS referenced_doc_ids,
               previous_version_doc_ids AS previous_version_doc_ids
        ORDER BY d.doc_id
        """,
    ),
    EvaluationQuery(
        name="corporate_security_denies",
        category="seguridad",
        question="¿Qué documentos tienen una política DENY para CORPORATE SECURITY?",
        cypher="""
        MATCH (d:Document)-[policy:ORG_ACCESS_POLICY]->(org:OrgUnit {org_id: "CORPORATE SECURITY"})
        WHERE policy.policy = "DENY"
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               org.org_id AS org_id,
               policy.org_level AS org_level,
               policy.policy AS policy
        ORDER BY d.doc_id
        """,
    ),
    EvaluationQuery(
        name="active_access_overrides",
        category="seguridad",
        question="¿Qué documentos tienen overrides de acceso activos?",
        cypher="""
        MATCH (person:Person)-[override:ACCESS_OVERRIDE]->(d:Document)
        WHERE override.active = true
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               person.person_id AS person_id,
               person.name AS person_name,
               override.override_type AS override_type,
               override.access_level AS access_level,
               override.valid_from AS valid_from,
               override.valid_until AS valid_until,
               override.reason AS reason
        ORDER BY d.doc_id, person.person_id
        """,
    ),
    EvaluationQuery(
        name="p007_effective_access",
        category="seguridad",
        question="Para la persona P007, ¿qué documentos puede ver y cuáles están bloqueados por política organizacional?",
        cypher="""
        MATCH (p:Person {person_id: "P007"})
        MATCH (d:Document)
        OPTIONAL MATCH (p)-[access:HAS_ACCESS]->(d)
        OPTIONAL MATCH (p)-[override:ACCESS_OVERRIDE]->(d)
        WITH p, d, access, [item IN collect(override) WHERE item.active = true][0] AS active_override
        OPTIONAL MATCH (d)-[policy:ORG_ACCESS_POLICY]->(org:OrgUnit)
        WHERE org.org_id IN [p.organization_area, p.organization_unit, p.organization_subunit]
        WITH p, d, access, active_override, collect(policy.policy) AS org_policies
        WITH p,
             d,
             access,
             active_override,
             CASE
               WHEN "DENY" IN org_policies THEN "DENY"
               WHEN "ALLOW" IN org_policies THEN "ALLOW"
               ELSE null
             END AS org_policy
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               access.access_level AS individual_access,
               org_policy AS org_policy,
               active_override.override_type AS override_type,
               CASE
                 WHEN active_override IS NOT NULL THEN "ALLOWED_BY_OVERRIDE"
                 WHEN org_policy = "DENY" THEN "DENIED_BY_ORG_POLICY"
                 WHEN access IS NOT NULL THEN "ALLOWED_BY_DIRECT_ACCESS"
                 ELSE "NO_ACCESS"
               END AS effective_decision
        ORDER BY d.doc_id
        """,
    ),
    EvaluationQuery(
        name="p007_doc001_vs_doc002",
        category="seguridad",
        question="Para P007, explícame por qué DOC001 está permitido pero DOC002 está bloqueado.",
        cypher="""
        MATCH (p:Person {person_id: "P007"})
        MATCH (d:Document)
        WHERE d.doc_id IN ["DOC001", "DOC002"]
        OPTIONAL MATCH (p)-[access:HAS_ACCESS]->(d)
        OPTIONAL MATCH (p)-[override:ACCESS_OVERRIDE]->(d)
        WITH p, d, access, [item IN collect(override) WHERE item.active = true][0] AS active_override
        OPTIONAL MATCH (d)-[policy:ORG_ACCESS_POLICY]->(org:OrgUnit)
        WHERE org.org_id IN [p.organization_area, p.organization_unit, p.organization_subunit]
        WITH p, d, access, active_override, collect(policy.policy) AS org_policies
        WITH d,
             access,
             active_override,
             CASE
               WHEN "DENY" IN org_policies THEN "DENY"
               WHEN "ALLOW" IN org_policies THEN "ALLOW"
               ELSE null
             END AS org_policy
        RETURN d.doc_id AS doc_id,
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
    ),
    EvaluationQuery(
        name="documents_without_reviews",
        category="calidad_dataset",
        question="¿Qué documentos no tienen reviews?",
        cypher="""
        MATCH (d:Document)
        WHERE NOT (:Review)-[:REVIEWS]->(d)
        RETURN d.doc_id AS doc_id,
               d.title AS title
        ORDER BY d.doc_id
        """,
        min_rows=0,
        notes="Check de huecos: con el dataset v2 puede ser correcto obtener 0 filas si todos los documentos tienen reviews.",
    ),
    EvaluationQuery(
        name="most_useful_review_votes",
        category="calidad_dataset",
        question="¿Qué documentos tienen más votos útiles en sus reviews?",
        cypher="""
        MATCH (d:Document)<-[:REVIEWS]-(review:Review)<-[vote:VOTED_ON]-(:Person)
        WHERE vote.vote_value = "HELPFUL"
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               count(vote) AS useful_votes
        ORDER BY useful_votes DESC, d.doc_id
        """,
        min_rows=0,
        notes="El dummy usa vote.vote_value = HELPFUL para votos útiles.",
    ),
    EvaluationQuery(
        name="low_title_content_match",
        category="calidad_dataset",
        question="¿Qué documentos tienen title_content_match_score menor a 0.95?",
        cypher="""
        MATCH (d:Document)
        WHERE d.title_content_match_score < 0.95
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.title_content_match_score AS title_content_match_score
        ORDER BY title_content_match_score ASC, d.doc_id
        """,
    ),
    EvaluationQuery(
        name="highest_view_count",
        category="calidad_dataset",
        question="¿Qué documentos tienen mayor número de vistas?",
        cypher="""
        MATCH (d:Document)
        WHERE d.view_count IS NOT NULL
        RETURN d.doc_id AS doc_id,
               d.title AS title,
               d.view_count AS view_count
        ORDER BY d.view_count DESC, d.doc_id
        LIMIT 10
        """,
        min_rows=0,
        notes="Actualmente view_count puede estar vacío para que el frontend lo empiece a poblar.",
    ),
    EvaluationQuery(
        name="departments_document_count",
        category="huecos_dummy",
        question="¿Qué departamentos existen y cuántos documentos tiene cada uno?",
        cypher="""
        MATCH (department:Department)<-[:BELONGS_TO_DEPT]-(d:Document)
        RETURN department.dept_id AS dept_id,
               department.dept_name AS department,
               count(d) AS document_count
        ORDER BY document_count DESC, department
        """,
    ),
    EvaluationQuery(
        name="collections_documents",
        category="huecos_dummy",
        question="¿Qué colecciones existen y qué documentos pertenecen a cada una?",
        cypher="""
        MATCH (collection:Collection)<-[:IN_COLLECTION]-(d:Document)
        RETURN collection.collection_id AS collection_id,
               collection.collection_name AS collection_name,
               count(d) AS document_count,
               collect(d.title) AS documents
        ORDER BY collection_name
        """,
    ),
    EvaluationQuery(
        name="file_types",
        category="huecos_dummy",
        question="¿Qué tipos de archivo existen en el grafo?",
        cypher="""
        MATCH (d:Document)
        RETURN d.file_type AS file_type,
               count(d) AS document_count
        ORDER BY document_count DESC, file_type
        """,
    ),
    EvaluationQuery(
        name="txt_documents_by_domain",
        category="huecos_dummy",
        question="¿Qué documentos TXT existen por dominio después de cargar el dataset v2?",
        cypher="""
        MATCH (domain:Domain)<-[:BELONGS_TO_DOMAIN]-(d:Document)
        WHERE d.file_type = "TXT"
        RETURN domain.domain_id AS domain_id,
               domain.domain_name AS domain_name,
               count(d) AS txt_document_count,
               collect(d.title) AS documents
        ORDER BY txt_document_count DESC, domain_name
        """,
        min_rows=0,
        notes="Debe poblarse al cargar source_dummy_sample_v2.json.",
    ),
]


def clean_cypher(cypher: str) -> str:
    """Remove outer indentation and blank lines from a Cypher statement."""

    return "\n".join(line.rstrip() for line in dedent(cypher).strip().splitlines())


def commented_cypher(query: EvaluationQuery) -> str:
    """Return the debug Cypher format used by Neo4j Browser examples."""

    return f"/* {query.question} */\n\n{clean_cypher(query.cypher)}"


def evaluate_rows(query: EvaluationQuery, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return lightweight quality signals for one query result."""

    notes = []
    status = "pass"
    if len(rows) < query.min_rows:
        status = "warn"
        notes.append(f"Expected at least {query.min_rows} row(s), got {len(rows)}.")
    if query.notes:
        notes.append(query.notes)
    return {
        "status": status,
        "row_count": len(rows),
        "notes": notes,
    }


def run_query(session: Any, query: EvaluationQuery) -> tuple[list[dict[str, Any]], float]:
    """Execute one evaluation query and return rows plus elapsed milliseconds."""

    started_at = perf_counter()
    rows = [record.data() for record in session.run(clean_cypher(query.cypher))]
    return rows, elapsed_ms(started_at)


def elapsed_ms(started_at: float) -> float:
    """Return milliseconds elapsed since a `perf_counter` timestamp."""

    return round((perf_counter() - started_at) * 1000, 2)


def build_report(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Build an aggregate report over all evaluation blocks."""

    categories = sorted({item["category"] for item in results})
    query_times = [
        item["query_time_ms"]
        for item in results
        if isinstance(item.get("query_time_ms"), int | float)
    ]
    warnings = [
        {
            "name": item["name"],
            "category": item["category"],
            "question": item["question"],
            "evaluation": item["evaluation"],
        }
        for item in results
        if item["evaluation"]["status"] != "pass"
    ]
    return {
        "summary": {
            "total_questions": len(results),
            "categories": categories,
            "warnings": len(warnings),
            "average_query_time_ms": average(query_times),
        },
        "warnings": warnings,
        "results": results,
    }


def average(values: list[float]) -> float:
    """Return a rounded arithmetic average for timing metrics."""

    return round(sum(values) / len(values), 2) if values else 0.0


def run_evaluation(
    *,
    json_path: Path | None = DEFAULT_JSON_PATH,
    markdown_path: Path | None = DEFAULT_MARKDOWN_PATH,
    category: str | None = None,
) -> dict[str, Any]:
    """Run selected evaluation queries and optionally write JSON/Markdown."""

    load_env_file(ROOT_DIR / ".env")
    database = os.getenv("NEO4J_DATABASE") or None
    selected_queries = [
        query
        for query in QUERIES
        if category is None or query.category == category
    ]

    results = []
    driver = get_neo4j_driver()
    with driver:
        with driver.session(database=database) as session:
            for query in selected_queries:
                rows, query_time_ms = run_query(session, query)
                jsonable_rows = [{key: to_jsonable(value) for key, value in row.items()} for row in rows]
                block = {
                    "name": query.name,
                    "category": query.category,
                    "question": query.question,
                    "query": commented_cypher(query),
                    "query_time_ms": query_time_ms,
                    "result": jsonable_rows,
                    "evaluation": evaluate_rows(query, jsonable_rows),
                }
                results.append(block)
                print_result_block(block)

    report = build_report(results)
    if json_path is not None:
        write_json(json_path, report)
        print_output_path("Saved JSON", json_path)
    if markdown_path is not None:
        write_markdown(markdown_path, report)
        print_output_path("Saved Markdown", markdown_path)
    print_summary(report)
    return report


def print_result_block(block: dict[str, Any]) -> None:
    """Print a compact terminal summary for one evaluation result."""

    evaluation = block["evaluation"]
    print(f"\n## [{evaluation['status']}] {block['category']} / {block['name']}")
    print(block["question"])
    print(f"Rows: {evaluation['row_count']} | Query time: {block.get('query_time_ms', 0.0)} ms")
    for note in evaluation["notes"]:
        print(f"- {note}")
    rows = block["result"]
    if not rows:
        print("(no rows)")
        return
    columns = list(rows[0].keys())
    widths = {
        column: min(
            max(len(column), *(len(format_cell(row.get(column))) for row in rows)),
            80,
        )
        for column in columns
    }
    print(" | ".join(column.ljust(widths[column]) for column in columns))
    print("-+-".join("-" * widths[column] for column in columns))
    for row in rows[:10]:
        print(" | ".join(format_cell(row.get(column), widths[column]).ljust(widths[column]) for column in columns))
    if len(rows) > 10:
        print(f"... {len(rows) - 10} more row(s)")


def write_json(json_path: Path, report: dict[str, Any]) -> None:
    """Write the evaluation report as JSON."""

    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_markdown(markdown_path: Path, report: dict[str, Any]) -> None:
    """Write a human-readable Markdown report."""

    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Search Level 1 Search Evaluation",
        "",
        f"- Total questions: {report['summary']['total_questions']}",
        f"- Categories: {', '.join(report['summary']['categories'])}",
        f"- Warnings: {report['summary']['warnings']}",
        f"- Average query time: {report['summary']['average_query_time_ms']} ms",
        "",
    ]
    for block in report["results"]:
        evaluation = block["evaluation"]
        lines.extend(
            [
                f"## {block['category']} / {block['name']}",
                "",
                f"**Question:** {block['question']}",
                "",
                f"**Status:** `{evaluation['status']}`",
                f"**Rows:** `{evaluation['row_count']}`",
                f"**Query time:** `{block.get('query_time_ms', 0.0)} ms`",
                "",
            ]
        )
        if evaluation["notes"]:
            lines.append("**Notes:**")
            lines.extend(f"- {note}" for note in evaluation["notes"])
            lines.append("")
        lines.extend(["```cypher", block["query"], "```", ""])
        if block["result"]:
            lines.extend(["```json", json.dumps(block["result"], ensure_ascii=False, indent=2), "```", ""])
        else:
            lines.extend(["_No rows._", ""])
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def print_summary(report: dict[str, Any]) -> None:
    """Print aggregate timing and warning totals at the end of a run."""

    print(
        "\nSummary: "
        f"{report['summary']['total_questions']} question(s), "
        f"{report['summary']['warnings']} warning(s), "
        f"average query time {report['summary']['average_query_time_ms']} ms"
    )


def print_output_path(label: str, path: Path) -> None:
    """Print a repo-relative output path when possible."""

    display_path = path
    if path.is_absolute():
        try:
            display_path = path.relative_to(ROOT_DIR)
        except ValueError:
            pass
    print(f"\n{label}: {display_path}")


def build_arg_parser() -> argparse.ArgumentParser:
    """Build CLI options for the evaluator."""

    parser = argparse.ArgumentParser(description="Evaluate Bindex Search Level 1 graph-search questions.")
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON_PATH, help="Output JSON path.")
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN_PATH, help="Output Markdown path.")
    parser.add_argument("--no-json", action="store_true", help="Do not write JSON output.")
    parser.add_argument("--no-markdown", action="store_true", help="Do not write Markdown output.")
    parser.add_argument(
        "--category",
        choices=sorted({query.category for query in QUERIES}),
        help="Run only one evaluation category.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""

    args = build_arg_parser().parse_args(argv)
    run_evaluation(
        json_path=None if args.no_json else args.json,
        markdown_path=None if args.no_markdown else args.markdown,
        category=args.category,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
