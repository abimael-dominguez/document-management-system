import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from tooling.evaluate_search_level1_api import (
    DETAIL_CASES,
    SEARCH_CASES,
    build_report,
    decode_response_body,
    evaluate_detail_response,
    evaluate_search_response,
    run_evaluation,
    write_json,
    write_markdown,
)


def fake_client(method, url, headers, payload, timeout):
    if url.endswith("/search/level-1"):
        prompt = payload["prompt"]
        if "Crédito Automotriz" in prompt:
            domain = "DOM_CREDITO_AUTO"
        elif "Tarjetas TdC" in prompt or "Tarjetas de Crédito" in prompt:
            domain = "DOM_TARJETAS_TDC"
        else:
            domain = "DOM_CUENTAS_TDD"
        return {
            "status": 200,
            "body": {
                "thread_id": "thread_test",
                "interpreted_intent": {
                    "intent": "document_search",
                    "topics": ["TOP_CUENTA_DEPOSITO", "TOP_COMISIONES", "TOP_TARJETA_DEBITO"],
                    "domain": domain,
                    "sensitivity_level": "Internal" if "Internal" in prompt else None,
                },
                "results": [
                    {
                        "doc_id": "DOC006",
                        "title": "Documento A",
                        "rank_score": 60.0,
                        "access": {"decision": "ALLOWED_BY_DIRECT_ACCESS"},
                    },
                    {
                        "doc_id": "DOC007",
                        "title": "Documento B",
                        "rank_score": 40.0,
                        "access": {"decision": "ALLOWED_BY_DIRECT_ACCESS"},
                    },
                ],
                "applied_filters": {"topics": ["TOP_CUENTA_DEPOSITO"]},
                "fallback_strategy": "none",
                "blocked_by_policy_count": 1,
                "model_used": payload.get("model"),
                "audit_id": "audit_test",
                "debug": {
                    "prompt": prompt,
                    "selected_model": payload.get("model"),
                    "fallback_strategy": "none",
                    "explain_plan": {
                        "capability": "document_search",
                        "answer_type": "documents",
                        "filters": {"topics": ["TOP_CUENTA_DEPOSITO"]},
                        "context_doc_ids": [],
                        "query_strategy": "Controlled document retrieval query.",
                        "safety": ["LLM returns a structured plan, never Cypher."],
                        "execution_steps": ["Run controlled query."],
                        "limitations": [],
                    },
                    "executed_query": {
                        "query_name": "search_level1_document_search",
                        "query_language": "cypher",
                        "query_code": "MATCH (d:Document) RETURN d LIMIT $limit",
                        "parameters": {"limit": payload["limit"]},
                    },
                    "attempted_queries": [],
                },
            },
        }
    if url.endswith("/documents/DOC001"):
        return {
            "status": 200,
            "body": {
                "doc_id": "DOC001",
                "access": {"decision": "ALLOWED_BY_OVERRIDE"},
            },
        }
    if url.endswith("/documents/DOC002"):
        return {
            "status": 403,
            "body": {"detail": "access_denied"},
        }
    raise AssertionError(f"Unexpected URL: {url}")


class EvaluateSearchLevel1ApiTest(unittest.TestCase):
    def test_cases_are_separated_by_api_categories(self):
        self.assertEqual({case.category for case in SEARCH_CASES}, {"busqueda", "analytics", "recommender"})
        self.assertEqual({case.category for case in DETAIL_CASES}, {"seguridad"})

    def test_search_evaluation_warns_when_debug_is_missing(self):
        case = SEARCH_CASES[0]
        evaluation = evaluate_search_response(
            case,
            200,
            {
                "interpreted_intent": {
                    "topics": case.expected_topics,
                    "domain": case.expected_domain,
                },
                "results": [{"doc_id": "DOC001", "rank_score": 1.0}],
            },
        )

        self.assertEqual(evaluation["status"], "warn")
        self.assertIn("Debug block missing", evaluation["notes"][0])

    def test_decode_response_body_preserves_non_json_errors(self):
        self.assertEqual(decode_response_body("Internal Server Error"), {"detail": "Internal Server Error"})

    def test_search_evaluation_includes_error_detail_on_http_failure(self):
        evaluation = evaluate_search_response(
            SEARCH_CASES[0],
            400,
            {"detail": "invalid_intent"},
        )

        self.assertEqual(evaluation["status"], "fail")
        self.assertIn("Expected HTTP 200, got 400.", evaluation["notes"])
        self.assertIn("API detail: invalid_intent.", evaluation["notes"])

    def test_search_evaluation_passes_with_expected_debug_and_ranking(self):
        case = SEARCH_CASES[0]
        body = fake_client(
            "POST",
            "http://test/search/level-1",
            {},
            {"prompt": case.prompt, "limit": 5, "model": "gpt-4o-mini"},
            1.0,
        )["body"]

        evaluation = evaluate_search_response(case, 200, body)

        self.assertEqual(evaluation["status"], "pass")

    def test_search_evaluation_warns_when_ranking_is_not_descending(self):
        case = SEARCH_CASES[0]
        body = fake_client(
            "POST",
            "http://test/search/level-1",
            {},
            {"prompt": case.prompt, "limit": 5, "model": "gpt-4o-mini"},
            1.0,
        )["body"]
        body["results"][0]["rank_score"] = 1.0
        body["results"][1]["rank_score"] = 2.0

        evaluation = evaluate_search_response(case, 200, body)

        self.assertEqual(evaluation["status"], "warn")
        self.assertIn("descending rank_score", " ".join(evaluation["notes"]))

    def test_detail_evaluation_checks_expected_denial_reason(self):
        case = next(item for item in DETAIL_CASES if item.name == "doc002_blocked_by_org_policy")

        evaluation = evaluate_detail_response(
            case,
            403,
            {"detail": "access_denied"},
        )

        self.assertEqual(evaluation["status"], "pass")

    def test_run_evaluation_writes_reports_with_fake_client(self):
        with TemporaryDirectory() as tmp_dir:
            json_path = Path(tmp_dir) / "api.json"
            markdown_path = Path(tmp_dir) / "api.md"

            with redirect_stdout(StringIO()):
                report = run_evaluation(
                    base_url="http://test",
                    json_path=json_path,
                    markdown_path=markdown_path,
                    client=fake_client,
                )

            self.assertEqual(report["summary"]["total_checks"], len(SEARCH_CASES) + len(DETAIL_CASES))
            self.assertIn('"total_checks"', json_path.read_text(encoding="utf-8"))
            self.assertIn("```cypher", markdown_path.read_text(encoding="utf-8"))
            self.assertIn("Debug query code", markdown_path.read_text(encoding="utf-8"))

    def test_report_writers_accept_minimal_report(self):
        report = build_report(
            [
                {
                    "type": "detail",
                    "name": "demo",
                    "category": "seguridad",
                    "doc_id": "DOC001",
                    "http_status": 200,
                    "response": {"doc_id": "DOC001"},
                    "evaluation": {"status": "pass", "notes": []},
                }
            ]
        )
        with TemporaryDirectory() as tmp_dir:
            json_path = Path(tmp_dir) / "report.json"
            markdown_path = Path(tmp_dir) / "report.md"

            write_json(json_path, report)
            write_markdown(markdown_path, report)

            self.assertIn('"warnings": 0', json_path.read_text(encoding="utf-8"))
            self.assertIn("DOC001", markdown_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
