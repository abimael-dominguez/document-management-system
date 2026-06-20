import unittest
from typing import get_args

from src.application.dtos.search_level3_dto import SearchLevel3Mode
from tooling.evaluate_discovery_modes_ragas import (
    DEFAULT_CASES,
    average,
    context_from_evidence,
    context_from_review_insight,
    count_brief_headings,
    ground_truth_from_evidence,
    merge_case_result,
    safe_float,
    selected_cases,
)


class EvaluateDiscoveryModesRagasTest(unittest.TestCase):
    def test_default_cases_cover_every_discovery_mode(self):
        covered_modes = {case.synthesis_mode for case in DEFAULT_CASES}

        self.assertEqual(set(get_args(SearchLevel3Mode)), covered_modes)

    def test_merge_case_result_passes_when_api_and_metrics_meet_thresholds(self):
        case = DEFAULT_CASES[0]

        result = merge_case_result(
            case,
            {
                "name": case.name,
                "synthesis_mode": case.synthesis_mode,
                "http_status": 200,
                "query_time_ms": 1.0,
                "answer_type": "synthesis",
                "fallback_strategy": "hybrid_graph_semantic",
                "citation_count": case.min_citations,
                "visible_evidence_count": case.min_visible_evidence,
                "blocked_evidence_count": 0,
                "answer_markdown": "Memo citado.",
            },
            {
                "faithfulness": case.min_faithfulness,
                "answer_relevancy": case.min_answer_relevancy,
                "context_precision": case.min_context_precision,
                "context_recall": case.min_context_recall,
            },
        )

        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["failures"], [])

    def test_merge_case_result_fails_when_metrics_or_evidence_are_missing(self):
        case = DEFAULT_CASES[0]

        result = merge_case_result(
            case,
            {
                "name": case.name,
                "synthesis_mode": case.synthesis_mode,
                "http_status": 200,
                "query_time_ms": 1.0,
                "answer_type": "synthesis",
                "fallback_strategy": "level3_insufficient_visible_evidence",
                "citation_count": 0,
                "visible_evidence_count": 0,
                "blocked_evidence_count": 0,
                "answer_markdown": "",
            },
            {
                "faithfulness": None,
                "answer_relevancy": 0.0,
                "context_precision": 0.0,
                "context_recall": 0.0,
            },
        )

        self.assertEqual(result["status"], "fail")
        self.assertGreaterEqual(len(result["failures"]), 4)

    def test_context_from_evidence_uses_only_safe_fields(self):
        context = context_from_evidence(
            {
                "doc_id": "DOC001",
                "title": "Documento seguro",
                "safe_summary": "Resumen autorizado.",
                "safe_metadata": {
                    "domain_name": "Cuentas",
                    "compliance_policy": "PCI-DSS",
                    "topics": ["Canales digitales"],
                },
                "scores": {"hybrid_score": 0.8},
                "source_path": "/secret/path",
            }
        )

        self.assertIn("Documento seguro", context)
        self.assertIn("Resumen autorizado", context)
        self.assertIn("Cuentas", context)
        self.assertIn("PCI-DSS", context)
        self.assertNotIn("/secret/path", context)

    def test_context_from_review_insight_uses_safe_review_fields(self):
        context = context_from_review_insight(
            {
                "doc_id": "DOC001",
                "title": "Documento seguro",
                "summary_text": "Reviews destacan utilidad comparativa.",
                "avg_rating": 4.5,
                "review_count": 3,
                "topics": ["Utilidad"],
                "source_path": "/secret/path",
            }
        )

        self.assertIn("Reviews destacan utilidad comparativa", context)
        self.assertIn("4.5", context)
        self.assertIn("Utilidad", context)
        self.assertNotIn("/secret/path", context)

    def test_ground_truth_from_evidence_uses_visible_documents(self):
        ground_truth = ground_truth_from_evidence(
            case=DEFAULT_CASES[0],
            body={
                "evidence_documents": [
                    {
                        "doc_id": "DOC_VISIBLE",
                        "title": "Documento visible",
                        "is_redacted": False,
                        "safe_summary": "Resumen autorizado de canales y costos.",
                        "safe_metadata": {"domain_name": "Cuentas", "topics": ["Canales digitales"]},
                    },
                    {
                        "doc_id": "DOC_BLOCKED",
                        "title": "Documento bloqueado",
                        "is_redacted": True,
                        "safe_summary": "No debe usarse.",
                        "source_path": "/secret/path",
                    },
                ]
            },
        )

        self.assertIn("Documento visible", ground_truth)
        self.assertIn("Resumen autorizado", ground_truth)
        self.assertNotIn("Documento bloqueado", ground_truth)
        self.assertNotIn("/secret/path", ground_truth)

    def test_numeric_helpers_are_json_safe(self):
        self.assertEqual(average([1.0, None, 0.5]), 0.75)
        self.assertIsNone(average([None]))
        self.assertIsNone(safe_float(float("nan")))
        self.assertEqual(safe_float("0.33336"), 0.3334)

    def test_selected_cases_filters_by_name(self):
        cases = selected_cases(case_names=["brief_recommendation"], case_limit=None)

        self.assertEqual([case.name for case in cases], ["brief_recommendation"])

    def test_brief_case_requires_five_brief_blocks(self):
        case = selected_cases(case_names=["brief_recommendation"], case_limit=None)[0]

        result = merge_case_result(
            case,
            {
                "name": case.name,
                "synthesis_mode": case.synthesis_mode,
                "http_status": 200,
                "query_time_ms": 1.0,
                "answer_type": "synthesis",
                "fallback_strategy": "hybrid_graph_semantic",
                "citation_count": case.min_citations,
                "visible_evidence_count": case.min_visible_evidence,
                "blocked_evidence_count": 0,
                "answer_markdown": "### **Uno**\n\n### **Dos**\n",
            },
            {
                "faithfulness": case.min_faithfulness,
                "answer_relevancy": case.min_answer_relevancy,
                "context_precision": case.min_context_precision,
                "context_recall": case.min_context_recall,
            },
        )

        self.assertEqual(count_brief_headings("### **Uno**\n\n### **Dos**\n"), 2)
        self.assertEqual(result["status"], "fail")
        self.assertIn("Expected at least 5 BRIEF block(s), got 2.", result["failures"])


if __name__ == "__main__":
    unittest.main()
