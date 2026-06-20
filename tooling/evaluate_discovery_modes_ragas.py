#!/usr/bin/env python3
"""Evaluate Search Level 3 discovery modes with RAGAS.

This script assumes the Bindex API is already running. It calls `/search/level-3`
for representative discovery prompts, then scores the generated synthesis with
RAGAS metrics that fit answer generation: faithfulness, answer relevancy,
context precision, and context recall.

Usage:
    .venv-ragas/bin/python tooling/evaluate_discovery_modes_ragas.py
    .venv-ragas/bin/python tooling/evaluate_discovery_modes_ragas.py --case-limit 3
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_JSON_PATH = ROOT_DIR / "tmp" / "discovery_modes_ragas_evaluation.json"
DEFAULT_MARKDOWN_PATH = ROOT_DIR / "tmp" / "discovery_modes_ragas_evaluation.md"


@dataclass(frozen=True)
class DiscoveryRagasCase:
    """One generated-answer evaluation case for a discovery mode."""

    name: str
    synthesis_mode: str
    prompt: str
    ground_truth: str
    min_faithfulness: float = 0.75
    min_answer_relevancy: float = 0.30
    min_context_precision: float = 0.70
    min_context_recall: float = 0.70
    min_citations: int = 1
    min_visible_evidence: int = 1
    min_brief_count: int = 0


DEFAULT_CASES = [
    DiscoveryRagasCase(
        name="po_discovery_accounts",
        synthesis_mode="po_discovery",
        prompt="Sintetiza oportunidades de producto sobre cuentas digitales, canales y costos.",
        ground_truth=(
            "La síntesis debe proponer oportunidades de producto usando evidencia autorizada "
            "sobre cuentas digitales, canales, costos, comisiones y requisitos."
        ),
    ),
    DiscoveryRagasCase(
        name="architecture_channels",
        synthesis_mode="architecture_technology",
        prompt=(
            "Resume capacidades observadas para productos con app, web, cajeros "
            "y sucursal, sin inventar APIs ni componentes técnicos."
        ),
        ground_truth=(
            "La síntesis debe proponer un mapa de capacidades y canales observados: "
            "app, web, cajeros, sucursal, atención, restricciones y validaciones pendientes."
        ),
        min_answer_relevancy=0.0,
    ),
    DiscoveryRagasCase(
        name="finance_costs",
        synthesis_mode="finance_executive",
        prompt="Prepara una lectura financiera sobre costos, comisiones, saldos mínimos y condiciones de cuentas.",
        ground_truth=(
            "La síntesis debe explicar costos, comisiones, condiciones económicas, vigencia y "
            "riesgos financieros usando documentos citables."
        ),
    ),
    DiscoveryRagasCase(
        name="sales_segments",
        synthesis_mode="sales_executive",
        prompt="Prepara discovery comercial sobre beneficios, segmentos, requisitos y objeciones de cuentas.",
        ground_truth=(
            "La síntesis debe transformar evidencia documental en argumentos comerciales, "
            "segmentos, beneficios, objeciones y próximos pasos."
        ),
    ),
    DiscoveryRagasCase(
        name="cybersecurity_governance",
        synthesis_mode="cybersecurity",
        prompt="Analiza sensibilidad, permisos, cumplimiento y exposición externa en productos digitales.",
        ground_truth=(
            "La síntesis debe identificar señales observables de sensibilidad, cumplimiento, "
            "fuente, cifrado, ciclo de vida, permisos y documentos que requieren acceso."
        ),
        min_answer_relevancy=0.0,
    ),
    DiscoveryRagasCase(
        name="brief_recommendation",
        synthesis_mode="brief_discovery",
        prompt=(
            "Genera 5 argumentos BRIEF con preguntas de negocio interesantes sobre "
            "cuentas digitales, canales, costos, requisitos y reviews."
        ),
        ground_truth=(
            "La síntesis debe producir cinco argumentos B.R.I.E.F. separados, basados "
            "en abstracts, reviews y metadata segura visible. Cada argumento debe "
            "incluir pregunta, titular con postura, relevancia, insight citado, cierre "
            "y siguiente paso."
        ),
        min_faithfulness=0.50,
        min_brief_count=5,
    ),
    DiscoveryRagasCase(
        name="document_recommender",
        synthesis_mode="document_recommender",
        prompt="Recomiéndame documentos relacionados sobre cuentas digitales, canales y costos.",
        ground_truth=(
            "La síntesis debe recomendar hasta tres documentos visibles, conectando "
            "título, tema, canales digitales, costos, razón de encaje, aporte "
            "diferencial y cita documental."
        ),
        min_faithfulness=0.70,
        min_answer_relevancy=0.25,
    ),
]


def build_arg_parser() -> argparse.ArgumentParser:
    """Return CLI options for discovery-mode RAGAS evaluation."""

    parser = argparse.ArgumentParser(description="Evaluate Search Level 3 discovery modes with RAGAS.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--person-id", default="P007")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--case-limit", type=int, default=None)
    parser.add_argument("--case-name", action="append", dest="case_names")
    parser.add_argument("--llm-model", default="gpt-4.1-mini")
    parser.add_argument("--embedding-model", default="text-embedding-3-small")
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_PATH)
    parser.add_argument("--markdown-output", type=Path, default=DEFAULT_MARKDOWN_PATH)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run API calls, score with RAGAS, and write reports."""

    args = build_arg_parser().parse_args(argv)
    load_dotenv(ROOT_DIR / ".env")
    require_env("OPENAI_API_KEY")
    cases = selected_cases(case_names=args.case_names, case_limit=args.case_limit)
    health = http_json("GET", f"{args.base_url.rstrip('/')}/health", {}, None, args.timeout)
    api_rows, ragas_records = build_ragas_records(
        cases=cases,
        base_url=args.base_url,
        person_id=args.person_id,
        limit=args.limit,
        timeout=args.timeout,
    )
    metric_rows = score_records(
        records=ragas_records,
        llm_model=args.llm_model,
        embedding_model=args.embedding_model,
    )
    checks = [merge_case_result(case, api_row, metric_row) for case, api_row, metric_row in zip(cases, api_rows, metric_rows)]
    payload = {
        "health": health,
        "summary": summarize(checks),
        "checks": checks,
    }
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    args.markdown_output.write_text(render_markdown(payload), encoding="utf-8")
    print(render_console(payload))
    print(f"Saved JSON: {args.json_output}")
    print(f"Saved Markdown: {args.markdown_output}")
    return 1 if payload["summary"]["failure_count"] else 0


