#!/usr/bin/env python3
"""Evaluate Search Level 2 through the HTTP API.

This evaluator exercises the hybrid retrieval endpoint, checks that semantic
signals are present when results are returned, and verifies that blocked results
remain redacted. It assumes the API is already running.

Usage:
    python3 tooling/evaluate_search_level2_api.py
    python3 tooling/evaluate_search_level2_api.py --model gpt-4.1-mini
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CASES_PATH = ROOT_DIR / "tests" / "fixtures" / "search_level2_eval_cases.json"
DEFAULT_JSON_PATH = ROOT_DIR / "tmp" / "search_level2_api_evaluation.json"
DEFAULT_MARKDOWN_PATH = ROOT_DIR / "tmp" / "search_level2_api_evaluation.md"
DEFAULT_BASE_URL = "http://127.0.0.1:8000"


@dataclass(frozen=True)
class SearchLevel2ApiCase:
    """One functional Search Level 2 prompt expectation."""

    name: str
    prompt: str
    min_results: int = 0
    expected_max_results: int | None = None
    expected_http_status: int = 200
    expected_error_code: str | None = None
    expected_domain: str | None = None
    expected_source_system: str | None = None
    expected_any_topics: list[str] = field(default_factory=list)
    expected_redacted: bool = False


def build_arg_parser() -> argparse.ArgumentParser:
    """Return CLI options for Search Level 2 API evaluation."""

    parser = argparse.ArgumentParser(description="Evaluate Search Level 2 through the API.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--person-id", default="P007")
    parser.add_argument("--model", default=None)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES_PATH)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_PATH)
    parser.add_argument("--markdown-output", type=Path, default=DEFAULT_MARKDOWN_PATH)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run Search Level 2 API cases and write JSON/Markdown artifacts."""

    args = build_arg_parser().parse_args(argv)
    cases = load_cases(args.cases)
    health = http_json("GET", f"{args.base_url.rstrip('/')}/health", {}, None, args.timeout)
    results = [
        evaluate_case(
            case,
            base_url=args.base_url,
            person_id=args.person_id,
            model=args.model,
            limit=args.limit,
            timeout=args.timeout,
        )
        for case in cases
    ]
    warnings = sum(1 for result in results if result["status"] != "pass")
    payload = {
        "health": health,
        "checks": results,
        "summary": {
            "total": len(results),
            "warnings": warnings,
            "average_query_time_ms": round(
                sum(result["query_time_ms"] for result in results) / max(1, len(results)),
                2,
            ),
        },
    }
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    args.markdown_output.write_text(render_markdown(payload), encoding="utf-8")
    print(render_console(payload))
    print(f"Saved JSON: {args.json_output}")
    print(f"Saved Markdown: {args.markdown_output}")
    return 1 if warnings else 0


def load_cases(path: Path) -> list[SearchLevel2ApiCase]:
    """Load evaluator cases from JSON fixtures."""

    raw_cases = json.loads(path.read_text(encoding="utf-8"))
    return [SearchLevel2ApiCase(**raw_case) for raw_case in raw_cases]


def evaluate_case(
    case: SearchLevel2ApiCase,
    *,
    base_url: str,
    person_id: str,
    model: str | None,
    limit: int,
    timeout: float,
) -> dict[str, Any]:
    """Call `/search/level-2` and validate one expected behavior."""

    payload: dict[str, Any] = {
        "prompt": case.prompt,
        "limit": limit,
        "debug": True,
    }
    if model:
        payload["model"] = model
    started_at = perf_counter()
    response = http_json(
        "POST",
        f"{base_url.rstrip('/')}/search/level-2",
        {"X-Bindex-Person-Id": person_id},
        payload,
        timeout,
    )
    query_time_ms = round((perf_counter() - started_at) * 1000, 2)
    body = response["body"] or {}
    failures = validate_response(case, response["status"], body)
    return {
        "name": case.name,
        "prompt": case.prompt,
        "http_status": response["status"],
        "query_time_ms": query_time_ms,
        "status": "pass" if not failures else "fail",
        "failures": failures,
        "response": body,
    }


