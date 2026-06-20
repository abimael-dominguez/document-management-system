import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from tooling.extract_pdf_metadata_with_llm import (
    Catalogs,
    build_prompt,
    default_draft_path_for_source,
    enrich_source,
    match_pdfs_to_documents,
    override_source_with_backup,
    sanitize_metadata_update,
    write_draft,
)


class ExtractPdfMetadataWithLlmTest(unittest.TestCase):
    def setUp(self):
        self.catalogs = Catalogs(
            domains={
                "DOM_CONSUMO": {
                    "domain_id": "DOM_CONSUMO",
                    "domain_name": "Consumo",
                    "enabled": True,
                }
            },
            sensitivities={
                "Internal": {
                    "code": "Internal",
                    "name": "Interna",
                    "enabled": True,
                }
            },
            compliance_policies={
                "LFPDPPP-MX": {
                    "code": "LFPDPPP-MX",
                    "name": "Ley Federal de Protección de Datos Personales",
                    "enabled": True,
                }
            },
        )
        self.doc = {
            "doc_id": "DOC001",
            "file_name": "known.pdf",
            "abstract": "Resumen anterior",
            "sensitivity_level": "",
            "compliance_policy": "",
            "domain": {"domain_id": "DOM_TBD", "domain_name": "TBD"},
            "topics": [{"topic_id": "TOP_OLD", "topic_name": "Old"}],
            "version": "",
            "marked_for_deletion": "",
            "retention_days_remaining": "",
            "title_content_match_score": "",
            "has_pii": "False",
            "is_scanned": "False",
        }

    def test_filters_pdfs_not_present_in_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdfs_dir = Path(tmp)
            (pdfs_dir / "known.pdf").write_bytes(b"%PDF-1.4")
            (pdfs_dir / "unknown.pdf").write_bytes(b"%PDF-1.4")

            matched, skipped = match_pdfs_to_documents(
                {"documents": [self.doc]},
                pdfs_dir,
            )

        self.assertEqual([pdf.name for _, pdf in matched], ["known.pdf"])
        self.assertEqual([pdf.name for pdf in skipped], ["unknown.pdf"])

    def test_rejects_out_of_catalog_values_and_reports_them(self):
        proposed = {
            "abstract": "Nuevo resumen curado para el documento.",
            "sensitivity_level": "TopSecret",
            "compliance_policy": "UNKNOWN-POLICY",
            "domain": {"domain_id": "DOM_DIGITAL_NEW", "domain_name": "Digital"},
        }

        updated, result = sanitize_metadata_update(self.doc, proposed, self.catalogs)

        self.assertEqual(updated["sensitivity_level"], "")
        self.assertEqual(updated["compliance_policy"], "")
        self.assertEqual(updated["domain"], {"domain_id": "DOM_TBD", "domain_name": "TBD"})
        self.assertIn("domain: DOM_DIGITAL_NEW", result.other_proposed_values)
        self.assertTrue(any("not in catalog" in warning for warning in result.warnings))

    def test_generates_draft_without_modifying_source_file(self):
        source = {"documents": [self.doc]}
        enriched = {"documents": [{**self.doc, "abstract": "Draft"}]}

        with tempfile.TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "source.json"
            draft_path = Path(tmp) / "draft.json"
            source_path.write_text(json.dumps(source), encoding="utf-8")

            write_draft(enriched, draft_path)

            self.assertEqual(json.loads(source_path.read_text(encoding="utf-8")), source)
            self.assertEqual(json.loads(draft_path.read_text(encoding="utf-8")), enriched)

    def test_default_draft_path_uses_new_suffix_next_to_source(self):
        source_path = Path("data/input/source_dummy_sample.json")

        draft_path = default_draft_path_for_source(source_path)

        self.assertEqual(draft_path, Path("data/input/source_dummy_sample__new.json"))

    def test_prompt_uses_generic_banking_summary_instructions(self):
        prompt = build_prompt(self.doc, self.catalogs)

        self.assertIn("preview de búsqueda documental", prompt)
        self.assertIn("clientes generales/banca comercial", prompt)
        self.assertIn("clientes enterprise", prompt)
        self.assertIn("personal interno", prompt)
        self.assertIn("comercial, política/proceso o técnico", prompt)
        self.assertIn("No menciones GraphRAG", prompt)

    def test_override_updates_source_and_creates_backup(self):
        source = {"documents": [self.doc]}
        enriched = {"documents": [{**self.doc, "abstract": "Overridden"}]}

        with tempfile.TemporaryDirectory() as tmp:
            source_path = Path(tmp) / "source.json"
            backup_path = Path(tmp) / "backup.json"
            source_path.write_text(json.dumps(source), encoding="utf-8")

            override_source_with_backup(source_path, enriched, backup_path)

            self.assertEqual(json.loads(source_path.read_text(encoding="utf-8")), enriched)
            self.assertEqual(json.loads(backup_path.read_text(encoding="utf-8")), source)

    def test_enrichment_keeps_valid_json_structure(self):
        def fake_enricher(_pdf_path, _doc, _catalogs, _model):
            return {
                "abstract": "Resumen orientado a GraphRAG sobre el alcance y riesgos del documento.",
                "sensitivity_level": "Internal",
                "compliance_policy": "LFPDPPP-MX",
                "domain": {"domain_id": "DOM_CONSUMO", "domain_name": "Consumo"},
                "topics": [{"topic_id": "TOP_CUENTAS", "topic_name": "Cuentas"}],
                "version": "v1",
                "marked_for_deletion": False,
                "retention_days_remaining": 365,
                "title_content_match_score": 0.91,
                "has_pii": True,
                "is_scanned": False,
                "other_proposed_values": [],
                "warnings": [],
            }

        with tempfile.TemporaryDirectory() as tmp:
            pdfs_dir = Path(tmp)
            (pdfs_dir / "known.pdf").write_bytes(b"%PDF-1.4")
            with redirect_stdout(StringIO()):
                enriched, results, skipped = enrich_source(
                    {"documents": [self.doc]},
                    pdfs_dir,
                    self.catalogs,
                    "test-model",
                    enricher=fake_enricher,
                )

            encoded = json.dumps(enriched)
            decoded = json.loads(encoded)

        self.assertFalse(skipped)
        self.assertEqual(results[0].status, "updated")
        self.assertEqual(decoded["documents"][0]["domain"]["domain_id"], "DOM_CONSUMO")


if __name__ == "__main__":
    unittest.main()
