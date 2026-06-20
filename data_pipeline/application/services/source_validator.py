"""Validation rules for Bindex source JSON files."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from data_pipeline.application.dtos.source_dataset import SourceDataset, validate_source_contract


ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_CATALOGS_DIR = ROOT_DIR / "data" / "input" / "catalogs"
PLACEHOLDERS = {"", "TBD", "DOM_TBD", "DEP_TBD", "P_RESPONSABLE_TBD"}


@dataclass
class SourceValidationResult:
    path: Path | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def raise_for_errors(self) -> None:
        if self.errors:
            location = f" in {self.path}" if self.path else ""
            formatted = "\n".join(f"- {error}" for error in self.errors)
            raise ValueError(f"Invalid Bindex source JSON{location}:\n{formatted}")


@dataclass(frozen=True)
class OrganizationCatalog:
    areas: set[str]
    area_unit_pairs: set[tuple[str, str]]
    area_unit_subunit_triples: set[tuple[str, str, str]]

    def values_for_level(self, level: str) -> set[str]:
        if level == "area":
            return self.areas
        if level == "unit":
            return {unit for _, unit in self.area_unit_pairs if unit}
        if level == "subunit":
            return {subunit for _, _, subunit in self.area_unit_subunit_triples if subunit}
        return set()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def enabled_catalog_values(catalogs_dir: Path, filename: str, key: str) -> set[str]:
    payload = load_json(catalogs_dir / filename)
    return {
        str(item[key])
        for item in payload.get("values", [])
        if item.get("enabled", True) and item.get(key)
    }


def organization_catalog(catalogs_dir: Path) -> OrganizationCatalog:
    payload = load_json(catalogs_dir / "catalog-organization-area-unit-subunit.json")
    areas: set[str] = set()
    area_unit_pairs: set[tuple[str, str]] = set()
    area_unit_subunit_triples: set[tuple[str, str, str]] = set()

    def walk(node: dict[str, Any], area: str = "", unit: str = "") -> None:
        current_area = str(node.get("organization_area") or area)
        current_unit = str(node.get("organization_unit") or unit)
        current_subunit = str(node.get("organization_subunit") or "")

        if current_area:
            areas.add(current_area)
        if current_area and current_unit:
            area_unit_pairs.add((current_area, current_unit))
        if current_area and current_unit and current_subunit:
            area_unit_subunit_triples.add((current_area, current_unit, current_subunit))

        for child in node.get("subordinates", []):
            walk(child, current_area, current_unit)

    for root in payload.get("catalog_departments", []):
        walk(root)

    return OrganizationCatalog(
        areas=areas,
        area_unit_pairs=area_unit_pairs,
        area_unit_subunit_triples=area_unit_subunit_triples,
    )


def validate_source_file(
    source_path: Path,
    catalogs_dir: Path = DEFAULT_CATALOGS_DIR,
) -> SourceValidationResult:
    """Validate a source JSON file against schema, catalogs, and references."""

    result = SourceValidationResult(path=source_path)
    try:
        payload = load_json(source_path)
    except json.JSONDecodeError as exc:
        result.errors.append(f"JSON syntax error at line {exc.lineno}, column {exc.colno}: {exc.msg}")
        return result

    return validate_source_payload(payload, catalogs_dir=catalogs_dir, path=source_path)


def validate_source_payload(
    payload: dict[str, Any],
    catalogs_dir: Path = DEFAULT_CATALOGS_DIR,
    path: Path | None = None,
) -> SourceValidationResult:
    """Validate an in-memory source payload with the same rules as a file."""

    result = SourceValidationResult(path=path)
    try:
        source = validate_source_contract(payload)
    except ValidationError as exc:
        for error in exc.errors():
            loc = ".".join(str(part) for part in error.get("loc", ()))
            message = error.get("msg", "invalid value")
            result.errors.append(f"{loc}: {message}")
        return result

    result.errors.extend(validate_business_rules(source, catalogs_dir))
    return result


def validate_business_rules(source: SourceDataset, catalogs_dir: Path) -> list[str]:
    """Validate catalog values, references, access rules, and metadata extension fields."""

    errors: list[str] = []
    doc_ids = [doc.doc_id for doc in source.documents]
    doc_id_set = set(doc_ids)
    file_names = [doc.file_name for doc in source.documents]

    errors.extend(duplicates_as_errors(doc_ids, "documents[].doc_id"))
    errors.extend(duplicates_as_errors(file_names, "documents[].file_name"))

    catalogs = {
        "domains": enabled_catalog_values(catalogs_dir, "catalog_domains.json", "domain_id"),
        "departments": enabled_catalog_values(catalogs_dir, "catalog_departments.json", "dept_id"),
        "sensitivities": enabled_catalog_values(catalogs_dir, "catalog_sensitivity_levels.json", "code"),
        "compliance": enabled_catalog_values(catalogs_dir, "catalog_compliance_policies.json", "code"),
        "access_levels": enabled_catalog_values(catalogs_dir, "catalog_access_levels.json", "code"),
        "override_types": enabled_catalog_values(catalogs_dir, "catalog_access_override_types.json", "code"),
        "file_types": enabled_catalog_values(catalogs_dir, "catalog_file_types.json", "code"),
        "languages": enabled_catalog_values(catalogs_dir, "catalog_languages.json", "code"),
        "lifecycle_statuses": enabled_catalog_values(
            catalogs_dir,
            "catalog_document_lifecycle_statuses.json",
            "code",
        ),
        "source_systems": enabled_catalog_values(catalogs_dir, "catalog_source_systems.json", "code"),
        "encryption_methods": enabled_catalog_values(catalogs_dir, "catalog_encryption_methods.json", "code"),
    }
    org_catalog = organization_catalog(catalogs_dir)

    for person_id, organization in source.persons.items():
        validate_person_organization(errors, f"persons[{person_id}]", organization, org_catalog)

    for doc in source.documents:
        prefix = f"documents[{doc.doc_id}]"
        require_catalog_value(errors, f"{prefix}.file_type", doc.file_type, catalogs["file_types"])
        require_catalog_value(errors, f"{prefix}.language", doc.language, catalogs["languages"])
        require_catalog_value(errors, f"{prefix}.domain.domain_id", doc.domain.domain_id, catalogs["domains"])
        require_catalog_value(errors, f"{prefix}.department.dept_id", doc.department.dept_id, catalogs["departments"])
        require_catalog_value(errors, f"{prefix}.sensitivity_level", doc.sensitivity_level, catalogs["sensitivities"])
        require_catalog_value(errors, f"{prefix}.compliance_policy", doc.compliance_policy, catalogs["compliance"])
        require_optional_catalog_value(
            errors,
            f"{prefix}.lifecycle_status",
            doc.lifecycle_status,
            catalogs["lifecycle_statuses"],
        )
        require_optional_catalog_value(errors, f"{prefix}.source_system", doc.source_system, catalogs["source_systems"])
        require_optional_catalog_value(
            errors,
            f"{prefix}.encryption_method",
            doc.encryption_method,
            catalogs["encryption_methods"],
        )
        require_optional_bool_like(errors, f"{prefix}.legal_hold", doc.legal_hold)
        require_optional_bool_like(errors, f"{prefix}.is_externally_visible", doc.is_externally_visible)
        require_optional_bool_like(errors, f"{prefix}.review_required", doc.review_required)
        require_created_not_after_modified(errors, prefix, doc.created_at, doc.last_modified_at)
        require_score(errors, f"{prefix}.title_content_match_score", doc.title_content_match_score)
        require_non_negative_int(errors, f"{prefix}.retention_days_remaining", doc.retention_days_remaining)
        require_string_list(errors, f"{prefix}.tags", doc.tags)

        if doc.previous_version and doc.previous_version not in doc_id_set:
            errors.append(f"{prefix}.previous_version references unknown doc_id: {doc.previous_version}")
        if doc.previous_version == doc.doc_id:
            errors.append(f"{prefix}.previous_version cannot reference itself")
        for ref_id in doc.references:
            if ref_id not in doc_id_set:
                errors.append(f"{prefix}.references references unknown doc_id: {ref_id}")

        for index, access in enumerate(doc.access):
            require_catalog_value(
                errors,
                f"{prefix}.access[{index}].access_level",
                access.access_level,
                catalogs["access_levels"],
                allow_placeholder=False,
            )

        for index, policy in enumerate(doc.org_access_policies):
            if policy.org_level not in {"area", "unit", "subunit"}:
                errors.append(f"{prefix}.org_access_policies[{index}].org_level must be area, unit or subunit")
            elif policy.org_id not in org_catalog.values_for_level(policy.org_level):
                errors.append(
                    f"{prefix}.org_access_policies[{index}].org_id has value outside "
                    f"organization catalog for level {policy.org_level}: {policy.org_id}"
                )
            if policy.policy not in {"ALLOW", "DENY"}:
                errors.append(f"{prefix}.org_access_policies[{index}].policy must be ALLOW or DENY")

        review_ids = [review.review_id for review in doc.reviews]
        errors.extend(duplicates_as_errors(review_ids, f"{prefix}.reviews[].review_id"))
        for review in doc.reviews:
            require_score(errors, f"{prefix}.reviews[{review.review_id}].rating", review.rating, minimum=0, maximum=5)
            vote_pairs = [(vote.voter.person_id, review.review_id) for vote in review.votes]
            errors.extend(duplicates_as_errors(vote_pairs, f"{prefix}.reviews[{review.review_id}].votes voter+review"))
            for vote in review.votes:
                normalized_vote = normalized_review_vote_value(
                    vote.vote_value if vote.vote_value is not None else vote.is_helpful
                )
                if not normalized_vote:
                    errors.append(
                        f"{prefix}.reviews[{review.review_id}].votes[{vote.vote_id}].vote_value "
                        "must resolve to HELPFUL or NOT_HELPFUL"
                    )

    for index, override in enumerate(source.access_overrides):
        prefix = f"access_overrides[{index}]"
        if override.doc_id not in doc_id_set:
            errors.append(f"{prefix}.doc_id references unknown doc_id: {override.doc_id}")
        require_catalog_value(
            errors,
            f"{prefix}.override_type",
            override.override_type,
            catalogs["override_types"],
            allow_placeholder=False,
        )
        require_catalog_value(
            errors,
            f"{prefix}.access_level",
            override.access_level,
            catalogs["access_levels"],
            allow_placeholder=False,
        )

    return errors


def validate_person_organization(
    errors: list[str],
    prefix: str,
    organization: Any,
    org_catalog: OrganizationCatalog,
) -> None:
    area = organization.organization_area
    unit = organization.organization_unit
    subunit = organization.organization_subunit

    if not area:
        errors.append(f"{prefix}.organization_area is required")
        return
    if area not in org_catalog.areas:
        errors.append(f"{prefix}.organization_area has value outside organization catalog: {area}")
        return
    if unit and (area, unit) not in org_catalog.area_unit_pairs:
        errors.append(
            f"{prefix}.organization_unit has value outside organization catalog for area {area}: {unit}"
        )
    if subunit and not unit:
        errors.append(f"{prefix}.organization_subunit requires organization_unit")
        return
    if subunit and (area, unit, subunit) not in org_catalog.area_unit_subunit_triples:
        errors.append(
            f"{prefix}.organization_subunit has value outside organization catalog "
            f"for area {area} and unit {unit}: {subunit}"
        )


def duplicates_as_errors(values: list[Any], field_name: str) -> list[str]:
    seen: set[Any] = set()
    duplicates: set[Any] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return [f"{field_name} contains duplicate value: {value}" for value in sorted(duplicates)]


def require_catalog_value(
    errors: list[str],
    field_name: str,
    value: str,
    allowed_values: set[str],
    allow_placeholder: bool = True,
) -> None:
    if allow_placeholder and value in PLACEHOLDERS:
        return
    if value not in allowed_values:
        errors.append(f"{field_name} has value outside catalog: {value}")


def require_optional_catalog_value(
    errors: list[str],
    field_name: str,
    value: str | None,
    allowed_values: set[str],
) -> None:
    if value is None:
        return
    require_catalog_value(errors, field_name, value, allowed_values)


def require_string_list(errors: list[str], field_name: str, values: list[Any]) -> None:
    for index, value in enumerate(values):
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field_name}[{index}] must be a non-empty string")


def require_optional_bool_like(errors: list[str], field_name: str, value: Any) -> None:
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, str) and value.strip().lower() in {"true", "false", "1", "0", "yes", "no", "y", "n"}:
        return
    errors.append(f"{field_name} must be boolean-like")


def require_score(
    errors: list[str],
    field_name: str,
    value: str | float | int,
    minimum: float = 0.0,
    maximum: float = 1.0,
) -> None:
    if value == "":
        return
    try:
        numeric_value = float(value)
    except (TypeError, ValueError):
        errors.append(f"{field_name} must be numeric")
        return
    if numeric_value < minimum or numeric_value > maximum:
        errors.append(f"{field_name} must be between {minimum} and {maximum}")


def require_non_negative_int(errors: list[str], field_name: str, value: str | int) -> None:
    if value == "":
        return
    try:
        int_value = int(str(value))
    except (TypeError, ValueError):
        errors.append(f"{field_name} must be an integer")
        return
    if int_value < 0:
        errors.append(f"{field_name} must be greater than or equal to 0")


def require_created_not_after_modified(
    errors: list[str],
    prefix: str,
    created_at: str,
    last_modified_at: str,
) -> None:
    created = parse_iso_datetime(errors, f"{prefix}.created_at", created_at)
    last_modified = parse_iso_datetime(errors, f"{prefix}.last_modified_at", last_modified_at)
    if created is None or last_modified is None:
        return
    if created > last_modified:
        errors.append(f"{prefix}.created_at must be earlier than or equal to last_modified_at")


def parse_iso_datetime(errors: list[str], field_name: str, value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        errors.append(f"{field_name} must be an ISO 8601 datetime")
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalized_review_vote_value(value: str | bool | None) -> str:
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes", "y", "helpful"}:
        return "HELPFUL"
    if normalized in {"false", "0", "no", "n", "not_helpful"}:
        return "NOT_HELPFUL"
    return ""
