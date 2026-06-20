"""Tests for the safe Search Level 1 intent prompt contract."""

from __future__ import annotations

import unittest

from src.application.dtos.catalog_context_dto import CatalogContextDto
from src.infrastructure.llm_providers.search_intent_prompt import build_search_intent_prompt


class SearchIntentPromptTest(unittest.TestCase):
    def test_prompt_includes_safe_semantic_schema_not_physical_graph_schema(self):
        messages = build_search_intent_prompt(
            prompt="Busca TCR_LibretonPremium_20251001_v1",
            catalog=CatalogContextDto(source_systems=["GOOGLE_DRIVE"], lifecycle_statuses=["CURRENT"]),
        )

        system_message = messages[0]["content"]

        self.assertIn("Contexto semántico seguro", system_message)
        self.assertIn("document_search", system_message)
        self.assertIn("source_system", system_message)
        self.assertIn("physical Neo4j schema", system_message)
        self.assertIn("Cypher", system_message)
        self.assertIn("security override internals", system_message)
        self.assertIn("conserva\n  ese nombre en filters.free_text", system_message)
        self.assertIn("doc_id sólo aplica a\n  identificadores explícitos tipo DOC###", system_message)
        self.assertNotIn("AccessRequest", system_message)
        self.assertNotIn("SecurityAlert", system_message)


if __name__ == "__main__":
    unittest.main()
