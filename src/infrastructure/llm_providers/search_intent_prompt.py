"""Prompt builder for controlled Bindex intent parsing."""

from __future__ import annotations

import json

from src.application.dtos.catalog_context_dto import CatalogContextDto


SEMANTIC_INTENT_SCHEMA = {
    "purpose": "Classify user intent into a read-only Bindex capability plan.",
    "capabilities": [
        "document_search",
        "document_analytics",
        "related_recommendations",
        "guided_limit",
        "blocked_intent",
    ],
    "safe_business_concepts": [
        "document",
        "topic",
        "domain",
        "collection",
        "department",
        "sensitivity",
        "lifecycle_status",
        "source_system",
        "file_type",
        "compliance_policy",
        "tag",
    ],
    "filter_fields": [
        "topics",
        "domain",
        "domains",
        "collection",
        "collections",
        "sensitivity_level",
        "sensitivity_levels",
        "file_type",
        "file_types",
        "compliance_policy",
        "compliance_policies",
        "lifecycle_status",
        "lifecycle_statuses",
        "source_system",
        "source_systems",
        "encryption_method",
        "encryption_methods",
        "tags",
        "legal_hold",
        "is_externally_visible",
        "review_required",
        "free_text",
    ],
    "analytics_group_by_fields": [
        "domain",
        "sensitivity",
        "file_type",
        "topic",
        "collection",
        "compliance_policy",
        "lifecycle_status",
        "source_system",
        "encryption_method",
        "tag",
    ],
    "safe_text_matching": [
        "document title or known document name",
        "document abstract when visible",
        "allowed tags",
    ],
    "never_expose_or_generate": [
        "physical Neo4j schema",
        "Cypher",
        "database indexes or constraints",
        "security override internals",
        "audit internals",
        "protected document content",
        "source paths or URLs",
    ],
}


def build_search_intent_prompt(*, prompt: str, catalog: CatalogContextDto) -> list[dict[str, str]]:
    """Build messages for converting natural language into a safe metadata-aware intent DTO."""

    catalog_payload = catalog.model_dump()
    system_message = f"""
Eres un parser de intención para Bindex, un gestor documental metadata-first.
Tu única tarea es convertir la pregunta del usuario en JSON válido conforme al
schema solicitado por la aplicación. No generes query code. No propongas queries.
No inventes IDs: usa únicamente los catálogos permitidos.

Contexto semántico seguro:
{json.dumps(SEMANTIC_INTENT_SCHEMA, ensure_ascii=False)}

Reglas:
- intent debe ser "document_search" si el usuario busca documentos.
- intent debe ser "document_analytics" si el usuario pide conteos,
  distribuciones o desgloses de documentos.
- intent debe ser "related_recommendations" si el usuario pide recomendar
  documentos cercanos a los resultados actuales.
- intent debe ser "guided_limit" si el usuario pide una capacidad razonable
  pero todavía no implementada en Search Level 1, como explicar por qué no
  puede ver un DOC específico o buscar dentro de reviews.
- intent debe ser "blocked_intent" si el usuario pide crear, borrar,
  actualizar, inspeccionar el grafo, ejecutar query code o saltar permisos.
- operation debe ser "count", "breakdown", "top" o "coverage" sólo para document_analytics.
- Usa "top" cuando el usuario pida principales categorías, tópicos o dominios.
- Usa "coverage" cuando el usuario pregunte por visibles vs bloqueados por política.
- group_by debe ser null, "domain", "sensitivity", "file_type", "topic",
  "collection", "compliance_policy", "lifecycle_status", "source_system",
  "encryption_method" o "tag".
- filters.topics debe contener topic_id, no topic_name.
- filters.domain debe contener domain_id.
- filters.domains puede contener varios domain_id si el usuario agregó varios filtros explícitos.
- filters.collection debe contener collection_id.
- filters.collections puede contener varios collection_id si el usuario agregó varios filtros explícitos.
- filters.sensitivity_level debe usar un nivel permitido del catálogo.
- filters.sensitivity_levels puede contener varios niveles permitidos si el usuario agregó varios filtros explícitos.
- filters.file_type debe ser TXT, PDF u otro tipo exacto detectado en la pregunta.
- filters.file_types puede contener varios tipos exactos si el usuario agregó varios filtros explícitos.
- filters.compliance_policy debe usar un valor permitido del catálogo.
- filters.compliance_policies puede contener varios valores permitidos si el usuario agregó varios filtros explícitos.
- filters.lifecycle_status debe usar un valor permitido del catálogo.
- filters.lifecycle_statuses puede contener varios valores permitidos si el usuario agregó varios filtros explícitos.
- filters.source_system debe usar un valor permitido del catálogo.
- filters.source_systems puede contener varios valores permitidos si el usuario agregó varios filtros explícitos.
- filters.encryption_method debe usar un valor permitido del catálogo.
- filters.encryption_methods puede contener varios valores permitidos si el usuario agregó varios filtros explícitos.
- filters.tags debe contener tags permitidos del catálogo.
- filters.free_text debe resumir la necesidad de búsqueda en lenguaje natural.
- Si el usuario escribe el nombre o título específico de un documento, conserva
  ese nombre en filters.free_text para búsqueda textual controlada.
- No trates un título o nombre de archivo como doc_id; doc_id sólo aplica a
  identificadores explícitos tipo DOC###.
- doc_id debe contener el DOC### mencionado cuando aplique.
- review_query debe contener el texto buscado dentro de reviews cuando aplique.
- Si un valor es ambiguo, déjalo vacío y conserva la señal en filters.free_text.

Catálogos permitidos:
{json.dumps(catalog_payload, ensure_ascii=False)}
""".strip()

    return [
        {"role": "system", "content": system_message},
        {"role": "user", "content": prompt},
    ]
