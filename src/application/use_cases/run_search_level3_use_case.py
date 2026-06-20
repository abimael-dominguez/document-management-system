"""Use case for Search Level 3 consultative synthesis."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from src.application.dtos.document_result_dto import DocumentResultDto
from src.application.dtos.search_level2_evidence_dto import (
    SearchLevel2EvidenceCitationDto,
    SearchLevel2EvidenceDocumentDto,
    SearchLevel2EvidencePacketDto,
)
from src.application.dtos.search_level3_dto import (
    SearchLevel3RequestDto,
    SearchLevel3ResponseDto,
    SearchLevel3RetrievalPlanDto,
    SearchLevel3ReviewInsightDto,
    SearchLevel3SynthesisPromptDto,
)
from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import SearchResponseDto
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.search_level2_workflow import SearchLevel2Workflow
from src.application.interfaces.synthesis_provider import SynthesisProvider
from src.application.services.search_level2_evidence_packet_builder import (
    SearchLevel2EvidencePacketBuilder,
)
from src.application.services.search_level3_citation_validator import (
    SearchLevel3CitationValidator,
)
from src.application.services.search_level3_lens_evidence_policy import (
    SearchLevel3LensEvidencePolicy,
)
from src.application.services.search_level3_prompt_builder import SearchLevel3PromptBuilder
from src.application.services.search_level3_retrieval_planner import (
    SearchLevel3RetrievalPlanner,
)
from src.application.services.search_level3_review_insight_builder import (
    SearchLevel3ReviewInsightBuilder,
)
from src.application.services.search_level3_template_registry import (
    SynthesisTemplateRegistry,
)


@dataclass(frozen=True)
class _PreparedLevel3Context:
    """Safe SL3 context prepared before any generated text is emitted."""

    level2_response: SearchResponseDto
    evidence: SearchLevel2EvidencePacketDto
    lens_context: dict
    visible_results: list[DocumentResultDto]
    template_version: str
    review_insights: list[SearchLevel3ReviewInsightDto]
    synthesis_prompt: SearchLevel3SynthesisPromptDto
    retrieval_plan: SearchLevel3RetrievalPlanDto
    retrieval_retry: str | None = None


class RunSearchLevel3UseCase:
    """Create a cited memo from authorized Search Level 2 evidence.

    Search Level 3 never retrieves documents directly. It delegates retrieval,
    ranking, guardrails, and ABAC to Search Level 2, then sends only the safe
    evidence packet to a synthesis provider.
    """

    def __init__(
        self,
        *,
        search_level2_workflow: SearchLevel2Workflow,
        evidence_packet_builder: SearchLevel2EvidencePacketBuilder,
        template_registry: SynthesisTemplateRegistry,
        retrieval_planner: SearchLevel3RetrievalPlanner,
        review_insight_builder: SearchLevel3ReviewInsightBuilder,
        lens_evidence_policy: SearchLevel3LensEvidencePolicy,
        prompt_builder: SearchLevel3PromptBuilder,
        citation_validator: SearchLevel3CitationValidator,
        synthesis_provider: SynthesisProvider,
        audit_logger: AuditLogger,
        default_model: str,
    ) -> None:
        self._search_level2_workflow = search_level2_workflow
        self._evidence_packet_builder = evidence_packet_builder
        self._template_registry = template_registry
        self._retrieval_planner = retrieval_planner
        self._review_insight_builder = review_insight_builder
        self._lens_evidence_policy = lens_evidence_policy
        self._prompt_builder = prompt_builder
        self._citation_validator = citation_validator
        self._synthesis_provider = synthesis_provider
        self._audit_logger = audit_logger
        self._default_model = default_model

    def run(self, *, request: SearchLevel3RequestDto) -> SearchLevel3ResponseDto:
        """Run SL2 retrieval, synthesize from safe evidence, and audit the memo."""

        context = self._prepare_context(request=request)
        if not context.evidence.visible_documents:
            return self._insufficient_evidence_response(
                request=request,
                context=context,
            )

        answer_markdown = self._synthesis_provider.synthesize(
            request=context.synthesis_prompt,
        )
        return self._complete_response(
            request=request,
            context=context,
            answer_markdown=answer_markdown,
            provider_called=True,
        )

    def stream(
        self,
        *,
        request: SearchLevel3RequestDto,
    ) -> Iterator[dict[str, Any]]:
        """Yield safe status events, memo deltas, and the final SL3 response.

        No memo text is streamed until SL2 has already applied controlled
        retrieval, guardrails, ABAC, redaction, and evidence packaging.
        """

        yield self._stream_event(
            "status",
            {
                "stage": "safe_retrieval",
                "message": "Buscando documentos de referencia...",
            },
        )
        context = self._prepare_context(request=request)
        yield self._stream_event(
            "status",
            {
                "stage": "evidence_ready",
                "message": "Documentos de referencia listos. Revisando opiniones de usuarios...",
                "visible_evidence_count": len(context.evidence.visible_documents),
                "blocked_evidence_count": len(context.evidence.redacted_documents),
                "review_insight_count": len(context.review_insights),
            },
        )

        if not context.evidence.visible_documents:
            response = self._insufficient_evidence_response(
                request=request,
                context=context,
            )
            yield self._stream_event("final", response.model_dump(mode="json"))
            return

        yield self._stream_event(
            "status",
            {
                "stage": "synthesizing",
                "message": "Redactando síntesis con evidencia autorizada...",
                "visible_evidence_count": len(context.evidence.visible_documents),
                "blocked_evidence_count": len(context.evidence.redacted_documents),
                "review_insight_count": len(context.review_insights),
            },
        )
        chunks: list[str] = []
        try:
            for chunk in self._synthesis_provider.stream_synthesize(
                request=context.synthesis_prompt,
            ):
                if not chunk:
                    continue
                chunks.append(chunk)
                yield self._stream_event("delta", {"text": chunk})
        except Exception as exc:
            yield self._stream_event(
                "status",
                {
                    "stage": "interrupted",
                    "message": (
                        "La conexión de generación se interrumpió. "
                        "Cerrando con la evidencia segura disponible..."
                    ),
                    "visible_evidence_count": len(context.evidence.visible_documents),
                    "blocked_evidence_count": len(context.evidence.redacted_documents),
                    "review_insight_count": len(context.review_insights),
                },
            )
            response = self._complete_response(
                request=request,
                context=context,
                answer_markdown=self._stream_interrupted_memo(chunks=chunks),
                provider_called=True,
                fallback_strategy="level3_stream_interrupted",
                debug_extra={
                    "result_reason": "level3_stream_interrupted",
                    "stream_error_type": exc.__class__.__name__,
                    "partial_chunk_count": len(chunks),
                },
            )
            yield self._stream_event("final", response.model_dump(mode="json"))
            return

        response = self._complete_response(
            request=request,
            context=context,
            answer_markdown="".join(chunks),
            provider_called=True,
        )
        yield self._stream_event("final", response.model_dump(mode="json"))

    def _prepare_context(
        self,
        *,
        request: SearchLevel3RequestDto,
    ) -> _PreparedLevel3Context:
        """Retrieve safe evidence and prepare the synthesis prompt.

        SL3 always calls SL2 with ``retrieval_purpose="synthesis_evidence"`` so
        prompts that look like analytics or recommendations still yield
        document evidence when safe. The public SL3 API does not expose that
        switch; it is an internal contract between the synthesis use case and
        the retrieval stack.
        """

        retrieval_plan = self._retrieval_planner.build(
            prompt=request.prompt,
            mode=request.synthesis_mode,
        )
        level2_response, evidence, visible_results = self._run_level2_evidence_search(
            request=request,
            retrieval_plan=retrieval_plan,
            relax_inferred_filters=False,
        )
        retrieval_retry = None
        if self._should_retry_relaxed_evidence(request=request, evidence=evidence):
            retry_response, retry_evidence, retry_visible_results = self._run_level2_evidence_search(
                request=request,
                retrieval_plan=retrieval_plan,
                relax_inferred_filters=True,
            )
            if retry_evidence.visible_documents:
                level2_response = retry_response
                evidence = retry_evidence
                visible_results = retry_visible_results
                retrieval_retry = "relaxed_inferred_filters"
            else:
                retrieval_retry = "relaxed_inferred_filters_no_visible_evidence"
        template = self._template_registry.get(mode=request.synthesis_mode)
        review_insights = self._review_insight_builder.build(
            documents=evidence.visible_documents,
            user=request.user,
            include_reviews=request.include_reviews,
        )
        lens_result = self._lens_evidence_policy.apply(
            mode=request.synthesis_mode,
            evidence=evidence,
            review_insights=review_insights,
        )
        evidence = lens_result.evidence
        visible_results = self._reorder_results_for_evidence(
            visible_results=visible_results,
            evidence=evidence,
        )
        synthesis_prompt = self._prompt_builder.build(
            prompt=request.prompt,
            template=template,
            evidence=evidence,
            review_insights=review_insights,
            lens_context=lens_result.lens_context,
            model=request.model or level2_response.model_used or self._default_model,
        )
        return _PreparedLevel3Context(
            level2_response=level2_response,
            evidence=evidence,
            lens_context=lens_result.lens_context,
            visible_results=visible_results,
            template_version=template.version,
            review_insights=review_insights,
            synthesis_prompt=synthesis_prompt,
            retrieval_plan=retrieval_plan,
            retrieval_retry=retrieval_retry,
        )

    def _reorder_results_for_evidence(
        self,
        *,
        visible_results: list[DocumentResultDto],
        evidence: SearchLevel2EvidencePacketDto,
    ) -> list[DocumentResultDto]:
        evidence_order = {
            document.doc_id: index
            for index, document in enumerate([*evidence.visible_documents, *evidence.redacted_documents])
        }
        return sorted(
            visible_results,
            key=lambda result: (evidence_order.get(result.doc_id, len(evidence_order)), result.doc_id),
        )

    def _run_level2_evidence_search(
        self,
        *,
        request: SearchLevel3RequestDto,
        retrieval_plan: SearchLevel3RetrievalPlanDto,
        relax_inferred_filters: bool,
    ) -> tuple[SearchResponseDto, SearchLevel2EvidencePacketDto, list[DocumentResultDto]]:
        retrieval_limit = self._level2_retrieval_limit(request.limit)
        level2_response = self._search_level2_workflow.run(
            request=SearchRequestDto(
                prompt=request.prompt,
                semantic_query=retrieval_plan.retrieval_prompt,
                user=request.user,
                thread_id=request.thread_id,
                limit=retrieval_limit,
                model=request.model,
                debug=request.debug,
                context_doc_ids=request.context_doc_ids,
                filters=request.filters,
                filter_mode=request.filter_mode,
                retrieval_purpose="synthesis_evidence",
                relax_inferred_filters=relax_inferred_filters,
            )
        )
        level2_response = level2_response.model_copy(
            update={
                "results": self._synthesis_evidence_results(
                    results=level2_response.results,
                    limit=request.limit,
                )
            }
        )
        evidence = self._evidence_packet_builder.build(
            response=level2_response,
            prompt=request.prompt,
        )
        evidence = self._restrict_to_context_documents(
            evidence=evidence,
            context_doc_ids=request.context_doc_ids,
        )
        visible_results = self._restrict_results_to_evidence(
            response=level2_response,
            evidence=evidence,
        )
        return level2_response, evidence, visible_results

    def _level2_retrieval_limit(self, requested_limit: int) -> int:
        """Over-fetch internally so SL3 can find visible evidence behind blocked hits."""

        return min(50, max(requested_limit * 3, requested_limit + 10))

    def _synthesis_evidence_results(
        self,
        *,
        results: list[DocumentResultDto],
        limit: int,
    ) -> list[DocumentResultDto]:
        """Return a limited evidence set with visible documents when available.

        SL2 ranks allowed and blocked discovery cards together. That is correct
        for search, but synthesis needs at least some readable evidence. This
        method preserves the top-ranked shape while replacing the lowest-ranked
        blocked items when visible evidence exists just below the requested
        window.
        """

        if len(results) <= limit:
            return results
        selected = list(results[:limit])
        visible_count = sum(1 for result in selected if not result.is_redacted)
        available_visible = [result for result in results[limit:] if not result.is_redacted]
        target_visible = min(max(1, min(2, limit)), visible_count + len(available_visible))
        if visible_count >= target_visible:
            return selected

        needed = target_visible - visible_count
        replacement_indexes = [
            index
            for index in range(len(selected) - 1, -1, -1)
            if selected[index].is_redacted
        ][:needed]
        replacements = available_visible[:needed]
        for index, replacement in zip(replacement_indexes, reversed(replacements)):
            selected[index] = replacement
        return selected

    def _should_retry_relaxed_evidence(
        self,
        *,
        request: SearchLevel3RequestDto,
        evidence: SearchLevel2EvidencePacketDto,
    ) -> bool:
        return bool(
            not evidence.visible_documents
            and request.filters is None
            and not request.context_doc_ids
        )

    def _insufficient_evidence_response(
        self,
        *,
        request: SearchLevel3RequestDto,
        context: _PreparedLevel3Context,
    ) -> SearchLevel3ResponseDto:
        insufficient_reason = self._insufficient_evidence_reason(
            evidence=context.evidence,
            level2_response=context.level2_response,
        )
        answer_markdown = self._insufficient_evidence_memo(
            prompt=request.prompt,
            blocked_count=len(context.evidence.redacted_documents),
            reason=insufficient_reason,
        )
        audit_id = self._record_audit(
            request=request,
            evidence=context.evidence,
            review_insights=context.review_insights,
            template_version=context.template_version,
            model_used=(
                context.level2_response.model_used
                or request.model
                or self._default_model
            ),
            generated_citation_ids=[],
            missing_citation_ids=[],
            fallback_strategy="level3_insufficient_visible_evidence",
            retrieval_plan=context.retrieval_plan,
            retrieval_retry=context.retrieval_retry,
        )
        return self._response(
            request=request,
            level2_response=context.level2_response,
            evidence=context.evidence,
            review_insights=context.review_insights,
            answer_markdown=answer_markdown,
            template_version=context.template_version,
            audit_id=audit_id,
            visible_results=context.visible_results,
            retrieval_plan=context.retrieval_plan,
            debug_extra={
                "result_reason": "level3_insufficient_visible_evidence",
                "provider_called": False,
                "insufficient_evidence_reason": insufficient_reason,
                "retrieval_retry": context.retrieval_retry,
            },
        )

    def _complete_response(
        self,
        *,
        request: SearchLevel3RequestDto,
        context: _PreparedLevel3Context,
        answer_markdown: str,
        provider_called: bool,
        fallback_strategy: str | None = None,
        debug_extra: dict[str, Any] | None = None,
    ) -> SearchLevel3ResponseDto:
        citation_validation = self._citation_validator.validate(
            answer_markdown=answer_markdown,
            evidence=context.evidence,
        )
        effective_fallback_strategy = fallback_strategy or context.level2_response.fallback_strategy
        audit_id = self._record_audit(
            request=request,
            evidence=context.evidence,
            review_insights=context.review_insights,
            template_version=context.template_version,
            model_used=(
                request.model
                or context.level2_response.model_used
                or self._default_model
            ),
            generated_citation_ids=citation_validation.generated_citation_ids,
            missing_citation_ids=citation_validation.missing_citation_ids,
            fallback_strategy=effective_fallback_strategy,
            retrieval_plan=context.retrieval_plan,
            retrieval_retry=context.retrieval_retry,
        )
        return self._response(
            request=request,
            level2_response=context.level2_response,
            evidence=context.evidence,
            review_insights=context.review_insights,
            answer_markdown=answer_markdown,
            template_version=context.template_version,
            audit_id=audit_id,
            visible_results=context.visible_results,
            retrieval_plan=context.retrieval_plan,
            fallback_strategy=effective_fallback_strategy,
            debug_extra={
                "provider_called": provider_called,
                "generated_citation_ids": citation_validation.generated_citation_ids,
                "missing_citation_ids": citation_validation.missing_citation_ids,
                "retrieval_retry": context.retrieval_retry,
                **(debug_extra or {}),
            },
        )

    def _stream_event(self, event: str, data: dict[str, Any]) -> dict[str, Any]:
        return {"event": event, "data": data}

    def _restrict_to_context_documents(
        self,
        *,
        evidence: SearchLevel2EvidencePacketDto,
        context_doc_ids: list[str],
    ) -> SearchLevel2EvidencePacketDto:
        context_ids = {doc_id for doc_id in context_doc_ids if doc_id}
        if not context_ids:
            return evidence

        selected_visible = [
            document for document in evidence.visible_documents if document.doc_id in context_ids
        ]
        selected_redacted = [
            document for document in evidence.redacted_documents if document.doc_id in context_ids
        ]
        if not selected_visible and not selected_redacted:
            return evidence

        selected_ids = {document.doc_id for document in [*selected_visible, *selected_redacted]}
        selected_citations = [
            citation for citation in evidence.citations if citation.doc_id in selected_ids
        ]
        return evidence.model_copy(
            update={
                "citations": selected_citations,
                "visible_documents": selected_visible,
                "redacted_documents": selected_redacted,
            }
        )

    def _restrict_results_to_evidence(
        self,
        *,
        response: SearchResponseDto,
        evidence: SearchLevel2EvidencePacketDto,
    ) -> list[DocumentResultDto]:
        selected_ids = {
            document.doc_id
            for document in [*evidence.visible_documents, *evidence.redacted_documents]
        }
        if not selected_ids:
            return response.results
        return [result for result in response.results if result.doc_id in selected_ids]

    def _insufficient_evidence_memo(
        self,
        *,
        prompt: str,
        blocked_count: int,
        reason: str,
    ) -> str:
        if reason == "only_blocked_documents":
            reason = (
                f"Encontré {blocked_count} documento(s) potencialmente relevantes, "
                "pero su contenido no está disponible por permisos."
            )
            next_step = "Solicita acceso a esos documentos o usa filtros que prioricen evidencia visible."
        elif reason == "no_visible_documents_after_context_filter":
            reason = (
                "La búsqueda encontró resultados, pero ninguno de los documentos seleccionados "
                "quedó disponible como evidencia visible para esta síntesis."
            )
            next_step = "Quita o ajusta la selección de documentos, o solicita acceso si el documento elegido está restringido."
        else:
            reason = "No encontré documentos visibles ni candidatos bloqueados suficientes para sustentar el memo."
            next_step = "Acota el prompt con producto, dominio, tópico, canal o tipo documental."
        return (
            "## Evidencia insuficiente\n\n"
            f"No hay evidencia visible suficiente para redactar un memo consultivo sobre "
            f"\"{prompt}\".\n\n"
            f"{reason}\n\n"
            f"{next_step}"
        )

    def _stream_interrupted_memo(self, *, chunks: list[str]) -> str:
        warning = (
            "**Síntesis interrumpida:** La conexión con el proveedor se cerró antes "
            "de completar la respuesta. La evidencia y las citas siguen bajo las "
            "mismas reglas de acceso de Bindex."
        )
        partial_answer = "".join(chunks).strip()
        if partial_answer:
            return f"{partial_answer}\n\n---\n\n{warning}"
        return (
            "## Síntesis interrumpida\n\n"
            "La evidencia segura se recuperó, pero la generación se cortó antes de "
            "emitir contenido útil.\n\n"
            f"{warning}"
        )

    def _insufficient_evidence_reason(
        self,
        *,
        evidence: SearchLevel2EvidencePacketDto,
        level2_response: SearchResponseDto,
    ) -> str:
        if evidence.redacted_documents:
            return "only_blocked_documents"
        if not level2_response.results:
            return "no_candidates"
        return "no_visible_documents_after_context_filter"

    def _record_audit(
        self,
        *,
        request: SearchLevel3RequestDto,
        evidence: SearchLevel2EvidencePacketDto,
        review_insights: list[SearchLevel3ReviewInsightDto],
        template_version: str,
        model_used: str,
        generated_citation_ids: list[str],
        missing_citation_ids: list[str],
        fallback_strategy: str,
        retrieval_plan: SearchLevel3RetrievalPlanDto,
        retrieval_retry: str | None,
    ) -> str:
        prompt_excerpt = request.prompt[:240]
        prompt_hash = hashlib.sha256(request.prompt.encode("utf-8")).hexdigest()
        retrieval_prompt_hash = hashlib.sha256(
            retrieval_plan.retrieval_prompt.encode("utf-8")
        ).hexdigest()
        return self._audit_logger.record_event(
            event_type="search_level3_completed",
            payload={
                "person_id": request.user.person_id,
                "thread_id": evidence.thread_id,
                "prompt_excerpt": prompt_excerpt,
                "prompt_hash": prompt_hash,
                "retrieval_prompt_excerpt": retrieval_plan.retrieval_prompt[:240],
                "retrieval_prompt_hash": retrieval_prompt_hash,
                "retrieval_planner_version": retrieval_plan.planner_version,
                "retrieval_mode_terms": retrieval_plan.mode_terms,
                "retrieval_retry": retrieval_retry,
                "retrieval_purpose": "synthesis_evidence",
                "synthesis_mode": request.synthesis_mode,
                "template_version": template_version,
                "model_used": model_used,
                "visible_doc_ids": [document.doc_id for document in evidence.visible_documents],
                "redacted_doc_ids": [document.doc_id for document in evidence.redacted_documents],
                "review_summary_doc_ids": [
                    insight.doc_id
                    for insight in review_insights
                    if insight.review_count > 0 and insight.summary_text
                ],
                "generated_citation_ids": generated_citation_ids,
                "missing_citation_ids": missing_citation_ids,
                "fallback_strategy": fallback_strategy,
            },
        )

    def _response(
        self,
        *,
        request: SearchLevel3RequestDto,
        level2_response: SearchResponseDto,
        evidence: SearchLevel2EvidencePacketDto,
        review_insights: list[SearchLevel3ReviewInsightDto],
        answer_markdown: str,
        template_version: str,
        audit_id: str,
        visible_results: list[DocumentResultDto],
        retrieval_plan: SearchLevel3RetrievalPlanDto,
        fallback_strategy: str | None = None,
        debug_extra: dict[str, Any],
    ) -> SearchLevel3ResponseDto:
        effective_fallback_strategy = fallback_strategy or level2_response.fallback_strategy
        return SearchLevel3ResponseDto(
            thread_id=evidence.thread_id,
            answer_markdown=answer_markdown,
            citations=self._evidence_citations(evidence=evidence),
            review_insights=review_insights,
            evidence_documents=[*evidence.visible_documents, *evidence.redacted_documents],
            blocked_evidence_count=len(evidence.redacted_documents),
            synthesis_mode=request.synthesis_mode,
            template_version=template_version,
            model_used=request.model or level2_response.model_used or self._default_model,
            audit_id=audit_id,
            debug=self._debug_payload(
                request=request,
                evidence=evidence,
                level2_response=level2_response,
                retrieval_plan=retrieval_plan,
                debug_extra=debug_extra,
            )
            if request.debug
            else None,
            results=visible_results,
            interpreted_intent=level2_response.interpreted_intent,
            applied_filters=dict(level2_response.applied_filters),
            fallback_strategy=effective_fallback_strategy,
            blocked_by_policy_count=len(evidence.redacted_documents),
        )

    def _evidence_citations(
        self,
        *,
        evidence: SearchLevel2EvidencePacketDto,
    ) -> list[SearchLevel2EvidenceCitationDto]:
        """Return every safe evidence citation, including permission-limited docs.

        Redacted citations carry only metadata-safe references. The frontend uses
        them to open the inspector discovery card and request access, not to
        reveal protected content.
        """

        evidence_ids = {
            document.doc_id
            for document in [*evidence.visible_documents, *evidence.redacted_documents]
        }
        return [
            citation
            for citation in evidence.citations
            if citation.doc_id in evidence_ids
        ]

    def _debug_payload(
        self,
        *,
        request: SearchLevel3RequestDto,
        evidence: SearchLevel2EvidencePacketDto,
        level2_response: SearchResponseDto,
        retrieval_plan: SearchLevel3RetrievalPlanDto,
        debug_extra: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "prompt": request.prompt,
            "retrieval_prompt": retrieval_plan.retrieval_prompt,
            "retrieval_planner_version": retrieval_plan.planner_version,
            "retrieval_mode_terms": retrieval_plan.mode_terms,
            "selected_model": request.model or level2_response.model_used or self._default_model,
            "retrieval_purpose": "synthesis_evidence",
            "fallback_strategy": level2_response.fallback_strategy,
            "trace_steps": [
                "run_level2_retrieval",
                "build_safe_evidence_packet",
                "load_synthesis_template",
                "build_authorized_review_insights",
                "synthesize_consultative_memo",
                "validate_citations",
                "persist_level3_audit",
            ],
            "level2_audit_id": level2_response.audit_id,
            "visible_evidence_count": len(evidence.visible_documents),
            "blocked_evidence_count": len(evidence.redacted_documents),
            **debug_extra,
        }
