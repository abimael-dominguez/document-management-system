import unittest
from pathlib import Path

from data_pipeline.load_property_graph_to_neo4j import (
    EdgeSpec,
    NodeSpec,
    build_import_plan,
    edge_upsert_cypher,
    node_upsert_cypher,
    normalize_row,
    org_units_from_access_policies,
)


class LoadPropertyGraphToNeo4jTest(unittest.TestCase):
    def test_normalizes_basic_scalar_types(self):
        row = normalize_row(
            {
                "doc_id": "DOC001",
                "has_pii": "True",
                "file_size_bytes": "747528",
                "title_content_match_score": "0.97",
                "url": "",
            }
        )

        self.assertEqual(row["doc_id"], "DOC001")
        self.assertIs(row["has_pii"], True)
        self.assertEqual(row["file_size_bytes"], 747528)
        self.assertEqual(row["title_content_match_score"], 0.97)
        self.assertIsNone(row["url"])

    def test_normalizes_extended_metadata_types(self):
        row = normalize_row(
            {
                "doc_id": "DOC001",
                "legal_hold": "False",
                "is_externally_visible": "True",
                "review_required": "1",
                "tags": "[\"audit\",\"drive\"]",
                "metadata_extra": "{\"source_content_id\":\"CNT-DOC001\"}",
            }
        )

        self.assertIs(row["legal_hold"], False)
        self.assertIs(row["is_externally_visible"], True)
        self.assertIs(row["review_required"], True)
        self.assertEqual(row["tags"], ["audit", "drive"])
        self.assertEqual(row["metadata_extra"], "{\"source_content_id\":\"CNT-DOC001\"}")

    def test_build_import_plan_reads_current_csvs(self):
        node_plan, edge_plan, org_units = build_import_plan(Path("data/output"))

        node_counts = {spec.label: len(rows) for spec, rows in node_plan}
        edge_counts = {spec.rel_type: len(rows) for spec, rows in edge_plan}

        self.assertEqual(node_counts["Document"], 39)
        self.assertEqual(edge_counts["HAS_TOPIC"], 194)
        self.assertEqual(edge_counts["ORG_ACCESS_POLICY"], 17)
        self.assertEqual(
            org_units,
            [
                {"org_id": "CORPORATE SECURITY", "org_level": "unit"},
                {"org_id": "ENGINEERING", "org_level": "area"},
            ],
        )

    def test_generates_node_upsert_cypher(self):
        cypher = node_upsert_cypher(NodeSpec("nodes_documents.csv", "Document", "doc_id"))

        self.assertIn("MERGE (n:Document {doc_id: row.doc_id})", cypher)
        self.assertIn("SET n += row.props", cypher)

    def test_generates_edge_upsert_cypher_with_relationship_key(self):
        cypher = edge_upsert_cypher(
            EdgeSpec(
                "edges_review_votes.csv",
                "VOTED_ON",
                "Person",
                "person_id",
                "voter_person_id",
                "Review",
                "review_id",
                "review_id",
                "vote_id",
            )
        )

        self.assertIn("MATCH (start:Person {person_id: row.voter_person_id})", cypher)
        self.assertIn("MATCH (end:Review {review_id: row.review_id})", cypher)
        self.assertIn("MERGE (start)-[r:VOTED_ON {vote_id: row.vote_id}]->(end)", cypher)

    def test_deduplicates_org_units_from_access_policy_edges(self):
        rows = [
            {"doc_id": "DOC001", "org_id": "CORPORATE SECURITY", "org_level": "unit"},
            {"doc_id": "DOC002", "org_id": "CORPORATE SECURITY", "org_level": "unit"},
        ]

        self.assertEqual(
            org_units_from_access_policies(rows),
            [{"org_id": "CORPORATE SECURITY", "org_level": "unit"}],
        )


if __name__ == "__main__":
    unittest.main()
