"""Tests for deterministic document ranking."""

from __future__ import annotations

import unittest

from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.services.document_ranker import DocumentRanker


class DocumentRankerTest(unittest.TestCase):
    def test_shared_topics_and_domain_raise_score(self):
        ranker = DocumentRanker()
        filters = SearchFilters(
            topic_ids=["TOP_CUENTA_DEPOSITO", "TOP_COMISIONES"],
            domain_id="DOM_CUENTAS_TDD",
        )
        weak = DocumentCandidate(
            doc_id="DOC003",
            title="Weak",
            title_content_match_score=0.99,
            topics=[{"topic_id": "TOP_APP_DIGITAL"}],
        )
        strong = DocumentCandidate(
            doc_id="DOC004",
            title="Strong",
            domain_id="DOM_CUENTAS_TDD",
            title_content_match_score=0.91,
            topics=[
                {"topic_id": "TOP_CUENTA_DEPOSITO"},
                {"topic_id": "TOP_COMISIONES"},
            ],
        )

        ranked = ranker.rank([weak, strong], filters)

        self.assertEqual(ranked[0].doc_id, "DOC004")
        self.assertGreater(ranked[0].rank_score, ranked[1].rank_score)


if __name__ == "__main__":
    unittest.main()
