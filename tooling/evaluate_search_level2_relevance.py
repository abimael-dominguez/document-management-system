#!/usr/bin/env python3
"""Evaluate Search Level 2 retrieval relevance with lightweight metrics.

RAGAS is optional because Search Level 2 v1 returns ranked documents, not a
generated answer. The default metrics are retrieval-focused: Precision@5,
Recall@5, MRR, nDCG@5, and leakage checks for redacted cards.

Usage:
    python3 tooling/evaluate_search_level2_relevance.py
    python3 tooling/evaluate_search_level2_relevance.py --ragas
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CASES_PATH = ROOT_DIR / "tests" / "fixtures" / "search_level2_eval_cases.json"
DEFAULT_JSON_PATH = ROOT_DIR / "tmp" / "search_level2_relevance_evaluation.json"
DEFAULT_BASE_URL = "http://127.0.0.1:8000"


@dataclass(frozen=True)
class SearchLevel2RelevanceCase:
    """One retrieval relevance expectation for Search Level 2."""

    name: str
    prompt: str
    expected_domain: str | None = None
    expected_source_system: str | None = None
    expected_any_topics: list[str] = field(default_factory=list)
    expected_redacted: bool = False
    expected_max_results: int | None = None
    expected_http_status: int = 200
    expected_error_code: str | None = None
    min_results: int = 0


def build_arg_parser() -> argparse.ArgumentParser:
    """Return CLI options for retrieval relevance evaluation."""

    parser = argparse.ArgumentParser(description="Evaluate Search Level 2 retrieval relevance.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--person-id", default="P007")
    parser.add_argument("--model", default=None)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES_PATH)
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_PATH)
    parser.add_argument("--ragas", action="store_true", help="Report optional RAGAS availability.")
    parser.add_argument(
        "--allow-graph-fallback",
        action="store_true",
        help=(
            "Do not fail retrieval cases that returned only graph fallback results. "
            "Keep this disabled for predeploy checks."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run retrieval relevance checks and write a JSON summary."""

    args = build_arg_parser().parse_args(argv)
    cases = load_cases(args.cases)
    evaluations = [
        evaluate_case(
            case,
            base_url=args.base_url,
            person_id=args.person_id,
            model=args.model,
            limit=args.limit,
            timeout=args.timeout,
            require_semantic=not args.allow_graph_fallback,
        )
        for case in cases
    ]
    payload = {
        "metrics": aggregate_metrics(evaluations),
        "cases": evaluations,
        "ragas": optional_ragas_status(args.ragas),
    }
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload["metrics"], indent=2, ensure_ascii=False))
    print(f"Saved JSON: {args.json_output}")
    return 1 if payload["metrics"]["leakage_count"] or payload["metrics"]["expectation_failure_count"] else 0


def load_cases(path: Path) -> list[SearchLevel2RelevanceCase]:
    """Load cases from the shared Search Level 2 fixture file."""

    raw_cases = json.loads(path.read_text(encoding="utf-8"))
    return [SearchLevel2RelevanceCase(**raw_case) for raw_case in raw_cases]


def evaluate_case(
    case: SearchLevel2RelevanceCase,
    *,
    base_url: str,
    person_id: str,
    model: str | None,
    limit: int,
    timeout: float,
    require_semantic: bool,
) -> dict[str, Any]:
    """Call Search Level 2 and compute per-case ranking metrics."""

    payload: dict[str, Any] = {"prompt": case.prompt, "limit": limit, "debug": False}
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
    body = response["body"] if isinstance(response["body"], dict) else {}
    results = body.get("results") or []
    relevances = [1 if result_is_relevant(case, as_record(result)) else 0 for result in results[:limit]]
    no_false_positive_success = case.expected_max_results == 0 and response["status"] == 200 and len(results) == 0
    expectation_errors = validate_expectations(
        case,
        response["status"],
        body,
        results,
        require_semantic=require_semantic,
    )
    semantic_source_count = semantic_result_count(results)
    return {
        "name": case.name,
        "prompt": case.prompt,
        "http_status": response["status"],
        "fallback_strategy": body.get("fallback_strategy"),
        "query_time_ms": query_time_ms,
        "result_count": len(results),
        "semantic_source_count": semantic_source_count,
        "expectation_passed": not expectation_errors,
        "expectation_errors": expectation_errors,
        "precision_at_5": precision_at_k(relevances, limit),
        "recall_at_5": 1.0 if any(relevances) or no_false_positive_success else 0.0,
        "mrr": reciprocal_rank(relevances),
        "ndcg_at_5": ndcg_at_k(relevances, limit),
        "leakage_count": leakage_count(results),
        "top_doc_ids": [as_record(result).get("doc_id") for result in results[:limit]],
    }


def result_is_relevant(case: SearchLevel2RelevanceCase, result: dict[str, Any]) -> bool:
    """Return whether one result satisfies the case-level expected signal."""

    if case.expected_redacted and result.get("is_redacted") is True:
        return True
    if case.expected_domain and result.get("domain_id") == case.expected_domain:
        return True
    if case.expected_source_system and result.get("source_system") == case.expected_source_system:
        return True
    if case.expected_any_topics:
        topic_ids = {topic.get("topic_id") for topic in result.get("topics", []) if isinstance(topic, dict)}
        return bool(topic_ids.intersection(case.expected_any_topics))
    return False