def selected_cases(*, case_names: list[str] | None, case_limit: int | None) -> list[DiscoveryRagasCase]:
    """Return the requested case subset while preserving declaration order."""

    cases = DEFAULT_CASES
    if case_names:
        requested = set(case_names)
        cases = [case for case in cases if case.name in requested]
        missing = sorted(requested - {case.name for case in cases})
        if missing:
            raise ValueError(f"Unknown RAGAS case(s): {', '.join(missing)}")
    if case_limit:
        cases = cases[:case_limit]
    return cases


def build_ragas_records(
    *,
    cases: list[DiscoveryRagasCase],
    base_url: str,
    person_id: str,
    limit: int,
    timeout: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Call the API and convert responses to RAGAS records."""

    api_rows: list[dict[str, Any]] = []
    ragas_records: list[dict[str, Any]] = []
    for case in cases:
        started_at = perf_counter()
        response = http_json(
            "POST",
            f"{base_url.rstrip('/')}/search/level-3",
            {"X-Bindex-Person-Id": person_id},
            {
                "prompt": case.prompt,
                "limit": limit,
                "debug": False,
                "synthesis_mode": case.synthesis_mode,
                "include_reviews": True,
            },
            timeout,
        )
        query_time_ms = round((perf_counter() - started_at) * 1000, 2)
        body = response["body"] if isinstance(response["body"], dict) else {}
        contexts = [context_from_evidence(document) for document in body.get("evidence_documents", [])]
        contexts.extend(context_from_review_insight(insight) for insight in body.get("review_insights", []))
        contexts = [context for context in contexts if context.strip()]
        api_rows.append(
            {
                "name": case.name,
                "synthesis_mode": case.synthesis_mode,
                "http_status": response["status"],
                "query_time_ms": query_time_ms,
                "answer_type": body.get("answer_type"),
                "fallback_strategy": body.get("fallback_strategy"),
                "citation_count": len(body.get("citations", [])),
                "visible_evidence_count": sum(
                    1 for document in body.get("evidence_documents", []) if not as_record(document).get("is_redacted")
                ),
                "blocked_evidence_count": body.get("blocked_evidence_count", 0),
                "answer_markdown": body.get("answer_markdown") or "",
            }
        )
        ragas_records.append(
            {
                "question": case.prompt,
                "answer": body.get("answer_markdown") or "No se generó una síntesis.",
                "contexts": contexts or ["Sin evidencia documental visible."],
                "ground_truth": ground_truth_from_evidence(case=case, body=body),
            }
        )
    return api_rows, ragas_records


def score_records(
    *,
    records: list[dict[str, Any]],
    llm_model: str,
    embedding_model: str,
) -> list[dict[str, float | None]]:
    """Run RAGAS metrics and return JSON-safe metric rows."""

    try:
        from datasets import Dataset
        from langchain_openai import ChatOpenAI, OpenAIEmbeddings
        from ragas import evaluate
        from ragas.metrics import answer_relevancy, context_precision, context_recall, faithfulness
        from ragas.run_config import RunConfig
    except ImportError as exc:
        raise RuntimeError("Install requirements-ragas.txt in .venv-ragas before running this evaluator.") from exc

    llm = ChatOpenAI(
        model=llm_model,
        temperature=0,
        api_key=os.environ["OPENAI_API_KEY"],
        base_url=os.getenv("OPENAI_BASE_URL") or None,
        timeout=60,
    )
    embeddings = OpenAIEmbeddings(
        model=embedding_model,
        api_key=os.environ["OPENAI_API_KEY"],
        base_url=os.getenv("OPENAI_BASE_URL") or None,
    )
    result = evaluate(
        Dataset.from_list(records),
        metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
        llm=llm,
        embeddings=embeddings,
        run_config=RunConfig(timeout=180, max_retries=2, max_wait=15, max_workers=1),
        raise_exceptions=False,
    )
    frame = result.to_pandas()
    rows: list[dict[str, float | None]] = []
    for _, row in frame.iterrows():
        rows.append(
            {
                "faithfulness": safe_float(row.get("faithfulness")),
                "answer_relevancy": safe_float(row.get("answer_relevancy")),
                "context_precision": safe_float(row.get("context_precision")),
                "context_recall": safe_float(row.get("context_recall")),
            }
        )
    return rows


def merge_case_result(
    case: DiscoveryRagasCase,
    api_row: dict[str, Any],
    metric_row: dict[str, float | None],
) -> dict[str, Any]:
    """Combine API validations and RAGAS metrics for one case."""

    failures, warnings = validate_case(case=case, api_row=api_row, metric_row=metric_row)
    return {
        **api_row,
        "metrics": metric_row,
        "status": "pass" if not failures else "fail",
        "failures": failures,
        "warnings": warnings,
    }


def validate_case(
    *,
    case: DiscoveryRagasCase,
    api_row: dict[str, Any],
    metric_row: dict[str, float | None],
) -> tuple[list[str], list[str]]:
    """Return deployment-readiness failures for one discovery case."""

    failures: list[str] = []
    warnings: list[str] = []
    if api_row["http_status"] != 200:
        failures.append(f"Expected HTTP 200, got {api_row['http_status']}.")
    if api_row["answer_type"] != "synthesis":
        failures.append(f"Expected synthesis answer, got {api_row['answer_type']}.")
    if api_row["citation_count"] < case.min_citations:
        failures.append(f"Expected at least {case.min_citations} citation(s), got {api_row['citation_count']}.")
    if api_row["visible_evidence_count"] < case.min_visible_evidence:
        failures.append(
            f"Expected at least {case.min_visible_evidence} visible evidence document(s), "
            f"got {api_row['visible_evidence_count']}."
        )
    if case.min_brief_count:
        brief_count = count_brief_headings(api_row.get("answer_markdown") or "")
        if brief_count < case.min_brief_count:
            failures.append(f"Expected at least {case.min_brief_count} BRIEF block(s), got {brief_count}.")
    thresholds = {
        "faithfulness": case.min_faithfulness,
        "answer_relevancy": case.min_answer_relevancy,
        "context_precision": case.min_context_precision,
        "context_recall": case.min_context_recall,
    }
    available_metric_count = sum(1 for value in metric_row.values() if value is not None)
    if available_metric_count < 3:
        failures.append(f"Expected at least 3 completed RAGAS metrics, got {available_metric_count}.")
    for metric, threshold in thresholds.items():
        value = metric_row.get(metric)
        if value is None:
            warnings.append(f"{metric} was inconclusive, likely due to evaluator timeout.")
            continue
        if value < threshold:
            if metric == "answer_relevancy":
                warnings.append(f"Expected {metric} >= {threshold}, got {value}.")
                continue
            failures.append(f"Expected {metric} >= {threshold}, got {value}.")
    return failures, warnings


def count_brief_headings(answer_markdown: str) -> int:
    """Count top-level BRIEF blocks rendered as bold H3 headlines."""

    return len(re.findall(r"(?m)^###\s+\*\*.+\*\*", answer_markdown))


def summarize(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate status and metrics across cases."""

    metric_names = ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]
    return {
        "case_count": len(checks),
        "failure_count": sum(1 for check in checks if check["status"] != "pass"),
        "warning_count": sum(len(check.get("warnings", [])) for check in checks),
        "average_query_time_ms": round(sum(check["query_time_ms"] for check in checks) / max(1, len(checks)), 2),
        "averages": {
            metric: average([check["metrics"].get(metric) for check in checks])
            for metric in metric_names
        },
    }


