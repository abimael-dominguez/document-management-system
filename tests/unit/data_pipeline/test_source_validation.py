import copy
import json
import unittest
from pathlib import Path

from data_pipeline.application.services.source_validator import validate_source_payload


SOURCE_V2_PATH = Path("data/input/source_dummy_sample_v2.json")


class SourceValidationTest(unittest.TestCase):
    def load_source(self):
        return json.loads(SOURCE_V2_PATH.read_text(encoding="utf-8"))

    def test_v2_source_json_is_valid(self):
        result = validate_source_payload(self.load_source())

        self.assertTrue(result.ok, result.errors)

    def test_allows_missing_optional_extended_metadata(self):
        payload = self.load_source()
        for field_name in [
            "lifecycle_status",
            "legal_hold",
            "is_externally_visible",
            "review_required",
            "source_system",
            "source_path",
            "encryption_method",
            "tags",
            "metadata_extra",
        ]:
            payload["documents"][0].pop(field_name, None)

        result = validate_source_payload(payload)

        self.assertTrue(result.ok, result.errors)

    def test_rejects_created_at_after_last_modified_at(self):
        payload = self.load_source()
        payload["documents"][0]["created_at"] = "2026-05-14T00:00:00"
        payload["documents"][0]["last_modified_at"] = "2025-09-02T00:00:00"

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("created_at must be earlier than or equal" in error for error in result.errors))

    def test_rejects_unknown_document_field_typo(self):
        payload = self.load_source()
        payload["documents"][0]["sensitivty_level"] = "Internal"

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("sensitivty_level" in error for error in result.errors))

    def test_rejects_duplicate_document_ids(self):
        payload = self.load_source()
        duplicate_doc = copy.deepcopy(payload["documents"][0])
        duplicate_doc["file_name"] = "duplicate_file_name.pdf"
        payload["documents"].append(duplicate_doc)

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("documents[].doc_id contains duplicate value" in error for error in result.errors))

    def test_rejects_reference_to_unknown_document(self):
        payload = self.load_source()
        payload["documents"][0]["references"] = ["DOC_DOES_NOT_EXIST"]

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("references unknown doc_id" in error for error in result.errors))

    def test_rejects_out_of_catalog_domain_when_not_placeholder(self):
        payload = self.load_source()
        payload["documents"][0]["domain"] = {
            "domain_id": "DOM_NOT_IN_CATALOG",
            "domain_name": "No catalogado",
        }

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("domain.domain_id has value outside catalog" in error for error in result.errors))

    def test_rejects_person_organization_outside_catalog(self):
        payload = self.load_source()
        payload["persons"]["P007"]["organization_unit"] = "CHANNEL ARCHITECTURE & SAAS"
        payload["persons"]["P007"]["organization_subunit"] = "DemoBank MEXICO S.A."

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("persons[P007].organization_unit" in error for error in result.errors))

    def test_rejects_org_access_policy_outside_catalog_level(self):
        payload = self.load_source()
        payload["documents"][0]["org_access_policies"] = [
            {"org_id": "CHANNEL ARCHITECTURE & SAAS", "org_level": "unit", "policy": "DENY"}
        ]

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("org_access_policies[0].org_id" in error for error in result.errors))

    def test_rejects_unknown_review_vote_value(self):
        payload = self.load_source()
        payload["documents"][0]["reviews"][0]["votes"][0].pop("is_helpful", None)
        payload["documents"][0]["reviews"][0]["votes"][0]["vote_value"] = "MAYBE"

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("must resolve to HELPFUL or NOT_HELPFUL" in error for error in result.errors))

    def test_rejects_extended_metadata_outside_catalogs(self):
        payload = self.load_source()
        payload["documents"][0]["lifecycle_status"] = "STALE"
        payload["documents"][1]["source_system"] = "DROPBOX"
        payload["documents"][2]["encryption_method"] = "ROT13"

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("lifecycle_status has value outside catalog" in error for error in result.errors))
        self.assertTrue(any("source_system has value outside catalog" in error for error in result.errors))
        self.assertTrue(any("encryption_method has value outside catalog" in error for error in result.errors))

    def test_rejects_empty_tag_values(self):
        payload = self.load_source()
        payload["documents"][0]["tags"] = ["audit", ""]

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("tags[1] must be a non-empty string" in error for error in result.errors))

    def test_rejects_non_boolean_lifecycle_flags(self):
        payload = self.load_source()
        payload["documents"][0]["legal_hold"] = "maybe"

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("legal_hold must be boolean-like" in error for error in result.errors))

    def test_rejects_non_object_metadata_extra(self):
        payload = self.load_source()
        payload["documents"][0]["metadata_extra"] = ["source_content_id"]

        result = validate_source_payload(payload)

        self.assertFalse(result.ok)
        self.assertTrue(any("metadata_extra" in error for error in result.errors))


if __name__ == "__main__":
    unittest.main()
