import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from tooling.query_neo4j_diagnostics import (
    QUERIES,
    clean_cypher,
    format_cell,
    to_jsonable,
    write_diagnostics_json,
)


class QueryNeo4jDiagnosticsTest(unittest.TestCase):
    def test_format_cell_truncates_long_values(self):
        self.assertEqual(format_cell("abcdef", width=5), "ab...")

    def test_format_cell_formats_lists(self):
        self.assertEqual(format_cell(["A", "B"]), "A, B")

    def test_to_jsonable_converts_unknown_objects_to_string(self):
        class Custom:
            def __str__(self):
                return "custom-value"

        self.assertEqual(to_jsonable({"value": Custom()}), {"value": "custom-value"})

    def test_clean_cypher_removes_outer_blank_lines(self):
        self.assertEqual(clean_cypher("\n  MATCH (n)  \n  RETURN n\n"), "MATCH (n)\nRETURN n")

    def test_write_diagnostics_json_overwrites_existing_file(self):
        with TemporaryDirectory() as tmp_dir:
            output_path = Path(tmp_dir) / "neo4j_diagnostics.json"
            output_path.write_text("old-content", encoding="utf-8")

            write_diagnostics_json(
                output_path,
                {"node_counts": {"query": "MATCH (n)", "result": [{"total": 1}]}},
            )

            self.assertNotIn("old-content", output_path.read_text(encoding="utf-8"))
            self.assertIn('"query": "MATCH (n)"', output_path.read_text(encoding="utf-8"))

    def test_effective_access_decisions_query_exists(self):
        query_names = {query.name for query in QUERIES}
        self.assertIn("effective_access_decisions", query_names)

    def test_org_access_policies_query_replaces_denies_label(self):
        query_names = {query.name for query in QUERIES}

        self.assertIn("org_access_policies", query_names)
        self.assertNotIn("abac_denies", query_names)

    def test_extended_metadata_diagnostic_queries_exist(self):
        query_names = {query.name for query in QUERIES}

        self.assertIn("documents_by_lifecycle_status", query_names)
        self.assertIn("documents_by_source_system", query_names)
        self.assertIn("documents_by_encryption_method", query_names)
        self.assertIn("documents_by_tag", query_names)

    def test_documents_metadata_includes_extended_fields(self):
        documents_metadata = next(query for query in QUERIES if query.name == "documents_metadata")

        self.assertIn("d.lifecycle_status AS lifecycle_status", documents_metadata.cypher)
        self.assertIn("d.source_system AS source_system", documents_metadata.cypher)
        self.assertIn("d.encryption_method AS encryption_method", documents_metadata.cypher)
        self.assertIn("d.tags AS tags", documents_metadata.cypher)

    def test_top_topics_query_includes_topic_slug(self):
        top_topics = next(query for query in QUERIES if query.name == "top_topics")
        self.assertIn("t.topic_slug AS topic_slug", top_topics.cypher)

    def test_diagnostics_json_blocks_include_query_and_result(self):
        with TemporaryDirectory() as tmp_dir:
            output_path = Path(tmp_dir) / "neo4j_diagnostics.json"

            write_diagnostics_json(
                output_path,
                {"effective_access_decisions": {"query": "MATCH (n)", "result": []}},
            )

            text = output_path.read_text(encoding="utf-8")
            self.assertIn('"query": "MATCH (n)"', text)
            self.assertIn('"result": []', text)


if __name__ == "__main__":
    unittest.main()
