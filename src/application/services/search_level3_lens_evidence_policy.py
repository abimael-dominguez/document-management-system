"""Lens-aware evidence shaping for Search Level 3 synthesis."""

from __future__ import annotations

from dataclasses import dataclass

from src.application.dtos.search_level2_evidence_dto import (
    SearchLevel2EvidenceDocumentDto,
    SearchLevel2EvidencePacketDto,
)
from src.application.dtos.search_level3_dto import (
    SearchLevel3Mode,
    SearchLevel3ReviewInsightDto,
)


@dataclass(frozen=True)
class SearchLevel3LensEvidenceResult:
    """Evidence reordered for one lens plus prompt-only annotations."""

    evidence: SearchLevel2EvidencePacketDto
    lens_context: dict


class SearchLevel3LensEvidencePolicy:
    """Prioritize evidence for each output lens without filtering documents."""

    VERSION = "search_level3_lens_evidence_policy_v1"

    _LENS_SIGNALS: dict[SearchLevel3Mode, tuple[str, ...]] = {
        "document_recommender": (
            "complementariedad",
            "cercania",
            "novedad",
            "confianza",
            "restricciones",
        ),
        "po_discovery": (
            "oportunidad",
            "dolor",
            "reviews",
            "experimento",
            "riesgo",
        ),
        "finance_executive": (
            "costos",
            "comisiones",
            "condiciones",
            "impacto",
            "vigencia",
        ),
        "cybersecurity": (
            "sensibilidad",
            "permisos",
            "cumplimiento",
            "exposicion",
            "cifrado",
        ),
        "architecture_technology": (
            "capacidades",
            "canales",
            "dependencias",
            "restricciones",
            "tecnologia",
        ),
        "sales_executive": (
            "beneficios",
            "segmentos",
            "objeciones",
            "mensajes",
            "clientes",
        ),
        "brief_discovery": (
            "tension",
            "pregunta",
            "insight",
            "decision",
            "follow-up",
        ),
    }

    _TERMS_BY_SIGNAL: dict[str, tuple[str, ...]] = {
        "beneficios": ("beneficio", "recompensa", "ventaja", "promocion"),
        "calidad": ("calidad", "utilidad", "rating"),
        "canales": ("canal", "app", "web", "sucursal", "cajero", "digital"),
        "capacidades": ("capacidad", "funcion", "servicio", "operacion"),
        "cercania": ("relacionado", "similar", "tema", "dominio"),
        "cifrado": ("cifrado", "encryption", "kms"),
        "clientes": ("cliente", "usuario", "segmento"),
        "comisiones": ("comision", "cuota", "cargo"),
        "complementariedad": ("complement", "contexto", "coleccion", "dominio"),
        "condiciones": ("condicion", "requisito", "saldo", "vigencia"),
        "confianza": ("confianza", "score", "calidad", "rating"),
        "costos": ("costo", "comision", "cuota", "cargo", "saldo"),
        "cumplimiento": ("cumplimiento", "compliance", "pci", "legal"),
        "decision": ("decision", "prioridad", "recomendacion"),
        "dependencias": ("dependencia", "integracion", "validar"),
        "dolor": ("friccion", "dolor", "problema", "queja"),
        "exposicion": ("externa", "exposicion", "publico", "visible"),
        "experimento": ("experimento", "piloto", "mvp", "prueba"),
        "follow-up": ("siguiente", "acceso", "validar"),
        "impacto": ("impacto", "riesgo", "costo", "beneficio"),
        "insight": ("insight", "hallazgo", "senal", "review"),
        "mensajes": ("mensaje", "narrativa", "argumento"),
        "novedad": ("nuevo", "diferenciador", "ampliado"),
        "objeciones": ("objecion", "riesgo", "restriccion"),
        "oportunidad": ("oportunidad", "mejora", "beneficio"),
        "permisos": ("permiso", "acceso", "denied", "blocked"),
        "pregunta": ("pregunta", "hipotesis", "why"),
        "restricciones": ("restriccion", "bloqueado", "permiso", "lifecycle"),
        "reviews": ("review", "usuario", "rating", "opinion"),
        "riesgo": ("riesgo", "restriccion", "bloqueo"),
        "segmentos": ("segmento", "cliente", "perfil"),
        "sensibilidad": ("sensibilidad", "confidential", "internal", "restricted"),
        "tecnologia": ("api", "integracion", "servicio", "tecnico"),
        "tension": ("tension", "tradeoff", "riesgo", "friccion"),
        "vigencia": ("vigencia", "fecha", "actualizado", "version"),
    }

    def apply(
        self,
        *,
        mode: SearchLevel3Mode,
        evidence: SearchLevel2EvidencePacketDto,
        review_insights: list[SearchLevel3ReviewInsightDto],
    ) -> SearchLevel3LensEvidenceResult:
        """Return reordered evidence and prompt-only lens annotations."""

        review_doc_ids = {insight.doc_id for insight in review_insights if insight.review_count > 0}
        visible_annotations = [
            self._annotate(document=document, mode=mode, review_doc_ids=review_doc_ids)
            for document in evidence.visible_documents
        ]
        redacted_annotations = [
            self._annotate(document=document, mode=mode, review_doc_ids=review_doc_ids)
            for document in evidence.redacted_documents
        ]
        visible_documents = self._reorder(evidence.visible_documents, visible_annotations)
        redacted_documents = self._reorder(evidence.redacted_documents, redacted_annotations)
        shaped_evidence = evidence.model_copy(
            update={
                "visible_documents": visible_documents,
                "redacted_documents": redacted_documents,
            }
        )
        annotations = visible_annotations + redacted_annotations
        lens_context = {
            "policy_version": self.VERSION,
            "mode": mode,
            "ontology": {
                "entities": ["Document", "Topic", "Domain", "Collection", "Review", "AccessPolicy"],
                "relationships": [
                    "HAS_TOPIC",
                    "BELONGS_TO_DOMAIN",
                    "IN_COLLECTION",
                    "REVIEWED_DOCUMENT",
                    "HAS_ACCESS",
                    "REFERENCES",
                    "PREVIOUS_VERSION",
                ],
            },
            "lens_priorities": list(self._LENS_SIGNALS[mode]),
            "shaping_rule": (
                "Evidence is reordered and annotated for the active lens; no document "
                "is removed, and ABAC/redaction decisions remain authoritative."
            ),
            "document_annotations": sorted(
                annotations,
                key=lambda item: (
                    item["lens_priority"],
                    0 if item["evidence_scope"] == "content_and_metadata" else 1,
                    item["doc_id"],
                ),
            ),
        }
        return SearchLevel3LensEvidenceResult(evidence=shaped_evidence, lens_context=lens_context)

    def _reorder(
        self,
        documents: list[SearchLevel2EvidenceDocumentDto],
        annotations: list[dict],
    ) -> list[SearchLevel2EvidenceDocumentDto]:
        priority_by_doc_id = {annotation["doc_id"]: annotation["lens_priority"] for annotation in annotations}
        return sorted(
            documents,
            key=lambda document: (
                priority_by_doc_id.get(document.doc_id, 99),
                document.doc_id,
            ),
        )

    def _annotate(
        self,
        *,
        document: SearchLevel2EvidenceDocumentDto,
        mode: SearchLevel3Mode,
        review_doc_ids: set[str],
    ) -> dict:
        signals = self._signals_for_document(
            document=document,
            mode=mode,
            review_doc_ids=review_doc_ids,
        )
        if not signals:
            signals = ["evidencia_documental"]
        priority = 1 if len(signals) >= 3 else 2 if len(signals) >= 2 else 3
        if document.is_redacted:
            priority = min(4, priority + 1)
        return {
            "citation_id": document.citation_id,
            "doc_id": document.doc_id,
            "title": document.title,
            "evidence_scope": "metadata_only_permission_limited" if document.is_redacted else "content_and_metadata",
            "lens_priority": priority,
            "lens_reason": self._reason(mode=mode, document=document, signals=signals),
            "lens_signals": signals[:6],
        }

    def _signals_for_document(
        self,
        *,
        document: SearchLevel2EvidenceDocumentDto,
        mode: SearchLevel3Mode,
        review_doc_ids: set[str],
    ) -> list[str]:
        haystack = self._document_text(document)
        signals = [
            signal
            for signal in self._LENS_SIGNALS[mode]
            if any(term in haystack for term in self._TERMS_BY_SIGNAL.get(signal, (signal,)))
        ]
        if document.doc_id in review_doc_ids and "reviews" not in signals:
            signals.append("reviews")
        if document.scores.get("hybrid_score") or document.scores.get("semantic_score"):
            if mode == "document_recommender" and "cercania" not in signals:
                signals.append("cercania")
            elif mode != "document_recommender" and "confianza" not in signals:
                signals.append("confianza")
        if document.is_redacted and "restricciones" not in signals:
            signals.append("restricciones")
        return self._dedupe(signals)

    def _document_text(self, document: SearchLevel2EvidenceDocumentDto) -> str:
        metadata = document.safe_metadata
        metadata_values = " ".join(str(value) for value in metadata.values())
        return " ".join(
            value
            for value in [
                document.title,
                document.safe_summary or "",
                metadata_values,
                " ".join(document.retrieval_sources),
            ]
            if value
        ).lower()

    def _reason(
        self,
        *,
        mode: SearchLevel3Mode,
        document: SearchLevel2EvidenceDocumentDto,
        signals: list[str],
    ) -> str:
        signal_text = ", ".join(signals[:3])
        if mode == "document_recommender":
            return f"Prioriza este documento para recomendarlo por {signal_text}."
        if document.is_redacted:
            return f"Usar solo como candidato por metadata permitida; señales: {signal_text}."
        return f"Prioriza este documento para el lens {mode} por {signal_text}."

    def _dedupe(self, values: list[str]) -> list[str]:
        deduped: list[str] = []
        for value in values:
            if value not in deduped:
                deduped.append(value)
        return deduped