def validate_response(case: SearchLevel2ApiCase, http_status: int, body: Any) -> list[str]:
    """Return validation failures for one API response."""

    failures: list[str] = []
    if http_status != case.expected_http_status:
        failures.append(f"Expected HTTP {case.expected_http_status}, got {http_status}.")
    if case.expected_error_code:
        detail = as_record(body).get("detail")
        if not detail_contains_error_code(detail, case.expected_error_code):
            failures.append(f"Expected error code {case.expected_error_code}.")
        return failures
    if not isinstance(body, dict):
        failures.append("Expected JSON object response.")
        return failures

    results = body.get("results") or []
    if len(results) < case.min_results:
        failures.append(f"Expected at least {case.min_results} result(s), got {len(results)}.")
    if case.expected_max_results is not None and len(results) > case.expected_max_results:
        failures.append(f"Expected at most {case.expected_max_results} result(s), got {len(results)}.")
    if not results:
        return failures

    top = as_record(results[0])
    if case.expected_domain and top.get("domain_id") != case.expected_domain:
        failures.append(f"Expected top domain {case.expected_domain}, got {top.get('domain_id')}.")
    if case.expected_source_system:
        visible_sources = [
            as_record(result).get("source_system")
            for result in results
            if as_record(result).get("is_redacted") is not True
        ]
        if case.expected_source_system not in visible_sources:
            failures.append(
                f"Expected visible source system {case.expected_source_system}, got {visible_sources}."
            )
    if case.expected_any_topics:
        topic_ids = {topic.get("topic_id") for topic in top.get("topics", []) if isinstance(topic, dict)}
        if not topic_ids.intersection(case.expected_any_topics):
            failures.append(f"Expected one of topics {case.expected_any_topics}, got {sorted(topic_ids)}.")
    if case.expected_redacted and not any(as_record(result).get("is_redacted") is True for result in results):
        failures.append("Expected at least one redacted discovery card.")
    for result in results:
        row = as_record(result)
        if row.get("is_redacted") is True:
            if row.get("abstract") or row.get("url"):
                failures.append(f"Redacted result leaked abstract or URL: {row.get('doc_id')}.")
        elif row.get("semantic_score") is None and row.get("hybrid_score") is None:
            failures.append(f"Allowed SL2 result lacks semantic/hybrid score: {row.get('doc_id')}.")
    return failures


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
            return {"status": response.status, "body": decode_response_body(response.read().decode("utf-8"))}
    except HTTPError as exc:
        return {"status": exc.code, "body": decode_response_body(exc.read().decode("utf-8"))}
    except TimeoutError:
        return {"status": 0, "body": {"detail": f"timeout_after_seconds: {timeout}"}}
    except URLError as exc:
        return {"status": 0, "body": {"detail": f"connection_error: {exc.reason}"}}


def decode_response_body(body: str) -> dict[str, Any] | list[Any] | str | None:
    """Decode an HTTP response body without assuming errors are JSON."""

    if not body:
        return None
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return {"detail": body}


def detail_contains_error_code(detail: Any, error_code: str) -> bool:
    """Return whether an API error detail includes the expected error code."""

    if isinstance(detail, dict):
        return detail.get("code") == error_code
    if isinstance(detail, str):
        return error_code in detail
    return False


def as_record(value: Any) -> dict[str, Any]:
    """Safely coerce dictionaries from decoded JSON."""

    return value if isinstance(value, dict) else {}


def render_console(payload: dict[str, Any]) -> str:
    """Render a concise console summary."""

    lines: list[str] = []
    for check in payload["checks"]:
        marker = "pass" if check["status"] == "pass" else "fail"
        lines.append(f"## [{marker}] {check['name']}")
        lines.append(check["prompt"])
        lines.append(f"HTTP: {check['http_status']} | Query time: {check['query_time_ms']} ms")
        for failure in check["failures"]:
            lines.append(f"- {failure}")
        lines.append("")
    summary = payload["summary"]
    lines.append(
        f"Summary: {summary['total']} check(s), {summary['warnings']} warning(s), "
        f"average query time {summary['average_query_time_ms']} ms"
    )
    return "\n".join(lines)


def render_markdown(payload: dict[str, Any]) -> str:
    """Render a persistent Markdown report."""

    return "# Search Level 2 API Evaluation\n\n" + render_console(payload)


if __name__ == "__main__":
    sys.exit(main())