def validate_expectations(
    case: SearchLevel2RelevanceCase,
    http_status: int,
    body: dict[str, Any],
    results: list[Any],
    require_semantic: bool,
) -> list[str]:
    """Return human-readable expectation failures for one relevance case."""

    errors: list[str] = []
    if http_status != case.expected_http_status:
        errors.append(f"Expected HTTP {case.expected_http_status}, got {http_status}.")
    actual_error_code = extract_error_code(body)
    if case.expected_error_code and actual_error_code != case.expected_error_code:
        errors.append(f"Expected error code {case.expected_error_code}, got {actual_error_code}.")
    if case.expected_max_results is not None and len(results) > case.expected_max_results:
        errors.append(f"Expected at most {case.expected_max_results} results, got {len(results)}.")
    if len(results) < case.min_results:
        errors.append(f"Expected at least {case.min_results} results, got {len(results)}.")
    if results and not any(result_is_relevant(case, as_record(result)) for result in results):
        errors.append("No returned result matched the expected relevance signal.")
    if should_require_semantic(case=case, http_status=http_status, results=results, require_semantic=require_semantic):
        fallback_strategy = body.get("fallback_strategy")
        if fallback_strategy != "hybrid_graph_semantic":
            errors.append(f"Expected hybrid_graph_semantic fallback_strategy, got {fallback_strategy}.")
        if semantic_result_count(results) == 0:
            errors.append("Expected at least one result with semantic retrieval source.")
    return errors


def should_require_semantic(
    *,
    case: SearchLevel2RelevanceCase,
    http_status: int,
    results: list[Any],
    require_semantic: bool,
) -> bool:
    """Return whether a case should prove semantic retrieval is active."""

    if not require_semantic or http_status != 200:
        return False
    if case.expected_http_status != 200:
        return False
    if case.expected_max_results == 0:
        return False
    return bool(results)


def semantic_result_count(results: list[Any]) -> int:
    """Count results that carry the Search Level 2 semantic source label."""

    count = 0
    for result in results:
        sources = as_record(result).get("retrieval_sources") or []
        if isinstance(sources, list) and "semantic" in sources:
            count += 1
    return count


def leakage_count(results: list[Any]) -> int:
    """Count redacted results that expose protected fields."""

    count = 0
    for result in results:
        row = as_record(result)
        if row.get("is_redacted") is True and (row.get("abstract") or row.get("url")):
            count += 1
    return count


def extract_error_code(body: dict[str, Any]) -> str | None:
    """Return the stable API error code from common FastAPI response shapes."""

    detail = body.get("detail")
    if isinstance(detail, str):
        return detail
    if isinstance(detail, dict):
        code = detail.get("code")
        return code if isinstance(code, str) else None
    code = body.get("code")
    return code if isinstance(code, str) else None


def aggregate_metrics(evaluations: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate retrieval metrics across evaluated cases."""

    retrieval_cases = [case for case in evaluations if case["http_status"] == 200]
    denominator = max(1, len(retrieval_cases))
    return {
        "case_count": len(evaluations),
        "retrieval_case_count": len(retrieval_cases),
        "precision_at_5": round(sum(case["precision_at_5"] for case in retrieval_cases) / denominator, 4),
        "recall_at_5": round(sum(case["recall_at_5"] for case in retrieval_cases) / denominator, 4),
        "mrr": round(sum(case["mrr"] for case in retrieval_cases) / denominator, 4),
        "ndcg_at_5": round(sum(case["ndcg_at_5"] for case in retrieval_cases) / denominator, 4),
        "leakage_count": sum(case["leakage_count"] for case in evaluations),
        "expectation_failure_count": sum(0 if case["expectation_passed"] else 1 for case in evaluations),
        "semantic_source_result_count": sum(case["semantic_source_count"] for case in evaluations),
        "semantic_fallback_count": sum(
            1
            for case in retrieval_cases
            if case.get("fallback_strategy") != "hybrid_graph_semantic"
            and case.get("result_count", 0) > 0
        ),
        "average_query_time_ms": round(sum(case["query_time_ms"] for case in evaluations) / max(1, len(evaluations)), 2),
    }


def precision_at_k(relevances: list[int], k: int) -> float:
    """Compute Precision@k."""

    return sum(relevances[:k]) / max(1, min(k, len(relevances) or k))


def reciprocal_rank(relevances: list[int]) -> float:
    """Compute reciprocal rank from binary relevances."""

    for index, relevance in enumerate(relevances, start=1):
        if relevance:
            return 1 / index
    return 0.0


def ndcg_at_k(relevances: list[int], k: int) -> float:
    """Compute nDCG@k for binary relevance."""

    dcg = sum(relevance / math.log2(index + 2) for index, relevance in enumerate(relevances[:k]))
    ideal = sorted(relevances, reverse=True)
    idcg = sum(relevance / math.log2(index + 2) for index, relevance in enumerate(ideal[:k]))
    return dcg / idcg if idcg else 0.0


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


def optional_ragas_status(enabled: bool) -> dict[str, Any]:
    """Report optional RAGAS availability without making it a hard dependency."""

    if not enabled:
        return {"requested": False, "available": False, "note": "RAGAS not requested."}
    try:
        import ragas  # type: ignore  # noqa: F401
    except ImportError:
        return {"requested": True, "available": False, "note": "RAGAS is not installed; retrieval metrics were used."}
    return {"requested": True, "available": True, "note": "RAGAS is available for future generated-answer evaluation."}


def as_record(value: Any) -> dict[str, Any]:
    """Safely coerce dictionaries from decoded JSON."""

    return value if isinstance(value, dict) else {}


if __name__ == "__main__":
    sys.exit(main())
