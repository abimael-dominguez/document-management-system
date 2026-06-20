import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from tooling.evaluate_search_level1_graph import (
    QUERIES,
    build_report,
    clean_cypher,
    commented_cypher,
    evaluate_rows,
    write_json,
    write_markdown,
)


class EvaluateSearchLevel1GraphTest(unittest.TestCase):
    def test_all_requested_categories_are_present(self):
        categories = {query.category for query in QUERIES}

        self.assertEqual(
            categories,
            {
                "generales",
                "graphrag_documental",
                "seguridad",
                "calidad_dataset",
                "huecos_dummy",
            },
        )

    def test_all_queries_include_neo4j_browser_comment(self):
        query = next(item for item in QUERIES if item.name == "collections_documents")

        formatted = commented_cypher(query)

        self.assertTrue(formatted.startswith("/* ¿Qué colecciones existen"))
        self.assertIn("MATCH (collection:Collection)<-[:IN_COLLECTION]-(d:Document)", formatted)

    def test_review_queries_use_loaded_relationship_direction(self):
        without_reviews = next(item for item in QUERIES if item.name == "documents_without_reviews")
        useful_votes = next(item for item in QUERIES if item.name == "most_useful_review_votes")

        self.assertIn("(:Review)-[:REVIEWS]->(d)", without_reviews.cypher)
        self.assertEqual(without_reviews.min_rows, 0)
        self.assertIn("(d:Document)<-[:REVIEWS]-(review:Review)", useful_votes.cypher)
        self.assertIn('vote.vote_value = "HELPFUL"', useful_votes.cypher)

    def test_evaluate_rows_warns_when_required_rows_are_missing(self):
        query = next(item for item in QUERIES if item.name == "documents_by_domain")

        evaluation = evaluate_rows(query, [])

        self.assertEqual(evaluation["status"], "warn")
        self.assertEqual(evaluation["row_count"], 0)

    def test_zero_min_rows_can_pass_with_empty_results(self):
        query = next(item for item in QUERIES if item.name == "highest_view_count")

        evaluation = evaluate_rows(query, [])

        self.assertEqual(evaluation["status"], "pass")
        self.assertEqual(evaluation["row_count"], 0)

    def test_clean_cypher_removes_indent(self):
        self.assertEqual(clean_cypher("\n  MATCH (n)\n  RETURN n\n"), "MATCH (n)\nRETURN n")

    def test_report_writes_json_and_markdown(self):
        report = build_report(
            [
                {
                    "name": "demo",
                    "category": "generales",
                    "question": "Pregunta demo",
                    "query": "/* Pregunta demo */\n\nMATCH (n) RETURN n",
                    "result": [{"total": 1}],
                    "evaluation": {"status": "pass", "row_count": 1, "notes": []},
                }
            ]
        )
        with TemporaryDirectory() as tmp_dir:
            json_path = Path(tmp_dir) / "evaluation.json"
            markdown_path = Path(tmp_dir) / "evaluation.md"

            write_json(json_path, report)
            write_markdown(markdown_path, report)

            self.assertIn('"total_questions": 1', json_path.read_text(encoding="utf-8"))
            self.assertIn("```cypher", markdown_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
