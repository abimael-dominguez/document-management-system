"""Aggregate response builder for Search Level 1 analytics."""

from __future__ import annotations

from src.application.dtos.search_intent_dto import SearchIntentDto
from src.application.dtos.search_response_dto import SearchAggregateDto, SearchAggregateRowDto
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters


class SearchLevel1AggregateBuilder:
    """Build deterministic aggregate answers from ABAC-resolved candidates."""

    def build(
        self,
        *,
        intent: SearchIntentDto,
        filters: SearchFilters,
        candidates: list[DocumentCandidate],
        blocked_count: int,
        row_limit: int,
    ) -> SearchAggregateDto:
        """Return a count, coverage, top, or breakdown aggregate response."""

        group_by = intent.group_by
        operation = intent.operation or ("breakdown" if group_by else "count")
        visible_count = sum(1 for candidate in candidates if self._candidate_allowed(candidate))
        if operation == "coverage":
            return SearchAggregateDto(
                title="Cobertura de documentos por política",
                summary=(
                    f"{visible_count} documentos visibles y {blocked_count} bloqueados por política "
                    "dentro del alcance filtrado."
                ),
                operation="coverage",
                group_by=None,
                total_visible=visible_count,
                rows=[
                    SearchAggregateRowDto(
                        key="visible_documents",
                        label="Documentos visibles",
                        value=visible_count,
                    ),
                    SearchAggregateRowDto(
                        key="blocked_by_policy",
                        label="Bloqueados por política",
                        value=blocked_count,
                        blocked_by_policy_count=blocked_count,
                    ),
                ],
            )

        if not group_by:
            return SearchAggregateDto(
                title="Conteo de documentos visibles",
                summary=self._aggregate_summary(
                    visible_count=visible_count,
                    blocked_count=blocked_count,
                    group_label=None,
                ),
                operation=operation,
                group_by=None,
                total_visible=visible_count,
                rows=[
                    SearchAggregateRowDto(
                        key="visible_documents",
                        label="Documentos visibles",
                        value=visible_count,
                        blocked_by_policy_count=blocked_count,
                    )
                ],
            )

        buckets: dict[str, SearchAggregateRowDto] = {}
        for candidate in candidates:
            for key, label in self._aggregate_bucket_values(candidate, group_by):
                if key not in buckets:
                    buckets[key] = SearchAggregateRowDto(key=key, label=label, value=0)
                if self._candidate_allowed(candidate):
                    buckets[key] = buckets[key].model_copy(update={"value": buckets[key].value + 1})
                else:
                    buckets[key] = buckets[key].model_copy(
                        update={"blocked_by_policy_count": buckets[key].blocked_by_policy_count + 1}
                    )

        rows = sorted(
            buckets.values(),
            key=lambda row: (-(row.value + row.blocked_by_policy_count), -row.value, row.label.lower()),
        )
        if operation == "top":
            rows = rows[:row_limit]
        return SearchAggregateDto(
            title=(
                f"Top de {self._group_by_plural_label(group_by)}"
                if operation == "top"
                else f"Distribución de documentos por {self._group_by_label(group_by)}"
            ),
            summary=self._aggregate_summary(
                visible_count=visible_count,
                blocked_count=blocked_count,
                group_label=self._group_by_label(group_by),
            ),
            operation=operation,
            group_by=group_by,
            total_visible=visible_count,
            rows=rows,
        )

    def _candidate_allowed(self, candidate: DocumentCandidate) -> bool:
        return candidate.access_decision.allowed if candidate.access_decision else True

    def _aggregate_bucket_values(
        self,
        candidate: DocumentCandidate,
        group_by: str,
    ) -> list[tuple[str, str]]:
        if group_by == "domain":
            return [(candidate.domain_id or "unknown", candidate.domain_name or candidate.domain_id or "Sin dominio")]
        if group_by == "collection":
            return [
                (
                    candidate.collection_id or "unknown",
                    candidate.collection_name or candidate.collection_id or "Sin colección",
                )
            ]
        if group_by == "sensitivity":
            value = candidate.sensitivity_level or "Sin sensibilidad"
            return [(value, value)]
        if group_by == "file_type":
            value = candidate.file_type or "Sin tipo"
            return [(value, value)]
        if group_by == "compliance_policy":
            value = candidate.compliance_policy or "Sin compliance"
            return [(value, value)]
        if group_by == "lifecycle_status":
            value = candidate.lifecycle_status or "Sin lifecycle"
            return [(value, value)]
        if group_by == "source_system":
            value = candidate.source_system or "Sin source system"
            return [(value, value)]
        if group_by == "encryption_method":
            value = candidate.encryption_method or "Sin encryption"
            return [(value, value)]
        if group_by == "tag":
            return [(tag, tag) for tag in candidate.tags] or [("unknown", "Sin tag")]
        if group_by == "topic":
            return [
                (topic.topic_id, topic.topic_name or topic.topic_id)
                for topic in candidate.topics
                if topic.topic_id
            ] or [("unknown", "Sin tópico")]
        return [("unknown", "Sin grupo")]

    def _aggregate_summary(
        self,
        *,
        visible_count: int,
        blocked_count: int,
        group_label: str | None,
    ) -> str:
        scope = f" distribuidos por {group_label}" if group_label else ""
        blocked = (
            f" {blocked_count} documentos adicionales fueron bloqueados por política."
            if blocked_count
            else " No hubo documentos bloqueados por política en este cálculo."
        )
        return f"{visible_count} documentos visibles{scope}.{blocked}"

    def _group_by_label(self, group_by: str) -> str:
        labels = {
            "domain": "dominio",
            "sensitivity": "sensibilidad",
            "file_type": "tipo de archivo",
            "topic": "tópico",
            "collection": "colección",
            "compliance_policy": "política de cumplimiento",
        }
        return labels.get(group_by, group_by)

    def _group_by_plural_label(self, group_by: str) -> str:
        labels = {
            "domain": "dominios",
            "sensitivity": "sensibilidades",
            "file_type": "tipos de archivo",
            "topic": "tópicos",
            "collection": "colecciones",
            "compliance_policy": "políticas de cumplimiento",
        }
        return labels.get(group_by, group_by)