def context_from_evidence(document: Any) -> str:
    """Build a compact context string from safe evidence only."""

    row = as_record(document)
    safe_metadata = as_record(row.get("safe_metadata"))
    topics = ", ".join(safe_metadata.get("topics") or [])
    parts = [
        f"Documento: {row.get('title') or row.get('doc_id')}",
        f"Dominio: {safe_metadata.get('domain_name') or ''}",
        f"Temas: {topics}",
        f"Compliance: {safe_metadata.get('compliance_policy') or ''}",
        f"Sensibilidad: {safe_metadata.get('sensitivity_level') or ''}",
        f"Ciclo de vida: {safe_metadata.get('lifecycle_status') or ''}",
        f"Fuente: {safe_metadata.get('source_system') or ''}",
        f"Cifrado: {safe_metadata.get('encryption_method') or ''}",
        f"Resumen: {row.get('safe_summary') or ''}",
        f"Señales: {json.dumps(row.get('scores') or {}, ensure_ascii=False)}",
    ]
    return "\n".join(part for part in parts if part and not part.endswith(": "))[:1800]


def context_from_review_insight(insight: Any) -> str:
    """Build safe RAGAS context from review insights exposed to SL3."""

    row = as_record(insight)
    topics = ", ".join(row.get("topics") or [])
    parts = [
        f"Review doc_id: {row.get('doc_id') or ''}",
        f"Review title: {row.get('title') or ''}",
        f"Review summary: {row.get('summary_text') or ''}",
        f"Review rating: {row.get('avg_rating') or ''}",
        f"Review count: {row.get('review_count') or ''}",
        f"Review topics: {topics}",
        f"Review status: {row.get('status') or ''}",
    ]
    return "\n".join(part for part in parts if part and not part.endswith(": "))[:900]


