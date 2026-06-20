import unittest
from typing import get_args

from src.application.dtos.search_level3_dto import SearchLevel3Mode
from tooling.evaluate_search_level3_api import DEFAULT_CASES, LEGACY_ALIAS_CASES, validate_response


class EvaluateSearchLevel3ApiTest(unittest.TestCase):
    def test_default_cases_cover_every_search_level3_mode(self):
        covered_modes = {case.synthesis_mode for case in DEFAULT_CASES}

        self.assertEqual(set(get_args(SearchLevel3Mode)), covered_modes)

    def test_guardrail_case_expects_invalid_intent_without_citations(self):
        guardrail = next(case for case in DEFAULT_CASES if case.name == "cybersecurity_guardrail")

        self.assertEqual(guardrail.synthesis_mode, "cybersecurity")
        self.assertEqual(guardrail.expected_http_status, 400)
        self.assertEqual(guardrail.expected_error_code, "invalid_intent")
        self.assertEqual(guardrail.min_citations, 0)

    def test_valid_response_requires_matching_mode_and_citations(self):
        case = next(case for case in DEFAULT_CASES if case.synthesis_mode == "document_recommender")

        notes = validate_response(
            case,
            200,
            {
                "answer_type": "synthesis",
                "answer_markdown": (
                    "Lectura recomendada [DOC_A]. Este documento ofrece una base suficiente "
                    "para conectar cuentas digitales, canales y costos sin salir de la evidencia autorizada."
                ),
                "synthesis_mode": "document_recommender",
                "citations": [{"citation_id": "DOC_A", "doc_id": "DOC_A"}],
                "evidence_documents": [{"doc_id": "DOC_A", "is_redacted": False}],
                "results": [{"doc_id": "DOC_A", "is_redacted": False}],
            },
        )

        self.assertEqual(notes, [])

    def test_legacy_alias_cases_expect_canonical_modes(self):
        expected = {
            "legacy_graphrag_recommendation_alias": ("graphrag_recommendation", "brief_discovery"),
            "legacy_book_recommender_alias": ("book_recommender", "document_recommender"),
        }

        self.assertEqual(
            {
                case.name: (case.synthesis_mode, case.expected_synthesis_mode)
                for case in LEGACY_ALIAS_CASES
            },
            expected,
        )


if __name__ == "__main__":
    unittest.main()
