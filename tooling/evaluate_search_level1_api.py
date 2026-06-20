#!/usr/bin/env python3
"""Evaluate Search Level 1 through the HTTP API.

This script complements `evaluate_search_level1_graph.py`. The graph evaluator runs
golden Cypher directly against Neo4j; this API evaluator calls the real FastAPI
endpoints and captures prompt, interpreted intent, backend-controlled query
code, ABAC outcomes, ranking output, model used, and audit IDs.

Usage:
    python3 tooling/evaluate_search_level1_api.py
    python3 tooling/evaluate_search_level1_api.py --person-id P007 --model gpt-4o-mini
    python3 tooling/evaluate_search_level1_api.py --base-url http://127.0.0.1:8000 --category busqueda
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_JSON_PATH = ROOT_DIR / "tmp" / "search_level1_api_evaluation.json"
DEFAULT_MARKDOWN_PATH = ROOT_DIR / "tmp" / "search_level1_api_evaluation.md"
DEFAULT_BASE_URL = "http://127.0.0.1:8000"


HttpClient = Callable[[str, str, dict[str, str], dict[str, Any] | None, float], dict[str, Any]]


@dataclass(frozen=True)
class ApiSearchCase:
    """One prompt that should exercise the Search Level 1 API search pipeline."""

    name: str
    category: str
    prompt: str
    expected_topics: list[str] = field(default_factory=list)
    expected_domain: str | None = None
    expected_sensitivity_level: str | None = None
    min_results: int = 1
    expected_answer_type: str = "documents"
    expected_group_by: str | None = None
    min_aggregate_total: int = 0
    context_doc_ids: list[str] = field(default_factory=list)
    expected_doc_ids: list[str] = field(default_factory=list)
    notes: str | None = None


@dataclass(frozen=True)
class ApiDetailCase:
    """One document detail request that should exercise ABAC."""

    name: str
    category: str
    doc_id: str
    expected_status: int
    expected_access_decision: str | None = None
    expected_detail_contains: str | None = None


SEARCH_CASES = [
    ApiSearchCase(
        name="deposit_accounts_and_fees",
        category="busqueda",
        prompt="Muéstrame documentos de cuenta de depósito y comisiones.",
        expected_topics=["TOP_CUENTA_DEPOSITO", "TOP_COMISIONES"],
        expected_domain="DOM_CUENTAS_TDD",
        min_results=1,
    ),
    ApiSearchCase(
        name="debit_card_and_fees",
        category="busqueda",
        prompt="Muéstrame documentos relacionados con tarjeta de débito y comisiones.",
        expected_topics=["TOP_TARJETA_DEBITO", "TOP_COMISIONES"],
        min_results=1,
    ),
    ApiSearchCase(
        name="cuentas_tdd_internal",
        category="busqueda",
        prompt="¿Qué documentos pertenecen al dominio Cuentas y TDD y tienen sensibilidad Internal?",
        expected_domain="DOM_CUENTAS_TDD",
        expected_sensitivity_level="Internal",
        min_results=1,
        notes="Este caso revisa si el parser infiere filtros estructurados, no solo texto libre.",
    ),
    ApiSearchCase(
        name="credit_auto_domain_v2",
        category="busqueda",
        prompt="Muéstrame documentos del dominio Crédito Automotriz.",
        expected_domain="DOM_CREDITO_AUTO",
        min_results=0,
        notes="Debe devolver resultados después de cargar source_dummy_sample_v2.json en el grafo.",
    ),
    ApiSearchCase(
        name="credit_cards_domain_v2",
        category="busqueda",
        prompt="Muéstrame documentos del dominio Tarjetas TdC.",
        expected_domain="DOM_TARJETAS_TDC",
        min_results=0,
        notes="Debe devolver resultados después de cargar source_dummy_sample_v2.json en el grafo.",
    ),
    ApiSearchCase(
        name="analytics_documents_by_domain",
        category="analytics",
        prompt="¿Cuántos documentos hay por dominio?",
        min_results=0,
        expected_answer_type="aggregate",
        expected_group_by="domain",
        min_aggregate_total=1,
    ),
    ApiSearchCase(
        name="analytics_txt_documents",
        category="analytics",
        prompt="¿Cuántos documentos TXT hay?",
        min_results=0,
        expected_answer_type="aggregate",
        min_aggregate_total=0,
        notes="Debe subir al cargar source_dummy_sample_v2.json.",
    ),
    ApiSearchCase(
        name="analytics_top_topics",
        category="analytics",
        prompt="Dame los principales tópicos del inventario.",
        min_results=0,
        expected_answer_type="aggregate",
        expected_group_by="topic",
        min_aggregate_total=1,
    ),
    ApiSearchCase(
        name="analytics_policy_coverage",
        category="analytics",
        prompt="¿Cuántos documentos visibles y bloqueados por política hay?",
        min_results=0,
        expected_answer_type="aggregate",
        min_aggregate_total=0,
    ),
    ApiSearchCase(
        name="graph_recommendations_from_context",
        category="recommender",
        prompt="Recomienda documentos cercanos a los resultados actuales.",
        min_results=0,
        expected_answer_type="recommendations",
        context_doc_ids=["DOC006", "DOC001", "DOC002"],
        notes="Usa documentos semilla conocidos; requiere dataset cargado en Neo4j.",
    ),
]


DETAIL_CASES = [
    ApiDetailCase(
        name="doc001_allowed_by_override",
        category="seguridad",
        doc_id="DOC001",
        expected_status=200,
        expected_access_decision="ALLOWED_BY_OVERRIDE",
    ),
    ApiDetailCase(
        name="doc002_blocked_by_org_policy",
        category="seguridad",
        doc_id="DOC002",
        expected_status=403,
        expected_detail_contains="access_denied",
    ),
]


def http_json(
    method: str,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any] | None,
    timeout: float,
) -> dict[str, Any]:
    """Send one JSON request and return status plus decoded body."""

    data = None
    request_headers = dict(headers)
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=request_headers, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return {
                "status": response.status,
                "body": decode_response_body(body),
            }
    except HTTPError as exc:
        body = exc.read().decode("utf-8")
        return {
            "status": exc.code,
            "body": decode_response_body(body),
        }
    except URLError as exc:
        return {
            "status": 0,
            "body": {"detail": f"connection_error: {exc.reason}"},
        }


def decode_response_body(body: str) -> dict[str, Any] | list[Any] | str | None:
    """Decode an HTTP response body without assuming error responses are JSON."""

    if not body:
        return None
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return {"detail": body}


def evaluate_search_case(
    case: ApiSearchCase,
    *,
    base_url: str,
    person_id: str,
    model: str | None,
    limit: int,
    timeout: float,
    client: HttpClient = http_json,
) -> dict[str, Any]:
    """Call `/search/level-1` and evaluate intent, results, debug, and ranking."""

    payload: dict[str, Any] = {
        "prompt": case.prompt,
        "limit": limit,
        "debug": True,
    }
    if case.context_doc_ids:
        payload["context_doc_ids"] = case.context_doc_ids
    if model:
        payload["model"] = model
    started_at = perf_counter()
    response = client(
        "POST",
        f"{base_url.rstrip('/')}/search/level-1",
        {"X-Bindex-Person-Id": person_id},
        payload,
        timeout,
    )
    query_time_ms = elapsed_ms(started_at)
    body = response["body"] or {}
    evaluation = evaluate_search_response(case, response["status"], body)
    return {
        "type": "search",
        "name": case.name,
        "category": case.category,
        "prompt": case.prompt,
        "request": payload,
        "http_status": response["status"],
        "query_time_ms": query_time_ms,
        "response": body,
        "evaluation": evaluation,
    }


def evaluate_detail_case(
    case: ApiDetailCase,
    *,
    base_url: str,
    person_id: str,
    timeout: float,
    client: HttpClient = http_json,
) -> dict[str, Any]:
    """Call `/documents/{doc_id}` and evaluate the ABAC outcome."""

    started_at = perf_counter()
    response = client(
        "GET",
        f"{base_url.rstrip('/')}/documents/{case.doc_id}",
        {"X-Bindex-Person-Id": person_id},
        None,
        timeout,
    )
    query_time_ms = elapsed_ms(started_at)
    body = response["body"] or {}
    evaluation = evaluate_detail_response(case, response["status"], body)
    return {
        "type": "detail",
        "name": case.name,
        "category": case.category,
        "doc_id": case.doc_id,
        "http_status": response["status"],
        "query_time_ms": query_time_ms,
        "response": body,
        "evaluation": evaluation,
    }


def elapsed_ms(started_at: float) -> float:
    """Return milliseconds elapsed since a `perf_counter` timestamp."""

    return round((perf_counter() - started_at) * 1000, 2)


def evaluate_search_response(case: ApiSearchCase, status: int, body: dict[str, Any]) -> dict[str, Any]:
    """Return quality signals for one Search Level 1 API response."""

    issue_notes = []
    notes = []
    result_count = len(body.get("results", []))
    if status != 200:
        notes = [f"Expected HTTP 200, got {status}."]
        if body.get("detail") is not None:
            notes.append(f"API detail: {body['detail']}.")
        return {
            "status": "fail",
            "result_count": result_count,
            "notes": notes,
        }

    intent = body.get("interpreted_intent", {})
    answer_type = body.get("answer_type", "documents")
    if answer_type != case.expected_answer_type:
        issue_notes.append(f"Expected answer_type {case.expected_answer_type}, got {answer_type}.")
    missing_topics = [topic for topic in case.expected_topics if topic not in intent_filter_value(intent, "topics", [])]
    if missing_topics:
        issue_notes.append(f"Missing expected interpreted topic(s): {missing_topics}.")
    actual_domain = intent_filter_value(intent, "domain")
    if case.expected_domain and actual_domain != case.expected_domain:
        issue_notes.append(f"Expected domain {case.expected_domain}, got {actual_domain}.")
    actual_sensitivity = intent_filter_value(intent, "sensitivity_level")
    if case.expected_sensitivity_level and actual_sensitivity != case.expected_sensitivity_level:
        issue_notes.append(
            f"Expected sensitivity {case.expected_sensitivity_level}, got {actual_sensitivity}."
        )
    if case.expected_answer_type == "documents" and result_count < case.min_results:
        issue_notes.append(f"Expected at least {case.min_results} result(s), got {result_count}.")
    if case.expected_answer_type == "aggregate":
        aggregate = body.get("aggregate") or {}
        if case.expected_group_by and aggregate.get("group_by") != case.expected_group_by:
            issue_notes.append(f"Expected aggregate group_by {case.expected_group_by}, got {aggregate.get('group_by')}.")
        if aggregate.get("total_visible", 0) < case.min_aggregate_total:
            issue_notes.append(
                f"Expected aggregate total_visible >= {case.min_aggregate_total}, got {aggregate.get('total_visible')}."
            )

    returned_doc_ids = [result.get("doc_id") for result in body.get("results", [])]
    missing_doc_ids = [doc_id for doc_id in case.expected_doc_ids if doc_id not in returned_doc_ids]
    if missing_doc_ids:
        issue_notes.append(f"Missing expected result doc_id(s): {missing_doc_ids}.")

    rank_scores = [result.get("rank_score") for result in body.get("results", [])]
    if not is_descending([score for score in rank_scores if score is not None]):
        issue_notes.append("Results are not ordered by descending rank_score.")

    debug = body.get("debug")
    if not debug:
        issue_notes.append("Debug block missing. Set BINDEX_DEBUG_RESPONSES=true and send debug=true.")
    else:
        if debug.get("prompt") != case.prompt:
            issue_notes.append("Debug prompt does not match the original request prompt.")
        executed_query = debug.get("executed_query") or {}
        if not executed_query.get("query_code"):
            issue_notes.append("Debug executed_query.query_code is missing.")
        if not executed_query.get("query_language"):
            issue_notes.append("Debug executed_query.query_language is missing.")
        if not executed_query.get("parameters"):
            issue_notes.append("Debug executed_query.parameters is missing.")
        explain_plan = debug.get("explain_plan") or {}
        if not explain_plan.get("capability"):
            issue_notes.append("Debug explain_plan.capability is missing.")
        if not explain_plan.get("safety"):
            issue_notes.append("Debug explain_plan.safety is missing.")

    if case.notes:
        notes.append(case.notes)

    return {
        "status": "pass" if not issue_notes else "warn",
        "result_count": result_count,
        "notes": [*issue_notes, *notes],
    }


def intent_filter_value(intent: dict[str, Any], key: str, default: Any = None) -> Any:
    """Read nested capability filters while tolerating the old flat response shape."""

    filters = intent.get("filters") or {}
    if key in filters:
        return filters.get(key, default)
    return intent.get(key, default)


def evaluate_detail_response(case: ApiDetailCase, status: int, body: dict[str, Any]) -> dict[str, Any]:
    """Return quality signals for one protected document detail response."""

    notes = []
    if status != case.expected_status:
        notes.append(f"Expected HTTP {case.expected_status}, got {status}.")
    if case.expected_access_decision:
        actual_decision = (body.get("access") or {}).get("decision")
        if actual_decision != case.expected_access_decision:
            notes.append(f"Expected access decision {case.expected_access_decision}, got {actual_decision}.")
    if case.expected_detail_contains:
        detail = str(body.get("detail", ""))
        if case.expected_detail_contains not in detail:
            notes.append(f"Expected detail to contain {case.expected_detail_contains!r}, got {detail!r}.")
    return {
        "status": "pass" if not notes else "warn",
        "notes": notes,
    }


def is_descending(values: list[float | int]) -> bool:
    """Return whether numeric values are sorted high-to-low."""

    return all(left >= right for left, right in zip(values, values[1:]))


def build_report(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Build an aggregate report for API evaluation blocks."""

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
            "type": item["type"],
            "evaluation": item["evaluation"],
        }
        for item in results
        if item["evaluation"]["status"] != "pass"
    ]
    return {
        "summary": {
            "total_checks": len(results),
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
    base_url: str = DEFAULT_BASE_URL,
    person_id: str = "P007",
    model: str | None = None,
    limit: int = 5,
    timeout: float = 30.0,
    category: str | None = None,
    json_path: Path | None = DEFAULT_JSON_PATH,
    markdown_path: Path | None = DEFAULT_MARKDOWN_PATH,
    client: HttpClient = http_json,
) -> dict[str, Any]:
    """Run selected API checks and optionally write JSON/Markdown reports."""

    selected_searches = [case for case in SEARCH_CASES if category is None or case.category == category]
    selected_details = [case for case in DETAIL_CASES if category is None or case.category == category]
    results: list[dict[str, Any]] = []
    for case in selected_searches:
        block = evaluate_search_case(
            case,
            base_url=base_url,
            person_id=person_id,
            model=model,
            limit=limit,
            timeout=timeout,
            client=client,
        )
        results.append(block)
        print_result_block(block)
    for case in selected_details:
        block = evaluate_detail_case(
            case,
            base_url=base_url,
            person_id=person_id,
            timeout=timeout,
            client=client,
        )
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
    """Print a compact terminal summary for one API evaluation result."""

    evaluation = block["evaluation"]
    print(f"\n## [{evaluation['status']}] {block['category']} / {block['name']}")
    if block["type"] == "search":
        print(block["prompt"])
        print(
            f"HTTP: {block['http_status']} | Results: {evaluation['result_count']} "
            f"| Query time: {block.get('query_time_ms', 0.0)} ms"
        )
    else:
        print(f"Document: {block['doc_id']}")
        print(f"HTTP: {block['http_status']} | Query time: {block.get('query_time_ms', 0.0)} ms")
    for note in evaluation["notes"]:
        print(f"- {note}")


def write_json(json_path: Path, report: dict[str, Any]) -> None:
    """Write the API evaluation report as JSON."""

    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_markdown(markdown_path: Path, report: dict[str, Any]) -> None:
    """Write a human-readable API evaluation report."""

    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Search Level 1 API Evaluation",
        "",
        f"- Total checks: {report['summary']['total_checks']}",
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
                f"**Type:** `{block['type']}`",
                f"**HTTP:** `{block['http_status']}`",
                f"**Status:** `{evaluation['status']}`",
                f"**Query time:** `{block.get('query_time_ms', 0.0)} ms`",
                "",
            ]
        )
        if block["type"] == "search":
            lines.extend(
                [
                    f"**Prompt:** {block['prompt']}",
                    f"**Results:** `{evaluation['result_count']}`",
                    "",
                ]
            )
            response = block["response"]
            lines.extend(
                [
                    f"**Thread:** `{response.get('thread_id')}`",
                    f"**Audit:** `{response.get('audit_id')}`",
                    f"**Model:** `{response.get('model_used')}`",
                    f"**Fallback:** `{response.get('fallback_strategy')}`",
                    f"**Blocked by policy:** `{response.get('blocked_by_policy_count')}`",
                    "",
                    "**Interpreted intent:**",
                    "",
                    "```json",
                    json.dumps(response.get("interpreted_intent"), ensure_ascii=False, indent=2),
                    "```",
                    "",
                ]
            )
            debug = response.get("debug")
            if debug:
                executed_query = debug.get("executed_query") or {}
                query_language = executed_query.get("query_language") or "text"
                lines.extend(
                    [
                        "**Debug query code:**",
                        "",
                        f"```{query_language}",
                        executed_query.get("query_code", ""),
                        "```",
                        "",
                        "**Debug parameters:**",
                        "",
                        "```json",
                        json.dumps(executed_query.get("parameters"), ensure_ascii=False, indent=2),
                        "```",
                        "",
                    ]
                )
            else:
                lines.extend(["_Debug block not returned._", ""])
            if block["http_status"] != 200 and response.get("detail") is not None:
                lines.extend(
                    [
                        "**Error response:**",
                        "",
                        "```json",
                        json.dumps(response, ensure_ascii=False, indent=2),
                        "```",
                        "",
                    ]
                )
            else:
                slim_results = [
                    {
                        "doc_id": result.get("doc_id"),
                        "title": result.get("title"),
                        "rank_score": result.get("rank_score"),
                        "access": result.get("access"),
                    }
                    for result in response.get("results", [])
                ]
                lines.extend(
                    [
                        "**Results:**",
                        "",
                        "```json",
                        json.dumps(slim_results, ensure_ascii=False, indent=2),
                        "```",
                        "",
                    ]
                )
        else:
            lines.extend(
                [
                    f"**Document:** `{block['doc_id']}`",
                    "",
                    "```json",
                    json.dumps(block["response"], ensure_ascii=False, indent=2),
                    "```",
                    "",
                ]
            )
        if evaluation["notes"]:
            lines.append("**Notes:**")
            lines.extend(f"- {note}" for note in evaluation["notes"])
            lines.append("")
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def print_summary(report: dict[str, Any]) -> None:
    """Print aggregate timing and warning totals at the end of a run."""

    print(
        "\nSummary: "
        f"{report['summary']['total_checks']} check(s), "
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
    """Build CLI options for the API evaluator."""

    categories = sorted({case.category for case in [*SEARCH_CASES, *DETAIL_CASES]})
    parser = argparse.ArgumentParser(description="Evaluate the Bindex Search Level 1 HTTP API.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="API base URL.")
    parser.add_argument("--person-id", default="P007", help="Person ID sent in X-Bindex-Person-Id.")
    parser.add_argument("--model", default=None, help="Optional model sent in Search Level 1 requests.")
    parser.add_argument("--limit", type=int, default=5, help="Search result limit.")
    parser.add_argument("--timeout", type=float, default=30.0, help="HTTP timeout in seconds.")
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON_PATH, help="Output JSON path.")
    parser.add_argument("--markdown", type=Path, default=DEFAULT_MARKDOWN_PATH, help="Output Markdown path.")
    parser.add_argument("--no-json", action="store_true", help="Do not write JSON output.")
    parser.add_argument("--no-markdown", action="store_true", help="Do not write Markdown output.")
    parser.add_argument("--category", choices=categories, help="Run only one evaluation category.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""

    args = build_arg_parser().parse_args(argv)
    run_evaluation(
        base_url=args.base_url,
        person_id=args.person_id,
        model=args.model,
        limit=args.limit,
        timeout=args.timeout,
        category=args.category,
        json_path=None if args.no_json else args.json,
        markdown_path=None if args.no_markdown else args.markdown,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
