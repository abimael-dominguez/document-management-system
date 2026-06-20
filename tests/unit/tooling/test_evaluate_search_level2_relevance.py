import unittest

from tooling.evaluate_search_level2_relevance import (
    SearchLevel2RelevanceCase,
    aggregate_metrics,
    semantic_result_count,
    validate_expectations,
)


class EvaluateSearchLevel2RelevanceTest(unittest.TestCase):
    def test_validate_expectations_requires_semantic_source_for_retrieval_cases(self):
        case = SearchLevel2RelevanceCase(
            name="accounts",
            prompt="Busca cuentas digitales",
            expected_domain="DOM_CUENTAS_TDD",
            min_results=1,
        )

        errors = validate_expectations(
            case,
            200,
            {"fallback_strategy": "level2_semantic_no_candidates"},
            [
                {
                    "doc_id": "DOC001",
                    "domain_id": "DOM_CUENTAS_TDD",
                    "retrieval_sources": ["graph"],
                }
            ],
            require_semantic=True,
        )

        self.assertIn("Expected hybrid_graph_semantic fallback_strategy", " ".join(errors))
        self.assertIn("semantic retrieval source", " ".join(errors))

    def test_validate_expectations_allows_explicit_graph_fallback_flag(self):
        case = SearchLevel2RelevanceCase(
            name="accounts",
            prompt="Busca cuentas digitales",
            expected_domain="DOM_CUENTAS_TDD",
            min_results=1,
        )

        errors = validate_expectations(
            case,
            200,
            {"fallback_strategy": "level2_semantic_no_candidates"},
            [
                {
                    "doc_id": "DOC001",
                    "domain_id": "DOM_CUENTAS_TDD",
                    "retrieval_sources": ["graph"],
                }
            ],
            require_semantic=False,
        )

        self.assertEqual(errors, [])

    def test_no_false_positive_case_does_not_require_semantic_results(self):
        case = SearchLevel2RelevanceCase(
            name="crypto",
            prompt="Cripto moneda",
            expected_max_results=0,
        )

        errors = validate_expectations(
            case,
            200,
            {"fallback_strategy": "none"},
            [],
            require_semantic=True,
        )

        self.assertEqual(errors, [])

    def test_aggregate_metrics_reports_semantic_health(self):
        metrics = aggregate_metrics(
            [
                {
                    "http_status": 200,
                    "precision_at_5": 1.0,
                    "recall_at_5": 1.0,
                    "mrr": 1.0,
                    "ndcg_at_5": 1.0,
                    "leakage_count": 0,
                    "expectation_passed": True,
                    "query_time_ms": 10.0,
                    "semantic_source_count": 2,
                    "fallback_strategy": "hybrid_graph_semantic",
                    "result_count": 2,
                },
                {
                    "http_status": 200,
                    "precision_at_5": 0.0,
                    "recall_at_5": 0.0,
                    "mrr": 0.0,
                    "ndcg_at_5": 0.0,
                    "leakage_count": 0,
                    "expectation_passed": False,
                    "query_time_ms": 20.0,
                    "semantic_source_count": 0,
                    "fallback_strategy": "level2_semantic_no_candidates",
                    "result_count": 1,
                },
            ]
        )

        self.assertEqual(metrics["semantic_source_result_count"], 2)
        self.assertEqual(metrics["semantic_fallback_count"], 1)

    def test_semantic_result_count_detects_source_label(self):
        self.assertEqual(
            semantic_result_count(
                [
                    {"retrieval_sources": ["graph", "semantic"]},
                    {"retrieval_sources": ["graph"]},
                    {"retrieval_sources": ["semantic"]},
                ]
            ),
            2,
        )


if __name__ == "__main__":
    unittest.main()