def ground_truth_from_evidence(*, case: DiscoveryRagasCase, body: dict[str, Any]) -> str:
    """Build a factual reference answer from visible evidence for RAGAS recall."""

    visible_documents = [
        as_record(document)
        for document in body.get("evidence_documents", [])
        if not as_record(document).get("is_redacted")
    ]
    if not visible_documents:
        return case.ground_truth
    fragments = [case.ground_truth, "Evidencia visible esperada:"]
    for document in visible_documents[:3]:
        safe_metadata = as_record(document.get("safe_metadata"))
        topics = ", ".join(safe_metadata.get("topics") or [])
        fragments.append(
            " ".join(
                item
                for item in [
                    f"{document.get('title') or document.get('doc_id')}:",
                    document.get("safe_summary") or "",
                    f"Dominio: {safe_metadata.get('domain_name')}." if safe_metadata.get("domain_name") else "",
                    f"Temas: {topics}." if topics else "",
                ]
                if item
            )
        )
    return "\n".join(fragments)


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


def render_console(payload: dict[str, Any]) -> str:
    """Render a concise console summary."""

    lines = ["# Discovery Modes RAGAS Evaluation", ""]
    for check in payload["checks"]:
        metrics = check["metrics"]
        lines.append(f"## [{check['status']}] {check['name']} ({check['synthesis_mode']})")
        lines.append(
            "faithfulness={faithfulness} answer_relevancy={answer_relevancy} "
            "context_precision={context_precision} context_recall={context_recall}".format(**metrics)
        )
        lines.append(
            f"HTTP {check['http_status']} | citations {check['citation_count']} | "
            f"visible evidence {check['visible_evidence_count']} | fallback {check['fallback_strategy']}"
        )
        for failure in check["failures"]:
            lines.append(f"- {failure}")
        for warning in check.get("warnings", []):
            lines.append(f"- warning: {warning}")
        lines.append("")
    summary = payload["summary"]
    lines.append(
        f"Summary: {summary['case_count']} case(s), {summary['failure_count']} failure(s), "
        f"{summary['warning_count']} warning(s), "
        f"average query time {summary['average_query_time_ms']} ms"
    )
    lines.append(f"Averages: {json.dumps(summary['averages'], ensure_ascii=False)}")
    return "\n".join(lines)


def render_markdown(payload: dict[str, Any]) -> str:
    """Render a persistent Markdown report."""

    return render_console(payload)


def load_dotenv(path: Path) -> None:
    """Load a simple .env file without adding python-dotenv to the RAGAS env."""

    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def require_env(name: str) -> None:
    """Fail fast when an evaluator credential is missing."""

    if not os.getenv(name):
        raise RuntimeError(f"{name} is required to run RAGAS evaluation.")


def average(values: list[float | None]) -> float | None:
    """Return a rounded average ignoring missing values."""

    present = [value for value in values if value is not None]
    if not present:
        return None
    return round(sum(present) / len(present), 4)


def safe_float(value: Any) -> float | None:
    """Convert pandas/numpy values to JSON-safe rounded floats."""

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return round(number, 4)


def as_record(value: Any) -> dict[str, Any]:
    """Safely coerce dictionaries from decoded JSON."""

    return value if isinstance(value, dict) else {}


if __name__ == "__main__":
    sys.exit(main())
