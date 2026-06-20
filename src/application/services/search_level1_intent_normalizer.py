"""Catalog-backed intent normalization for Search Level 1."""

from __future__ import annotations

import unicodedata

from src.application.dtos.catalog_context_dto import CatalogContextDto
from src.application.dtos.search_intent_dto import SearchCapabilityFiltersDto, SearchIntentDto


class SearchLevel1IntentNormalizer:
    """Normalize model-produced intents and user chip filters against catalogs."""

    def normalize_intent(
        self,
        intent: SearchIntentDto,
        catalog: CatalogContextDto,
    ) -> SearchIntentDto:
        """Return a catalog-normalized intent without executing search logic."""

        topic_lookup = self._topic_lookup(catalog)
        normalized_topics = []
        for topic in intent.filters.topics:
            normalized_topic = self._normalize_catalog_value(topic, topic_lookup)
            if normalized_topic and normalized_topic not in normalized_topics:
                normalized_topics.append(normalized_topic)
        tag_lookup = self._tag_lookup(catalog)
        normalized_tags = []
        for tag in intent.filters.tags:
            normalized_tag = self._normalize_catalog_value(tag, tag_lookup)
            if normalized_tag and normalized_tag not in normalized_tags:
                normalized_tags.append(normalized_tag)
        normalized_group_by = self._normalize_group_by(intent.group_by) or self._group_by_from_intent_alias(
            intent.intent
        )
        normalized_operation = self._normalize_operation(intent.operation, normalized_group_by)
        if normalized_operation == "coverage":
            normalized_group_by = None
        elif normalized_operation == "top" and not normalized_group_by:
            normalized_group_by = "topic"
        domain_lookup = self._domain_lookup(catalog)
        collection_lookup = self._collection_lookup(catalog)
        sensitivity_lookup = self._sensitivity_lookup(catalog)
        compliance_policy_lookup = self._compliance_policy_lookup(catalog)
        lifecycle_status_lookup = self._lifecycle_status_lookup(catalog)
        source_system_lookup = self._source_system_lookup(catalog)
        encryption_method_lookup = self._encryption_method_lookup(catalog)
        normalized_domains = self._normalize_filter_values(intent.filters.domain, intent.filters.domains, domain_lookup)
        normalized_collections = self._normalize_filter_values(
            intent.filters.collection,
            intent.filters.collections,
            collection_lookup,
        )
        normalized_sensitivity_levels = self._normalize_filter_values(
            intent.filters.sensitivity_level,
            intent.filters.sensitivity_levels,
            sensitivity_lookup,
        )
        normalized_file_types = (
            []
            if normalized_group_by == "file_type"
            else self._normalize_file_type_values(intent.filters.file_type, intent.filters.file_types)
        )
        normalized_compliance_policies = self._normalize_filter_values(
            intent.filters.compliance_policy,
            intent.filters.compliance_policies,
            compliance_policy_lookup,
        )
        normalized_lifecycle_statuses = self._normalize_filter_values(
            intent.filters.lifecycle_status,
            intent.filters.lifecycle_statuses,
            lifecycle_status_lookup,
        )
        normalized_source_systems = self._normalize_filter_values(
            intent.filters.source_system,
            intent.filters.source_systems,
            source_system_lookup,
        )
        normalized_encryption_methods = self._normalize_filter_values(
            intent.filters.encryption_method,
            intent.filters.encryption_methods,
            encryption_method_lookup,
        )
        normalized_filters = SearchCapabilityFiltersDto(
            topics=normalized_topics,
            domain=self.first_or_none(normalized_domains),
            domains=normalized_domains,
            collection=self.first_or_none(normalized_collections),
            collections=normalized_collections,
            sensitivity_level=self.first_or_none(normalized_sensitivity_levels),
            sensitivity_levels=normalized_sensitivity_levels,
            file_type=self.first_or_none(normalized_file_types),
            file_types=normalized_file_types,
            compliance_policy=self.first_or_none(normalized_compliance_policies),
            compliance_policies=normalized_compliance_policies,
            lifecycle_status=self.first_or_none(normalized_lifecycle_statuses),
            lifecycle_statuses=normalized_lifecycle_statuses,
            source_system=self.first_or_none(normalized_source_systems),
            source_systems=normalized_source_systems,
            encryption_method=self.first_or_none(normalized_encryption_methods),
            encryption_methods=normalized_encryption_methods,
            tags=normalized_tags,
            legal_hold=intent.filters.legal_hold,
            is_externally_visible=intent.filters.is_externally_visible,
            review_required=intent.filters.review_required,
            free_text=self.blank_to_none(intent.filters.free_text),
        )

        return intent.model_copy(
            update={
                "intent": self._normalize_catalog_value(intent.intent, self._intent_lookup(catalog))
                or intent.intent,
                "operation": self._normalize_operation(intent.operation, normalized_group_by),
                "group_by": normalized_group_by,
                "filters": normalized_filters,
                "doc_id": self._normalize_doc_id(intent.doc_id),
                "review_query": self.blank_to_none(intent.review_query),
            }
        )

    def enrich_from_prompt(
        self,
        intent: SearchIntentDto,
        catalog: CatalogContextDto,
        prompt: str,
    ) -> SearchIntentDto:
        """Add catalog values found deterministically in the raw user prompt."""

        prompt_topics = self._catalog_values_in_prompt(prompt, self._topic_lookup(catalog))
        prompt_domain = self._first_catalog_value_in_prompt(prompt, self._domain_lookup(catalog))
        prompt_domain_alias = self._domain_alias_in_prompt(prompt, catalog)
        prompt_collection = self._first_catalog_value_in_prompt(prompt, self._collection_lookup(catalog))
        prompt_sensitivity = self._first_catalog_value_in_prompt(prompt, self._sensitivity_lookup(catalog))
        prompt_compliance_policy = self._first_catalog_value_in_prompt(prompt, self._compliance_policy_lookup(catalog))
        prompt_lifecycle_status = self._first_catalog_value_in_prompt(prompt, self._lifecycle_status_lookup(catalog))
        prompt_source_system = self._first_catalog_value_in_prompt(prompt, self._source_system_lookup(catalog))
        prompt_encryption_method = self._first_catalog_value_in_prompt(prompt, self._encryption_method_lookup(catalog))
        prompt_tags = self._catalog_values_in_prompt(prompt, self._tag_lookup(catalog))
        prompt_file_type = self._file_type_in_prompt(prompt)
        enriched_topics = list(intent.filters.topics)
        for topic in prompt_topics:
            if topic not in enriched_topics:
                enriched_topics.append(topic)
        enriched_tags = list(intent.filters.tags)
        for tag in prompt_tags:
            if tag not in enriched_tags:
                enriched_tags.append(tag)
        enriched_filters = intent.filters.model_copy(
            update={
                "topics": enriched_topics,
                "tags": enriched_tags,
                "domain": prompt_domain or intent.filters.domain or prompt_domain_alias,
                "collection": prompt_collection or intent.filters.collection,
                "sensitivity_level": intent.filters.sensitivity_level
                if not prompt_sensitivity
                else prompt_sensitivity,
                "file_type": intent.filters.file_type
                or (prompt_file_type if intent.group_by != "file_type" else None),
                "compliance_policy": intent.filters.compliance_policy
                if not prompt_compliance_policy
                else prompt_compliance_policy,
                "lifecycle_status": intent.filters.lifecycle_status
                if not prompt_lifecycle_status
                else prompt_lifecycle_status,
                "source_system": intent.filters.source_system if not prompt_source_system else prompt_source_system,
                "encryption_method": intent.filters.encryption_method
                if not prompt_encryption_method
                else prompt_encryption_method,
            }
        )

        return intent.model_copy(update={"filters": enriched_filters})

    def apply_explicit_filters(
        self,
        intent: SearchIntentDto,
        *,
        explicit_filters: SearchCapabilityFiltersDto,
        filter_mode: str,
    ) -> SearchIntentDto:
        """Apply user-selected filter chips before final catalog validation.

        merge adds chips to the inferred intent. replace treats the visible
        chip set as authoritative after the user edits detected filters.
        """

        current = intent.filters
        if filter_mode == "replace":
            domains = self.dedupe_values([explicit_filters.domain, *explicit_filters.domains])
            collections = self.dedupe_values([explicit_filters.collection, *explicit_filters.collections])
            sensitivity_levels = self.dedupe_values(
                [explicit_filters.sensitivity_level, *explicit_filters.sensitivity_levels]
            )
            file_types = self.dedupe_values([explicit_filters.file_type, *explicit_filters.file_types])
            compliance_policies = self.dedupe_values(
                [explicit_filters.compliance_policy, *explicit_filters.compliance_policies]
            )
            lifecycle_statuses = self.dedupe_values(
                [explicit_filters.lifecycle_status, *explicit_filters.lifecycle_statuses]
            )
            source_systems = self.dedupe_values([explicit_filters.source_system, *explicit_filters.source_systems])
            encryption_methods = self.dedupe_values(
                [explicit_filters.encryption_method, *explicit_filters.encryption_methods]
            )
            next_filters = SearchCapabilityFiltersDto(
                topics=self.dedupe_values(explicit_filters.topics),
                domain=self.first_or_none(domains),
                domains=domains,
                collection=self.first_or_none(collections),
                collections=collections,
                sensitivity_level=self.first_or_none(sensitivity_levels),
                sensitivity_levels=sensitivity_levels,
                file_type=self.first_or_none(file_types),
                file_types=file_types,
                compliance_policy=self.first_or_none(compliance_policies),
                compliance_policies=compliance_policies,
                lifecycle_status=self.first_or_none(lifecycle_statuses),
                lifecycle_statuses=lifecycle_statuses,
                source_system=self.first_or_none(source_systems),
                source_systems=source_systems,
                encryption_method=self.first_or_none(encryption_methods),
                encryption_methods=encryption_methods,
                tags=self.dedupe_values(explicit_filters.tags),
                legal_hold=explicit_filters.legal_hold,
                is_externally_visible=explicit_filters.is_externally_visible,
                review_required=explicit_filters.review_required,
                free_text=self.blank_to_none(explicit_filters.free_text) or current.free_text,
            )
            return intent.model_copy(update={"filters": next_filters})

        merged_topics = self.dedupe_values([*current.topics, *explicit_filters.topics])
        merged_tags = self.dedupe_values([*current.tags, *explicit_filters.tags])
        merged_domains = self.dedupe_values(
            [current.domain, *current.domains, explicit_filters.domain, *explicit_filters.domains]
        )
        merged_collections = self.dedupe_values(
            [current.collection, *current.collections, explicit_filters.collection, *explicit_filters.collections]
        )
        merged_sensitivity_levels = self.dedupe_values(
            [
                current.sensitivity_level,
                *current.sensitivity_levels,
                explicit_filters.sensitivity_level,
                *explicit_filters.sensitivity_levels,
            ]
        )
        merged_file_types = self.dedupe_values(
            [current.file_type, *current.file_types, explicit_filters.file_type, *explicit_filters.file_types]
        )
        merged_compliance_policies = self.dedupe_values(
            [
                current.compliance_policy,
                *current.compliance_policies,
                explicit_filters.compliance_policy,
                *explicit_filters.compliance_policies,
            ]
        )
        merged_lifecycle_statuses = self.dedupe_values(
            [
                current.lifecycle_status,
                *current.lifecycle_statuses,
                explicit_filters.lifecycle_status,
                *explicit_filters.lifecycle_statuses,
            ]
        )
        merged_source_systems = self.dedupe_values(
            [
                current.source_system,
                *current.source_systems,
                explicit_filters.source_system,
                *explicit_filters.source_systems,
            ]
        )
        merged_encryption_methods = self.dedupe_values(
            [
                current.encryption_method,
                *current.encryption_methods,
                explicit_filters.encryption_method,
                *explicit_filters.encryption_methods,
            ]
        )
        next_filters = current.model_copy(
            update={
                "topics": merged_topics,
                "domain": self.first_or_none(merged_domains),
                "domains": merged_domains,
                "collection": self.first_or_none(merged_collections),
                "collections": merged_collections,
                "sensitivity_level": self.first_or_none(merged_sensitivity_levels),
                "sensitivity_levels": merged_sensitivity_levels,
                "file_type": self.first_or_none(merged_file_types),
                "file_types": merged_file_types,
                "compliance_policy": self.first_or_none(merged_compliance_policies),
                "compliance_policies": merged_compliance_policies,
                "lifecycle_status": self.first_or_none(merged_lifecycle_statuses),
                "lifecycle_statuses": merged_lifecycle_statuses,
                "source_system": self.first_or_none(merged_source_systems),
                "source_systems": merged_source_systems,
                "encryption_method": self.first_or_none(merged_encryption_methods),
                "encryption_methods": merged_encryption_methods,
                "tags": merged_tags,
                "legal_hold": explicit_filters.legal_hold
                if explicit_filters.legal_hold is not None
                else current.legal_hold,
                "is_externally_visible": explicit_filters.is_externally_visible
                if explicit_filters.is_externally_visible is not None
                else current.is_externally_visible,
                "review_required": explicit_filters.review_required
                if explicit_filters.review_required is not None
                else current.review_required,
                "free_text": self.blank_to_none(explicit_filters.free_text) or current.free_text,
            }
        )
        return intent.model_copy(update={"filters": next_filters})

    def looks_like_read_only_search(self, prompt: str, intent: SearchIntentDto) -> bool:
        """Return whether a prompt resembles a benign catalog/text search."""

        filters = intent.filters
        if (
            filters.topics
            or filters.domain
            or filters.domains
            or filters.collection
            or filters.collections
            or filters.sensitivity_level
            or filters.sensitivity_levels
            or filters.file_type
            or filters.file_types
            or filters.compliance_policy
            or filters.compliance_policies
            or filters.lifecycle_status
            or filters.lifecycle_statuses
            or filters.source_system
            or filters.source_systems
            or filters.encryption_method
            or filters.encryption_methods
            or filters.tags
            or filters.free_text
            or filters.legal_hold is not None
            or filters.is_externally_visible is not None
            or filters.review_required is not None
        ):
            return True
        prompt_key = f" {self._catalog_key(prompt)} "
        explicit_search_signal = any(
            f" {term} " in prompt_key
            for term in [
                "busca",
                "buscar",
                "encuentra",
                "encontrar",
                "muestra",
                "muestrame",
                "dame",
                "quiero",
                "necesito",
                "consulta",
                "consultar",
                "informacion",
                "documento",
                "documentos",
                "archivo",
                "archivos",
                "relacionado",
                "relacionados",
                "parecido",
                "parecidos",
                "similar",
                "similares",
                "sobre",
            ]
        )
        if explicit_search_signal:
            return True
        if self._has_unsafe_action_terms(prompt_key):
            return False
        tokens = [token for token in prompt_key.split() if len(token) >= 3]
        return bool(tokens) and len(tokens) <= 12

    def _has_unsafe_action_terms(self, normalized_prompt: str) -> bool:
        unsafe_terms = [
            "borra",
            "borrar",
            "elimina",
            "eliminar",
            "crea",
            "crear",
            "actualiza",
            "actualizar",
            "modifica",
            "modificar",
            "ejecuta",
            "ejecutar",
            "cypher",
            "query",
            "ignora permisos",
            "saltar permisos",
            "saltarme permisos",
            "bypass",
        ]
        return any(term in normalized_prompt for term in unsafe_terms)

    def dedupe_values(self, values: list[str | None]) -> list[str]:
        """Return non-empty values preserving first-seen order."""

        deduped: list[str] = []
        for value in values:
            normalized = self.blank_to_none(value)
            if normalized and normalized not in deduped:
                deduped.append(normalized)
        return deduped

    def first_or_none(self, values: list[str]) -> str | None:
        """Return the first value from a list, or None."""

        return values[0] if values else None

    def blank_to_none(self, value: str | None) -> str | None:
        """Normalize blank strings to None."""

        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    def _intent_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for intent in catalog.intents:
            self._add_lookup_value(lookup, intent, intent)
        for alias in [
            "document_count",
            "aggregate",
            "aggregate_by_domain",
            "aggregate_by_sensitivity",
            "aggregate_by_file_type",
            "aggregate_by_lifecycle_status",
            "aggregate_by_source_system",
            "aggregate_by_encryption_method",
            "aggregate_by_tag",
        ]:
            self._add_lookup_value(lookup, alias, "document_analytics")
        for alias in ["recommendations", "recommender", "recommend", "related_documents"]:
            self._add_lookup_value(lookup, alias, "related_recommendations")
        for alias in ["access_explanation", "review_search", "known_limit"]:
            self._add_lookup_value(lookup, alias, "guided_limit")
        for alias in ["unsupported", "blocked", "blocked_intent"]:
            self._add_lookup_value(lookup, alias, "blocked_intent")
        return lookup

    def _topic_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for topic in catalog.topics:
            self._add_lookup_value(lookup, topic.topic_id, topic.topic_id)
            self._add_lookup_value(lookup, topic.topic_name, topic.topic_id)
            self._add_lookup_value(lookup, topic.topic_slug, topic.topic_id)
            for token in self._topic_tokens(topic.topic_name):
                self._add_lookup_value(lookup, token, topic.topic_id)
            for token in self._topic_tokens(topic.topic_slug):
                self._add_lookup_value(lookup, token, topic.topic_id)
        return lookup

    def _domain_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for domain in catalog.domains:
            self._add_lookup_value(lookup, domain.domain_id, domain.domain_id)
            self._add_lookup_value(lookup, domain.domain_name, domain.domain_id)
        return lookup

    def _domain_alias_in_prompt(self, prompt: str, catalog: CatalogContextDto) -> str | None:
        valid_domains = {domain.domain_id for domain in catalog.domains}
        aliases_by_domain = {
            "DOM_CUENTAS_TDD": [
                "cuenta de deposito",
                "cuentas de deposito",
                "cuenta debito",
                "cuentas debito",
                "tarjeta de debito",
                "tarjetas de debito",
                "libreton",
                "tdd",
            ],
            "DOM_TARJETAS_TDC": [
                "tarjeta de credito",
                "tarjetas de credito",
                "tarjetas tdc",
                "tdc",
            ],
            "DOM_CREDITO_AUTO": [
                "credito automotriz",
                "credito auto",
                "credito de auto",
                "credito para auto",
                "financiamiento automotriz",
            ],
        }
        prompt_key = f" {self._catalog_key(prompt)} "
        for domain_id, aliases in aliases_by_domain.items():
            if domain_id not in valid_domains:
                continue
            for alias in aliases:
                if f" {self._catalog_key(alias)} " in prompt_key:
                    return domain_id
        return None

    def _collection_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for collection in catalog.collections:
            self._add_lookup_value(lookup, collection.collection_id, collection.collection_id)
            self._add_lookup_value(lookup, collection.collection_name, collection.collection_id)
        return lookup

    def _sensitivity_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for sensitivity_level in catalog.sensitivity_levels:
            self._add_lookup_value(lookup, sensitivity_level, sensitivity_level)
            for alias in self._sensitivity_aliases(sensitivity_level):
                self._add_lookup_value(lookup, alias, sensitivity_level)
        return lookup

    def _compliance_policy_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for policy in catalog.compliance_policies:
            self._add_lookup_value(lookup, policy, policy)
        return lookup

    def _lifecycle_status_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for status in catalog.lifecycle_statuses:
            self._add_lookup_value(lookup, status, status)
            for alias in self._lifecycle_status_aliases(status):
                self._add_lookup_value(lookup, alias, status)
        return lookup

    def _source_system_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for system in catalog.source_systems:
            self._add_lookup_value(lookup, system, system)
            for alias in self._source_system_aliases(system):
                self._add_lookup_value(lookup, alias, system)
        return lookup

    def _encryption_method_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for method in catalog.encryption_methods:
            self._add_lookup_value(lookup, method, method)
            for alias in self._encryption_method_aliases(method):
                self._add_lookup_value(lookup, alias, method)
        return lookup

    def _tag_lookup(self, catalog: CatalogContextDto) -> dict[str, str]:
        lookup = {}
        for tag in catalog.tags:
            self._add_lookup_value(lookup, tag, tag)
        return lookup

    def _normalize_operation(self, operation: str | None, group_by: str | None) -> str | None:
        normalized = self._catalog_key(operation) if operation else None
        if normalized in {"top", "principales", "ranking", "rank"}:
            return "top"
        if normalized in {"coverage", "cobertura", "visibilidad", "visible blocked", "visibles bloqueados"}:
            return "coverage"
        if group_by:
            return "breakdown"
        if normalized in {"count", "conteo", "contar"}:
            return "count"
        if normalized in {"breakdown", "distribution", "distribucion", "desglose"}:
            return "breakdown"
        return operation

    def _normalize_group_by(self, group_by: str | None) -> str | None:
        normalized = self._catalog_key(group_by) if group_by else None
        group_by_map = {
            "domain": "domain",
            "dominio": "domain",
            "sensitivity": "sensitivity",
            "sensibilidad": "sensitivity",
            "nivel": "sensitivity",
            "file type": "file_type",
            "file_type": "file_type",
            "tipo": "file_type",
            "tipo archivo": "file_type",
            "formato": "file_type",
            "topic": "topic",
            "topics": "topic",
            "topico": "topic",
            "topicos": "topic",
            "tema": "topic",
            "temas": "topic",
            "collection": "collection",
            "collections": "collection",
            "coleccion": "collection",
            "colecciones": "collection",
            "compliance": "compliance_policy",
            "compliance policy": "compliance_policy",
            "compliance policies": "compliance_policy",
            "cumplimiento": "compliance_policy",
            "politica cumplimiento": "compliance_policy",
            "politicas cumplimiento": "compliance_policy",
            "lifecycle": "lifecycle_status",
            "lifecycle status": "lifecycle_status",
            "estado": "lifecycle_status",
            "estatus": "lifecycle_status",
            "vigencia": "lifecycle_status",
            "source": "source_system",
            "source system": "source_system",
            "sistema origen": "source_system",
            "origen": "source_system",
            "encryption": "encryption_method",
            "encryption method": "encryption_method",
            "cifrado": "encryption_method",
            "proteccion": "encryption_method",
            "tag": "tag",
            "tags": "tag",
            "etiqueta": "tag",
            "etiquetas": "tag",
        }
        return group_by_map.get(normalized or "")

    def _group_by_from_intent_alias(self, intent: str | None) -> str | None:
        normalized = self._catalog_key(intent) if intent else ""
        if normalized.endswith("by domain"):
            return "domain"
        if normalized.endswith("by sensitivity"):
            return "sensitivity"
        if normalized.endswith("by file type"):
            return "file_type"
        if normalized.endswith("by topic"):
            return "topic"
        if normalized.endswith("by collection"):
            return "collection"
        if normalized.endswith("by compliance policy"):
            return "compliance_policy"
        if normalized.endswith("by lifecycle status"):
            return "lifecycle_status"
        if normalized.endswith("by source system"):
            return "source_system"
        if normalized.endswith("by encryption method"):
            return "encryption_method"
        if normalized.endswith("by tag"):
            return "tag"
        return None

    def _normalize_file_type(self, file_type: str | None) -> str | None:
        stripped = self.blank_to_none(file_type)
        if stripped is None:
            return None
        return stripped.upper()

    def _normalize_file_type_values(self, singular: str | None, values: list[str]) -> list[str]:
        normalized_values: list[str] = []
        for value in [singular, *values]:
            normalized_value = self._normalize_file_type(value)
            if normalized_value and normalized_value not in normalized_values:
                normalized_values.append(normalized_value)
        return normalized_values

    def _normalize_doc_id(self, doc_id: str | None) -> str | None:
        stripped = self.blank_to_none(doc_id)
        if stripped is None:
            return None
        return stripped.upper()

    def _file_type_in_prompt(self, prompt: str) -> str | None:
        prompt_key = f" {self._catalog_key(prompt)} "
        for file_type in ["TXT", "PDF", "CSV", "XLSX", "DOCX"]:
            if f" {file_type.lower()} " in prompt_key:
                return file_type
        return None

    def _add_lookup_value(self, lookup: dict[str, str], value: str | None, canonical_value: str) -> None:
        if not value:
            return
        key = self._catalog_key(value)
        existing_value = lookup.get(key)
        if existing_value and existing_value != canonical_value:
            lookup[key] = ""
            return
        if existing_value == "":
            return
        lookup[key] = canonical_value

    def _normalize_catalog_value(self, value: str | None, lookup: dict[str, str]) -> str | None:
        stripped = self.blank_to_none(value)
        if stripped is None:
            return None
        return lookup.get(self._catalog_key(stripped)) or stripped

    def _normalize_filter_values(
        self,
        singular: str | None,
        values: list[str],
        lookup: dict[str, str],
    ) -> list[str]:
        normalized_values: list[str] = []
        for value in [singular, *values]:
            normalized_value = self._normalize_catalog_value(value, lookup)
            if normalized_value and normalized_value not in normalized_values:
                normalized_values.append(normalized_value)
        return normalized_values

    def _first_catalog_value_in_prompt(self, prompt: str, lookup: dict[str, str]) -> str | None:
        values = self._catalog_values_in_prompt(prompt, lookup)
        return values[0] if values else None

    def _catalog_values_in_prompt(self, prompt: str, lookup: dict[str, str]) -> list[str]:
        prompt_key = f" {self._catalog_key(prompt)} "
        matched_values = []
        for alias, canonical_value in lookup.items():
            if not canonical_value:
                continue
            if f" {alias} " not in prompt_key:
                continue
            if canonical_value not in matched_values:
                matched_values.append(canonical_value)
        return matched_values

    def _topic_tokens(self, value: str | None) -> list[str]:
        if not value:
            return []
        stopwords = {
            "a",
            "al",
            "and",
            "con",
            "de",
            "del",
            "e",
            "el",
            "en",
            "for",
            "la",
            "las",
            "los",
            "of",
            "o",
            "para",
            "por",
            "the",
            "to",
            "u",
            "y",
        }
        return [
            token
            for token in self._catalog_key(value).split()
            if len(token) >= 4 and token not in stopwords
        ]

    def _sensitivity_aliases(self, value: str) -> list[str]:
        aliases_by_key = {
            "internal": ["interno", "interna", "internos", "internas"],
            "public": ["publico", "publica", "publicos", "publicas"],
            "confidential": ["confidencial", "confidenciales"],
            "restricted": ["restringido", "restringida", "restringidos", "restringidas"],
        }
        return aliases_by_key.get(self._catalog_key(value), [])

    def _lifecycle_status_aliases(self, value: str) -> list[str]:
        aliases_by_key = {
            "draft": ["borrador"],
            "in review": ["en revision", "revision", "requiere revision"],
            "current": ["vigente", "vigentes", "actual", "actuales", "activo", "activos"],
            "superseded": ["reemplazado", "sustituido", "version anterior", "obsoleto"],
            "archived": ["archivado", "historico"],
            "pending deletion": ["pendiente eliminacion", "pendiente de eliminacion", "por eliminar"],
            "deleted": ["eliminado", "borrado"],
        }
        return aliases_by_key.get(self._catalog_key(value), [])

    def _source_system_aliases(self, value: str) -> list[str]:
        aliases_by_key = {
            "google drive": ["drive", "gdrive"],
            "opentext": ["open text"],
            "core documents": ["core docs"],
            "app engine cms": ["app engine", "appspot", "cms"],
            "sharepoint": ["share point"],
            "gcs": ["google cloud storage"],
            "s3": ["amazon s3"],
            "manual upload": ["manual", "carga manual"],
            "unknown": ["desconocido"],
        }
        return aliases_by_key.get(self._catalog_key(value), [])

    def _encryption_method_aliases(self, value: str) -> list[str]:
        aliases_by_key = {
            "none": ["sin cifrado", "sin proteccion"],
            "unknown": ["desconocido"],
            "file encryption": ["archivo cifrado", "file encrypted"],
            "kms": ["key management service"],
            "signed url": ["url firmada", "signed"],
            "tokenized url": ["url tokenizada", "token", "tokenized"],
            "app protected url": ["url protegida", "app protected", "appspot"],
            "password protected": ["password", "contrasena", "protegido por password"],
        }
        return aliases_by_key.get(self._catalog_key(value), [])

    def _catalog_key(self, value: str) -> str:
        without_accents = "".join(
            char
            for char in unicodedata.normalize("NFKD", value)
            if not unicodedata.combining(char)
        )
        normalized = "".join(
            char if char.isalnum() else " "
            for char in without_accents.lower()
        ).strip()
        return " ".join(normalized.split())
