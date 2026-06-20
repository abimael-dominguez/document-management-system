import json
import tempfile
import unittest
from pathlib import Path

from data_pipeline.application.services.source_validator import validate_source_payload
from tooling.extract_txts_metadata_with_llm import (
    build_v2_source,
    iter_txt_files,
    load_catalogs,
    next_doc_number,
)


class ExtractTxtsMetadataWithLlmTest(unittest.TestCase):
    def test_iter_txt_files_ignores_non_txt_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            txts_dir = Path(tmp)
            folder = txts_dir / "Credito Automotriz"
            folder.mkdir()
            (folder / ".DS_Store").write_text("noise", encoding="utf-8")
            (folder / "README.md").write_text("noise", encoding="utf-8")
            (folder / "TCR_CreditoAuto_MotosRecreativas_20231222_v23.txt").write_text(
                "Crédito automotriz DemoBank\nMotos Recreativas\nDescripción\nTexto demo.",
                encoding="utf-8",
            )

            files = iter_txt_files(txts_dir)

        self.assertEqual([path.name for path in files], ["TCR_CreditoAuto_MotosRecreativas_20231222_v23.txt"])

    def test_next_doc_number_continues_after_existing_doc_ids(self):
        self.assertEqual(
            next_doc_number(
                [
                    {"doc_id": "DOC001"},
                    {"doc_id": "DOC021"},
                    {"doc_id": "not-a-doc"},
                ]
            ),
            22,
        )

    def test_build_v2_preserves_existing_documents_and_maps_peer_domains(self):
        catalogs = load_catalogs()
        source = {
            "version": "bindex.v1",
            "persons": {},
            "access_overrides": [],
            "documents": [{"doc_id": "DOC021", "file_name": "existing.pdf"}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            txts_dir = Path(tmp)
            auto_dir = txts_dir / "Credito Automotriz"
            card_dir = txts_dir / "Tarjetas de Crédito"
            auto_dir.mkdir()
            card_dir.mkdir()
            (auto_dir / "TCR_CreditoAutomotriz_HondaFinance_20231222_v23.txt").write_text(
                "Crédito automotriz DemoBank\nPersona Física\nHonda Finance\nDescripción\n"
                "Crédito con enganche, seguro de daños, seguro de vida y requisitos.",
                encoding="utf-8",
            )
            (card_dir / "TCR-Platinum-20251111.txt").write_text(
                "Tarjeta Platinum DemoBank\n# Descripción\nTarjeta de crédito con recompensas, pagos, "
                "reporte de robo o extravío y canales digitales.",
                encoding="utf-8",
            )

            v2_source, result = build_v2_source(
                source,
                txts_dir=txts_dir,
                catalogs=catalogs,
                llm_mode="off",
            )

        self.assertEqual(result.added_documents, 2)
        self.assertEqual(v2_source["documents"][0]["file_name"], "existing.pdf")
        self.assertEqual(v2_source["documents"][1]["doc_id"], "DOC022")
        self.assertEqual(v2_source["documents"][1]["domain"]["domain_id"], "DOM_CREDITO_AUTO")
        self.assertEqual(v2_source["documents"][2]["domain"]["domain_id"], "DOM_TARJETAS_TDC")

    def test_generated_source_validates_against_contract_and_catalogs(self):
        catalogs = load_catalogs()
        source = {
            "version": "bindex.v1",
            "persons": {},
            "access_overrides": [],
            "documents": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            txts_dir = Path(tmp)
            card_dir = txts_dir / "Tarjetas de Crédito"
            card_dir.mkdir()
            (card_dir / "TCR-Infinite-20251111.txt").write_text(
                "Tarjeta Infinite DemoBank\n# Descripción\nTarjeta de crédito para clientes patrimoniales "
                "con recompensas, pagos, seguridad, pasaporte y comprobante de ingresos.",
                encoding="utf-8",
            )

            v2_source, _ = build_v2_source(
                source,
                txts_dir=txts_dir,
                catalogs=catalogs,
                llm_mode="off",
            )

        result = validate_source_payload(v2_source)

        self.assertTrue(result.ok, json.dumps(result.errors, ensure_ascii=False))
        self.assertEqual(v2_source["documents"][0]["file_type"], "TXT")
        self.assertEqual(v2_source["documents"][0]["compliance_policy"], "PCI-DSS")
        self.assertEqual(v2_source["access_overrides"][0]["doc_id"], v2_source["documents"][0]["doc_id"])


if __name__ == "__main__":
    unittest.main()
