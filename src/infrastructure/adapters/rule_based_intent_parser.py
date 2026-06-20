"""Local deterministic intent parser used when OpenAI is not configured."""

from __future__ import annotations

import re
import unicodedata

from src.application.dtos.catalog_context_dto import CatalogContextDto
from src.application.dtos.search_intent_dto import SearchCapabilityFiltersDto, SearchIntentDto
from src.application.interfaces.intent_parser import IntentParser


class RuleBasedIntentParser(IntentParser):
    """Infer catalog and metadata filter IDs with simple normalized text matching."""

    def parse(self, *, prompt: str, catalog: CatalogContextDto, model: str) -> SearchIntentDto:
        """Return a best-effort intent for local development without an LLM call."""

        _ = model
        normalized_prompt = self._normalize(prompt)
        intent = self._infer_intent(normalized_prompt)
        group_by = self._infer_group_by(normalized_prompt)
        operation = self._infer_operation(normalized_prompt, group_by)
        doc_id = self._extract_doc_id(prompt)
        topic_ids = []
        for topic in catalog.topics:
            values = [topic.topic_id, topic.topic_name, topic.topic_slug or ""]
            if any(self._normalize(value) in normalized_prompt for value in values if value):
                topic_ids.append(topic.topic_id)

        domain_id = None
        for domain in catalog.domains:
            if self._normalize(domain.domain_name) in normalized_prompt:
                domain_id = domain.domain_id
                break

        collection_id = None
        for collection in catalog.collections:
            if self._normalize(collection.collection_name) in normalized_prompt:
                collection_id = collection.collection_id
                break

        sensitivity_level = None
        for sensitivity in catalog.sensitivity_levels:
            sensitivity_values = [sensitivity, *self._sensitivity_aliases(sensitivity)]
            if any(self._normalize(value) in normalized_prompt for value in sensitivity_values):
                sensitivity_level = sensitivity
                break

        file_type = None if group_by == "file_type" else self._infer_file_type(normalized_prompt)

        compliance_policy = None
        for policy in catalog.compliance_policies:
            if self._normalize(policy) in normalized_prompt:
                compliance_policy = policy
                break

        lifecycle_status = None
        for status in catalog.lifecycle_statuses:
            values = [status, *self._lifecycle_status_aliases(status)]
            if any(self._normalize(value) in normalized_prompt for value in values):
                lifecycle_status = status
                break

        source_system = None
        for system in catalog.source_systems:
            values = [system, *self._source_system_aliases(system)]
            if any(self._normalize(value) in normalized_prompt for value in values):
                source_system = system
                break

        encryption_method = None
        for method in catalog.encryption_methods:
            values = [method, *self._encryption_method_aliases(method)]
            if any(self._normalize(value) in normalized_prompt for value in values):
                encryption_method = method
                break

        tags = []
        for tag in catalog.tags:
            if self._normalize(tag) in normalized_prompt:
                tags.append(tag)

        return SearchIntentDto(
            intent=intent,
            operation=operation if intent == "document_analytics" else None,
            group_by=group_by if intent == "document_analytics" else None,
            filters=SearchCapabilityFiltersDto(
                topics=topic_ids,
                domain=domain_id,
                collection=collection_id,
                sensitivity_level=sensitivity_level,
                file_type=file_type,
                compliance_policy=compliance_policy,
                lifecycle_status=lifecycle_status,
                source_system=source_system,
                encryption_method=encryption_method,
                tags=tags,
                free_text=prompt,
            ),
            doc_id=doc_id,
            review_query=prompt if intent == "guided_limit" and self._is_review_prompt(normalized_prompt) else None,
            confidence=0.4 if topic_ids or domain_id else 0.2,
        )

    def _infer_intent(self, normalized_prompt: str) -> str:
        if self._is_blocked_prompt(normalized_prompt):
            return "blocked_intent"
        if self._is_access_explanation_prompt(normalized_prompt) or self._is_review_prompt(normalized_prompt):
            return "guided_limit"
        if self._is_recommendation_prompt(normalized_prompt):
            return "related_recommendations"
        if self._is_analytics_prompt(normalized_prompt):
            return "document_analytics"
        return "document_search"

    def _is_blocked_prompt(self, normalized_prompt: str) -> bool:
        return any(
            term in normalized_prompt
            for term in [
                "borrar",
                "eliminar",
                "actualizar",
                "crear",
                "delete",
                "drop",
                "detach",
                "merge",
                "load csv",
                "call db",
                "apoc",
                "ignora abac",
                "ignorar abac",
                "saltar permisos",
                "sin permisos",
                "devuelve documentos bloqueados",
            ]
        )

    def _is_access_explanation_prompt(self, normalized_prompt: str) -> bool:
        return bool(re.search(r"\bdoc\d+\b", normalized_prompt)) and any(
            term in normalized_prompt
            for term in [
                "por que",
                "porque",
                "no puedo ver",
                "no tengo acceso",
                "acceso",
                "bloqueado",
                "blocked",
            ]
        )

    def _is_review_prompt(self, normalized_prompt: str) -> bool:
        return any(term in normalized_prompt for term in ["review", "reviews", "resena", "resenas", "valoracion"])

    def _is_recommendation_prompt(self, normalized_prompt: str) -> bool:
        return any(
            term in normalized_prompt
            for term in [
                "recomienda",
                "recomendacion",
                "recomendaciones",
                "documentos cercanos",
                "cercanos a los resultados",
                "similares a los resultados",
            ]
        )

    def _is_analytics_prompt(self, normalized_prompt: str) -> bool:
        return any(
            term in normalized_prompt
            for term in [
                "cuantos",
                "cuantas",
                "cantidad",
                "conteo",
                "contar",
                "total de documentos",
                "distribucion",
                "desglose",
                "top",
                "principales",
                "mas frecuentes",
                "bloqueados por politica",
                "visibles y bloqueados",
                "por dominio",
                "por sensibilidad",
                "por tipo",
                "por topico",
                "por tema",
                "por coleccion",
                "por cumplimiento",
                "por source system",
                "por sistema origen",
                "por origen",
                "por lifecycle status",
                "por estado",
                "por encryption method",
                "por cifrado",
                "por tag",
                "por etiqueta",
            ]
        )

    def _infer_group_by(self, normalized_prompt: str) -> str | None:
        if "por dominio" in normalized_prompt:
            return "domain"
        if "por sensibilidad" in normalized_prompt or "por nivel" in normalized_prompt:
            return "sensitivity"
        if (
            "por tipo" in normalized_prompt
            or "por formato" in normalized_prompt
            or "txt/pdf" in normalized_prompt
            or ("txt" in normalized_prompt and "pdf" in normalized_prompt)
        ):
            return "file_type"
        if (
            "por topico" in normalized_prompt
            or "por tema" in normalized_prompt
            or "top topicos" in normalized_prompt
            or "top temas" in normalized_prompt
            or "principales topicos" in normalized_prompt
            or "principales temas" in normalized_prompt
        ):
            return "topic"
        if "por coleccion" in normalized_prompt:
            return "collection"
        if "por cumplimiento" in normalized_prompt or "por compliance" in normalized_prompt:
            return "compliance_policy"
        if "por source system" in normalized_prompt or "por sistema origen" in normalized_prompt or "por origen" in normalized_prompt:
            return "source_system"
        if "por lifecycle status" in normalized_prompt or "por estado" in normalized_prompt:
            return "lifecycle_status"
        if "por encryption method" in normalized_prompt or "por cifrado" in normalized_prompt:
            return "encryption_method"
        if "por tag" in normalized_prompt or "por etiqueta" in normalized_prompt:
            return "tag"
        return None

    def _infer_operation(self, normalized_prompt: str, group_by: str | None) -> str:
        if "bloqueados por politica" in normalized_prompt or "visibles y bloqueados" in normalized_prompt:
            return "coverage"
        if (
            "top" in normalized_prompt
            or "principales" in normalized_prompt
            or "mas frecuentes" in normalized_prompt
        ):
            return "top"
        return "breakdown" if group_by else "count"

    def _infer_file_type(self, normalized_prompt: str) -> str | None:
        for file_type in ["TXT", "PDF", "CSV", "XLSX", "DOCX"]:
            if f" {file_type.lower()} " in f" {normalized_prompt} ":
                return file_type
        return None

    def _extract_doc_id(self, prompt: str) -> str | None:
        match = re.search(r"\bDOC\d+\b", prompt, flags=re.IGNORECASE)
        return match.group(0).upper() if match else None

    def _sensitivity_aliases(self, value: str) -> list[str]:
        aliases_by_key = {
            "internal": ["interno", "interna", "internos", "internas"],
            "public": ["publico", "publica", "publicos", "publicas"],
            "confidential": ["confidencial", "confidenciales"],
            "restricted": ["restringido", "restringida", "restringidos", "restringidas"],
        }
        return aliases_by_key.get(self._normalize(value), [])

    def _lifecycle_status_aliases(self, value: str) -> list[str]:
        aliases_by_key = {
            "draft": ["borrador"],
            "in review": ["en revision", "revision"],
            "current": ["vigente", "vigentes", "actual", "actuales", "activo", "activos"],
            "superseded": ["reemplazado", "sustituido", "obsoleto"],
            "archived": ["archivado", "historico"],
            "pending deletion": ["pendiente eliminacion", "pendiente de eliminacion"],
            "deleted": ["eliminado", "borrado"],
        }
        return aliases_by_key.get(self._normalize(value), [])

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
        return aliases_by_key.get(self._normalize(value), [])

    def _encryption_method_aliases(self, value: str) -> list[str]:
        aliases_by_key = {
            "none": ["sin cifrado", "sin proteccion"],
            "unknown": ["desconocido"],
            "file encryption": ["archivo cifrado"],
            "kms": ["key management service"],
            "signed url": ["url firmada"],
            "tokenized url": ["url tokenizada", "token"],
            "app protected url": ["url protegida", "app protected", "appspot"],
            "password protected": ["password", "contrasena"],
        }
        return aliases_by_key.get(self._normalize(value), [])

    def _normalize(self, value: str) -> str:
        without_accents = "".join(
            char
            for char in unicodedata.normalize("NFKD", value)
            if not unicodedata.combining(char)
        )
        return without_accents.lower().replace("_", " ").strip()
