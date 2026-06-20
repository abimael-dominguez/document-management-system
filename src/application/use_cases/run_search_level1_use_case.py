"""Use case for deterministic Search Level 1 document search orchestration."""

from __future__ import annotations

from datetime import datetime, timezone
from dataclasses import replace
from typing import Any
from uuid import uuid4

from src.application.dtos.catalog_context_dto import CatalogContextDto
from src.application.dtos.graph_recommendation_dto import GraphRecommendationRequestDto
from src.application.dtos.search_debug_dto import SearchDebugDto, SearchDebugQueryDto
from src.application.dtos.search_intent_dto import SearchCapabilityFiltersDto, SearchIntentDto
from src.application.dtos.search_request_dto import SearchRequestDto
from src.application.dtos.search_response_dto import (
    SearchGuidanceDto,
    SearchResponseDto,
)
from src.application.exceptions.model_not_allowed import ModelNotAllowedError
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.catalog_provider import CatalogProvider
from src.application.interfaces.document_repository import DocumentRepository
from src.application.interfaces.intent_parser import IntentParser
from src.application.interfaces.security_alert_repository import SecurityAlertRepository
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.application.services.search_level1_aggregate_builder import SearchLevel1AggregateBuilder
from src.application.services.search_level1_intent_normalizer import SearchLevel1IntentNormalizer
from src.application.use_cases.get_graph_recommendations_use_case import GetGraphRecommendationsUseCase
from src.domain.entities.document_candidate import DocumentCandidate
from src.domain.entities.search_filters import SearchFilters
from src.domain.entities.security_alert import SecurityAlert
from src.domain.entities.user_context import UserContext
from src.domain.exceptions.invalid_intent import InvalidIntentError
from src.domain.services.access_policy_service import AccessPolicyService
from src.domain.services.document_ranker import DocumentRanker
from src.domain.services.intent_security_service import IntentSecurityService
from src.domain.services.text_relevance_policy import TextRelevancePolicy


class RunSearchLevel1UseCase:
    """Execute controlled retrieval, ABAC, ranking, response mapping, and audit."""

    def __init__(
        self,
        *,
        catalog_provider: CatalogProvider,
        intent_parser: IntentParser,
        document_repository: DocumentRepository,
        audit_logger: AuditLogger,
        access_policy_service: AccessPolicyService,
        document_ranker: DocumentRanker,
        intent_security_service: IntentSecurityService,
        document_result_mapper: DocumentResultMapper,
        intent_normalizer: SearchLevel1IntentNormalizer,
        text_relevance_policy: TextRelevancePolicy,
        aggregate_builder: SearchLevel1AggregateBuilder,
        default_model: str,
        allowed_models: list[str],
        debug_responses_enabled: bool = False,
        graph_recommendations_use_case: GetGraphRecommendationsUseCase | None = None,
        security_alert_repository: SecurityAlertRepository | None = None,
    ) -> None:
        self._catalog_provider = catalog_provider
        self._intent_parser = intent_parser
        self._document_repository = document_repository
        self._audit_logger = audit_logger
        self._access_policy_service = access_policy_service
        self._document_ranker = document_ranker
        self._intent_security_service = intent_security_service
        self._document_result_mapper = document_result_mapper
        self._intent_normalizer = intent_normalizer
        self._text_relevance_policy = text_relevance_policy
        self._aggregate_builder = aggregate_builder
        self._default_model = default_model
        self._allowed_models = set(allowed_models)
        self._debug_responses_enabled = debug_responses_enabled
        self._graph_recommendations_use_case = graph_recommendations_use_case
        self._security_alert_repository = security_alert_repository

    def run(self, *, request: SearchRequestDto) -> SearchResponseDto:
        """Run Search Level 1 without free-form LLM query code or embeddings."""

        thread_id = request.thread_id or f"thread_{uuid4().hex}"
        self._raise_security_alert_if_needed(request=request, thread_id=thread_id)
        trusted_user = self._document_repository.get_user_context(person_id=request.user.person_id)
        if not trusted_user:
            raise PermissionError("Unknown or inactive Bindex user.")

        selected_model = self._resolve_model(request.model)
        catalog = self._catalog_provider.get_search_context()
        parsed_intent = self._intent_parser.parse(
            prompt=request.prompt,
            catalog=catalog,
            model=selected_model,
        )
        intent, filters = self._validate_intent(
            parsed_intent,
            catalog,
            request.prompt,
            explicit_filters=request.filters,
            filter_mode=request.filter_mode,
            context_doc_ids=request.context_doc_ids,
            retrieval_purpose=request.retrieval_purpose,
            relax_inferred_filters=request.relax_inferred_filters,
        )
        blocked_discovery_mode = self._looks_like_blocked_discovery_prompt(request.prompt)
        applied_filters = self._applied_filters(filters)
        answer_type = "documents"
        results = []
        aggregate = None
        recommendations = None
        guidance = None
        blocked_count = 0
        fallback_strategy = "none"
        query_debugs: list[SearchDebugQueryDto] = []
        text_relevance_debug: dict[str, Any] | None = None

        if intent.intent == "guided_limit":
            answer_type = "guided_limit"
            guidance = self._build_guidance(intent=intent)
            query_debugs = [self._planner_debug(intent=intent, request=request)]
        elif intent.intent == "related_recommendations":
            answer_type = "recommendations"
            recommendations, guidance, query_debugs = self._run_related_recommendations(request=request)
            if guidance:
                answer_type = "guided_limit"
            blocked_count = recommendations.blocked_by_policy_count if recommendations else 0
        elif intent.intent == "document_analytics":
            answer_type = "aggregate"
            candidates, query_debugs = self._retrieve_analytics_candidates(
                filters=filters,
                trusted_user=trusted_user,
            )
            access_resolved_candidates, blocked_count = self._apply_abac(
                candidates,
                trusted_user,
                include_blocked=True,
            )
            aggregate = self._aggregate_builder.build(
                intent=intent,
                filters=filters,
                candidates=access_resolved_candidates,
                blocked_count=blocked_count,
                row_limit=request.limit,
            )
        else:
            candidates, fallback_strategy, query_debugs = self._retrieve_candidates(
                request=request,
                filters=filters,
                trusted_user=trusted_user,
            )
            if request.relax_inferred_filters and fallback_strategy == "none":
                fallback_strategy = "relaxed_inferred_filters"
            candidates, text_relevance_debug = self._text_relevance_policy.apply(
                candidates=candidates,
                filters=filters,
            )
            if text_relevance_debug:
                query_debugs = self._attach_text_relevance_debug(
                    query_debugs=query_debugs,
                    text_relevance_debug=text_relevance_debug,
                )
            access_resolved_candidates, blocked_count = self._apply_abac(
                candidates,
                trusted_user,
                include_blocked=True,
            )
            if blocked_discovery_mode:
                access_resolved_candidates = [
                    candidate
                    for candidate in access_resolved_candidates
                    if not self._candidate_allowed(candidate)
                ]
            ranked_candidates = self._document_ranker.rank(access_resolved_candidates, filters)
            results = [self._document_result_mapper.to_result(candidate) for candidate in ranked_candidates]

        debug = self._build_response_debug(
            request=request,
            selected_model=selected_model,
            fallback_strategy=fallback_strategy,
            query_debugs=query_debugs,
            intent=intent,
            filters=filters,
            answer_type=answer_type,
            text_relevance_debug=text_relevance_debug,
        )
        response = SearchResponseDto(
            thread_id=thread_id,
            interpreted_intent=intent,
            answer_type=answer_type,
            results=results,
            aggregate=aggregate,
            recommendations=recommendations,
            guidance=guidance,
            applied_filters=applied_filters,
            fallback_strategy=fallback_strategy,
            blocked_by_policy_count=blocked_count,
            model_used=selected_model,
            debug=debug if request.debug and self._debug_responses_enabled else None,
            audit_id="pending",
        )
        audit_id = self._audit_logger.record_event(
            event_type="search_level1_completed",
            payload={
                "thread_id": thread_id,
                "person_id": request.user.person_id,
                "prompt": request.prompt,
                "retrieval_purpose": request.retrieval_purpose,
                "relax_inferred_filters": request.relax_inferred_filters,
                "interpreted_intent": intent.model_dump(),
                "applied_filters": applied_filters,
                "answer_type": answer_type,
                "returned_doc_ids": [result.doc_id for result in results],
                "redacted_doc_ids": [result.doc_id for result in results if result.is_redacted],
                "aggregate": aggregate.model_dump() if aggregate else None,
                "recommendation_doc_ids": [
                    recommendation.document.doc_id
                    for recommendation in recommendations.recommendations
                ]
                if recommendations
                else [],
                "guidance": guidance.model_dump() if guidance else None,
                "blocked_by_policy_count": blocked_count,
                "fallback_strategy": fallback_strategy,
                "model_used": selected_model,
                "query_debug": self._build_response_debug(
                    request=request,
                    selected_model=selected_model,
                    fallback_strategy=fallback_strategy,
                    query_debugs=query_debugs,
                    intent=intent,
                    filters=filters,
                    answer_type=answer_type,
                    text_relevance_debug=text_relevance_debug,
                ).model_dump(),
                "debug_requested": request.debug,
                "debug_response_enabled": self._debug_responses_enabled,
            },
        )
        return response.model_copy(update={"audit_id": audit_id})

    def _raise_security_alert_if_needed(self, *, request: SearchRequestDto, thread_id: str) -> None:
        signal = self._intent_security_service.inspect_prompt(request.prompt)
        if not signal:
            return
        audit_id = self._audit_logger.record_event(
            event_type="security_guardrail_triggered",
            payload={
                "thread_id": thread_id,
                "person_id": request.user.person_id,
                "alert_type": signal.alert_type,
                "severity": signal.severity,
                "trigger_terms": signal.trigger_terms,
                "prompt_excerpt": signal.prompt_excerpt,
                "prompt_hash": signal.prompt_hash,
                "endpoint": "POST /search/level-1",
            },
        )
        alert = SecurityAlert(
            alert_id=f"security_alert_{uuid4().hex}",
            person_id=request.user.person_id,
            alert_type=signal.alert_type,
            severity=signal.severity,
            status="OPEN",
            prompt_excerpt=signal.prompt_excerpt,
            prompt_hash=signal.prompt_hash,
            trigger_terms=signal.trigger_terms,
            created_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            endpoint="POST /search/level-1",
            thread_id=thread_id,
            audit_id=audit_id,
        )
        if self._security_alert_repository:
            self._security_alert_repository.create_security_alert(alert=alert)
        raise InvalidIntentError(
            "Prompt triggered a Search Level 1 guardrail.",
            reason="security_guardrail_triggered",
            public_message=(
                "Bindex bloqueó una petición fuera de la superficie segura de consulta "
                "y registró una alerta mínima para revisión."
            ),
            alert_type=signal.alert_type,
            severity=signal.severity,
        )

    def _validate_intent(
        self,
        intent: SearchIntentDto,
        catalog: CatalogContextDto,
        prompt: str,
        *,
        explicit_filters: SearchCapabilityFiltersDto | None = None,
        filter_mode: str = "merge",
        context_doc_ids: list[str] | None = None,
        retrieval_purpose: str = "interactive",
        relax_inferred_filters: bool = False,
    ) -> tuple[SearchIntentDto, SearchFilters]:
        """Normalize, validate, and optionally reshape the planner intent.

        In normal interactive mode, analytics/recommendation/guided intents keep
        their original capability. In ``synthesis_evidence`` mode, only trusted
        internal callers such as SL3 may ask L1 to reshape safe read-only
        capabilities into document retrieval so the synthesis layer receives
        citable evidence instead of aggregate-only UI payloads.
        """

        intent = self._intent_normalizer.normalize_intent(intent, catalog)
        intent = self._intent_normalizer.enrich_from_prompt(intent, catalog, prompt)
        intent = self._intent_normalizer.normalize_intent(intent, catalog)
        if explicit_filters is not None:
            intent = self._intent_normalizer.apply_explicit_filters(
                intent,
                explicit_filters=explicit_filters,
                filter_mode=filter_mode,
            )
            intent = self._intent_normalizer.normalize_intent(intent, catalog)
        intent = self._recover_benign_blocked_intent(intent, prompt)
        intent = self._coerce_blocked_discovery_intent(intent, prompt)
        intent = self._coerce_contextless_recommendation_intent(
            intent,
            prompt,
            context_doc_ids=context_doc_ids or [],
        )
        valid_topics = {topic.topic_id for topic in catalog.topics}
        valid_domains = {domain.domain_id for domain in catalog.domains}
        valid_collections = {collection.collection_id for collection in catalog.collections}
        valid_sensitivity = set(catalog.sensitivity_levels)
        valid_file_types = set(catalog.file_types)
        valid_compliance_policies = set(catalog.compliance_policies)
        valid_lifecycle_statuses = set(catalog.lifecycle_statuses)
        valid_source_systems = set(catalog.source_systems)
        valid_encryption_methods = set(catalog.encryption_methods)
        valid_tags = set(catalog.tags)
        valid_group_by = {
            None,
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
        }
        valid_operations = {None, "count", "breakdown", "top", "coverage"}

        if explicit_filters is None and self._intent_normalizer.looks_like_read_only_search(prompt, intent):
            intent = self._drop_invalid_inferred_filters(
                intent=intent,
                prompt=prompt,
                valid_topics=valid_topics,
                valid_domains=valid_domains,
                valid_collections=valid_collections,
                valid_sensitivity=valid_sensitivity,
                valid_file_types=valid_file_types,
                valid_compliance_policies=valid_compliance_policies,
                valid_lifecycle_statuses=valid_lifecycle_statuses,
                valid_source_systems=valid_source_systems,
                valid_encryption_methods=valid_encryption_methods,
                valid_tags=valid_tags,
            )

        if retrieval_purpose == "synthesis_evidence":
            intent = self._coerce_synthesis_evidence_intent(intent, prompt)
            if intent.intent == "document_search":
                intent = intent.model_copy(
                    update={
                        "filters": self._synthesis_evidence_filters(intent.filters, prompt),
                    }
                )
            if relax_inferred_filters and explicit_filters is None and intent.intent == "document_search":
                intent = self._relax_inferred_synthesis_filters(intent)

        invalid_topics = [topic for topic in intent.filters.topics if topic not in valid_topics]
        if invalid_topics:
            raise InvalidIntentError(f"Invalid topic IDs: {invalid_topics}")
        invalid_domains = [domain for domain in intent.filters.domains if domain not in valid_domains]
        if invalid_domains:
            raise InvalidIntentError(f"Invalid domain IDs: {invalid_domains}")
        invalid_collections = [
            collection for collection in intent.filters.collections if collection not in valid_collections
        ]
        if invalid_collections:
            raise InvalidIntentError(f"Invalid collection IDs: {invalid_collections}")
        invalid_sensitivity = [
            sensitivity for sensitivity in intent.filters.sensitivity_levels if sensitivity not in valid_sensitivity
        ]
        if invalid_sensitivity:
            raise InvalidIntentError(f"Invalid sensitivity levels: {invalid_sensitivity}")
        invalid_file_types = [
            file_type for file_type in intent.filters.file_types if valid_file_types and file_type not in valid_file_types
        ]
        if invalid_file_types:
            raise InvalidIntentError(f"Invalid file types: {invalid_file_types}")
        invalid_compliance_policies = [
            policy for policy in intent.filters.compliance_policies if policy not in valid_compliance_policies
        ]
        if invalid_compliance_policies:
            raise InvalidIntentError(f"Invalid compliance policies: {invalid_compliance_policies}")
        invalid_lifecycle_statuses = [
            status for status in intent.filters.lifecycle_statuses if status not in valid_lifecycle_statuses
        ]
        if invalid_lifecycle_statuses:
            raise InvalidIntentError(f"Invalid lifecycle statuses: {invalid_lifecycle_statuses}")
        invalid_source_systems = [
            system for system in intent.filters.source_systems if system not in valid_source_systems
        ]
        if invalid_source_systems:
            raise InvalidIntentError(f"Invalid source systems: {invalid_source_systems}")
        invalid_encryption_methods = [
            method for method in intent.filters.encryption_methods if method not in valid_encryption_methods
        ]
        if invalid_encryption_methods:
            raise InvalidIntentError(f"Invalid encryption methods: {invalid_encryption_methods}")
        invalid_tags = [tag for tag in intent.filters.tags if tag not in valid_tags]
        if invalid_tags:
            raise InvalidIntentError(f"Invalid tags: {invalid_tags}")
        if intent.group_by not in valid_group_by:
            raise InvalidIntentError(f"Invalid group_by: {intent.group_by}")
        if intent.operation not in valid_operations:
            raise InvalidIntentError(f"Invalid operation: {intent.operation}")

        filters = SearchFilters(
            intent=intent.intent,
            topic_ids=intent.filters.topics,
            domain_id=intent.filters.domain,
            domain_ids=intent.filters.domains,
            collection_id=intent.filters.collection,
            collection_ids=intent.filters.collections,
            sensitivity_level=intent.filters.sensitivity_level,
            sensitivity_levels=intent.filters.sensitivity_levels,
            file_type=intent.filters.file_type,
            file_types=intent.filters.file_types,
            compliance_policy=intent.filters.compliance_policy,
            compliance_policies=intent.filters.compliance_policies,
            lifecycle_status=intent.filters.lifecycle_status,
            lifecycle_statuses=intent.filters.lifecycle_statuses,
            source_system=intent.filters.source_system,
            source_systems=intent.filters.source_systems,
            encryption_method=intent.filters.encryption_method,
            encryption_methods=intent.filters.encryption_methods,
            tags=intent.filters.tags,
            legal_hold=intent.filters.legal_hold,
            is_externally_visible=intent.filters.is_externally_visible,
            review_required=intent.filters.review_required,
            free_text=None if intent.intent == "document_analytics" else intent.filters.free_text,
        )
        self._intent_security_service.validate_filters(filters)
        return intent, filters

    def _relax_inferred_synthesis_filters(self, intent: SearchIntentDto) -> SearchIntentDto:
        """Drop content filters inferred too narrowly during SL3 evidence retry.

        This preserves governance, source, lifecycle, and security-related
        filters. The caller only enables it when no explicit chips or pinned
        documents exist, so user-selected constraints remain authoritative.
        """

        filters = intent.filters.model_copy(
            update={
                "topics": [],
                "domain": None,
                "domains": [],
                "collection": None,
                "collections": [],
                "tags": [],
                "free_text": None,
            }
        )
        return intent.model_copy(update={"filters": filters})

    def _drop_invalid_inferred_filters(
        self,
        *,
        intent: SearchIntentDto,
        prompt: str,
        valid_topics: set[str],
        valid_domains: set[str],
        valid_collections: set[str],
        valid_sensitivity: set[str],
        valid_file_types: set[str],
        valid_compliance_policies: set[str],
        valid_lifecycle_statuses: set[str],
        valid_source_systems: set[str],
        valid_encryption_methods: set[str],
        valid_tags: set[str],
    ) -> SearchIntentDto:
        """Degrade hallucinated parser filters to free text for benign searches.

        Catalog validation remains strict for user-selected chips. This recovery
        only applies to model-inferred values, so a harmless prompt like
        "inversiones en cripto" does not fail because the parser guessed a tag
        that is not part of Bindex catalogs.
        """

        filters = intent.filters
        topic_ids = [topic for topic in filters.topics if topic in valid_topics]
        domain_ids = [domain for domain in filters.domains if domain in valid_domains]
        collection_ids = [collection for collection in filters.collections if collection in valid_collections]
        sensitivity_levels = [level for level in filters.sensitivity_levels if level in valid_sensitivity]
        file_types = [
            file_type
            for file_type in filters.file_types
            if not valid_file_types or file_type in valid_file_types
        ]
        compliance_policies = [
            policy for policy in filters.compliance_policies if policy in valid_compliance_policies
        ]
        lifecycle_statuses = [
            status for status in filters.lifecycle_statuses if status in valid_lifecycle_statuses
        ]
        source_systems = [system for system in filters.source_systems if system in valid_source_systems]
        encryption_methods = [method for method in filters.encryption_methods if method in valid_encryption_methods]
        tags = [tag for tag in filters.tags if tag in valid_tags]
        recovered_filters = filters.model_copy(
            update={
                "topics": topic_ids,
                "domain": filters.domain if filters.domain in valid_domains else self._intent_normalizer.first_or_none(domain_ids),
                "domains": domain_ids,
                "collection": filters.collection
                if filters.collection in valid_collections
                else self._intent_normalizer.first_or_none(collection_ids),
                "collections": collection_ids,
                "sensitivity_level": filters.sensitivity_level
                if filters.sensitivity_level in valid_sensitivity
                else self._intent_normalizer.first_or_none(sensitivity_levels),
                "sensitivity_levels": sensitivity_levels,
                "file_type": filters.file_type
                if not valid_file_types or filters.file_type in valid_file_types
                else self._intent_normalizer.first_or_none(file_types),
                "file_types": file_types,
                "compliance_policy": filters.compliance_policy
                if filters.compliance_policy in valid_compliance_policies
                else self._intent_normalizer.first_or_none(compliance_policies),
                "compliance_policies": compliance_policies,
                "lifecycle_status": filters.lifecycle_status
                if filters.lifecycle_status in valid_lifecycle_statuses
                else self._intent_normalizer.first_or_none(lifecycle_statuses),
                "lifecycle_statuses": lifecycle_statuses,
                "source_system": filters.source_system
                if filters.source_system in valid_source_systems
                else self._intent_normalizer.first_or_none(source_systems),
                "source_systems": source_systems,
                "encryption_method": filters.encryption_method
                if filters.encryption_method in valid_encryption_methods
                else self._intent_normalizer.first_or_none(encryption_methods),
                "encryption_methods": encryption_methods,
                "tags": tags,
                "free_text": filters.free_text,
            }
        )
        if not recovered_filters.free_text and not self._has_catalog_filters(recovered_filters):
            recovered_filters = recovered_filters.model_copy(update={"free_text": prompt})
        return intent.model_copy(update={"filters": recovered_filters})

    def _retrieve_candidates(
        self,
        *,
        request: SearchRequestDto,
        filters: SearchFilters,
        trusted_user: UserContext,
    ) -> tuple[list[DocumentCandidate], str, list[SearchDebugQueryDto]]:
        retrieval_filters = self._retrieval_filters(filters)
        query_debugs = [
            self._document_repository.describe_search_query(
                filters=retrieval_filters,
                user=trusted_user,
                limit=request.limit,
            )
        ]
        candidates = self._document_repository.search_candidates(
            filters=retrieval_filters,
            user=trusted_user,
            limit=request.limit,
        )
        fallback_strategy = "none"
        if not candidates and self._should_relax(retrieval_filters):
            relaxed = self._relaxed_filters(filters)
            if relaxed == retrieval_filters:
                return candidates, fallback_strategy, query_debugs
            query_debugs.append(
                self._document_repository.describe_search_query(
                    filters=relaxed,
                    user=trusted_user,
                    limit=request.limit,
                )
            )
            candidates = self._document_repository.search_candidates(
                filters=relaxed,
                user=trusted_user,
                limit=request.limit,
            )
            fallback_strategy = "relaxed_relevance_filters"
        return candidates, fallback_strategy, query_debugs

    def _retrieve_analytics_candidates(
        self,
        *,
        filters: SearchFilters,
        trusted_user: UserContext,
    ) -> tuple[list[DocumentCandidate], list[SearchDebugQueryDto]]:
        scan_limit = 5000
        retrieval_filters = replace(self._retrieval_filters(filters), free_text=None)
        query_debug = self._document_repository.describe_search_query(
            filters=retrieval_filters,
            user=trusted_user,
            limit=scan_limit,
        ).model_copy(update={"query_name": "search_level1_document_analytics_scan"})
        candidates = self._document_repository.search_candidates(
            filters=retrieval_filters,
            user=trusted_user,
            limit=scan_limit,
        )
        return candidates, [query_debug]

    def _run_related_recommendations(
        self,
        *,
        request: SearchRequestDto,
    ):
        context_doc_ids = self._dedupe_doc_ids(request.context_doc_ids)
        if not self._graph_recommendations_use_case or not context_doc_ids:
            guidance = SearchGuidanceDto(
                title="Primero ejecuta una búsqueda",
                message=(
                    "El recommender usa los documentos visibles de la búsqueda actual como semillas. "
                    "Ejecuta una búsqueda documental y después pide recomendaciones cercanas."
                ),
                suggested_prompts=[
                    "Muéstrame documentos del dominio Crédito Automotriz.",
                    "Busca tarjetas de crédito con recompensas y pagos.",
                    "Recomienda documentos cercanos a los resultados actuales.",
                ],
            )
            return None, guidance, [self._planner_debug_for_name("search_level1_recommendations_missing_context", request)]

        recommendation_request = GraphRecommendationRequestDto(
            seed_doc_ids=context_doc_ids[:3],
            excluded_doc_ids=context_doc_ids,
            limit=min(request.limit, 20),
            debug=request.debug,
        )
        recommendations = self._graph_recommendations_use_case.run(
            request=recommendation_request,
            user=request.user,
        )
        if recommendations.debug and recommendations.debug.executed_query:
            query_debugs = [recommendations.debug.executed_query]
        else:
            query_debugs = [
                SearchDebugQueryDto(
                    query_name="search_level1_related_recommendations",
                    query_language="planner",
                    query_code="Delegated to controlled graph recommendation capability.",
                    parameters={
                        "seed_doc_ids": context_doc_ids[:3],
                        "excluded_doc_ids": context_doc_ids,
                        "limit": min(request.limit, 20),
                    },
                )
            ]
        return recommendations, None, query_debugs

    def _candidate_allowed(self, candidate: DocumentCandidate) -> bool:
        return candidate.access_decision.allowed if candidate.access_decision else True

    def _build_guidance(self, *, intent: SearchIntentDto) -> SearchGuidanceDto:
        if intent.doc_id:
            return SearchGuidanceDto(
                title="Explicación de acceso en roadmap",
                message=(
                    f"Detecté que quieres explicar el acceso de {intent.doc_id}. "
                    "Search Level 1 ya protege la búsqueda con política, pero la explicación puntual por documento "
                    "se implementará como una capacidad separada para mostrar reglas, overrides y motivos sin exponer datos sensibles."
                ),
                suggested_prompts=[
                    "Muéstrame documentos Confidential que pueda ver.",
                    "¿Cuántos documentos están bloqueados por política?",
                    "Muéstrame documentos del dominio Cuentas y TDD con sensibilidad Internal.",
                ],
            )
        if intent.review_query:
            return SearchGuidanceDto(
                title="Búsqueda de reviews en roadmap",
                message=(
                    "Detecté una búsqueda dentro de reviews. Hoy las reviews se exploran desde el inspector de un documento; "
                    "la búsqueda transversal de reviews quedará como una capacidad controlada posterior."
                ),
                suggested_prompts=[
                    "Busca documentos de crédito automotriz sobre enganche y seguro de auto.",
                    "¿Cuántos documentos hay por dominio?",
                    "Muéstrame documentos del dominio Tarjetas TdC.",
                ],
            )
        return SearchGuidanceDto(
            title="Capacidad reconocida, todavía no habilitada",
            message=(
                "La pregunta es razonable, pero esta capacidad aún no está activa en Search Level 1. "
                "Puedes usar búsqueda documental, conteos, distribuciones o recomendaciones cercanas."
            ),
            suggested_prompts=[
                "¿Cuántos documentos hay por dominio?",
                "Busca tarjetas de crédito con recompensas y pagos.",
                "Recomienda documentos cercanos a los resultados actuales.",
            ],
        )

    def _dedupe_doc_ids(self, doc_ids: list[str]) -> list[str]:
        deduped: list[str] = []
        for doc_id in doc_ids:
            normalized = doc_id.strip().upper()
            if normalized and normalized not in deduped:
                deduped.append(normalized)
        return deduped

    def _apply_abac(
        self,
        candidates: list[DocumentCandidate],
        trusted_user: UserContext,
        *,
        include_blocked: bool = False,
    ) -> tuple[list[DocumentCandidate], int]:
        """Apply ABAC to candidates.

        Normal analytics and recommendation flows receive only allowed
        candidates. Document search can opt into redacted blocked hits so the
        UI can show relevance signals without exposing protected content.
        """

        allowed = []
        blocked = 0
        for candidate in candidates:
            decision = self._access_policy_service.resolve(trusted_user, candidate.access_facts)
            candidate_with_decision = replace(candidate, access_decision=decision)
            if decision.allowed:
                allowed.append(candidate_with_decision)
            else:
                blocked += 1
                if include_blocked:
                    allowed.append(candidate_with_decision)
        return allowed, blocked

    def _attach_text_relevance_debug(
        self,
        *,
        query_debugs: list[SearchDebugQueryDto],
        text_relevance_debug: dict[str, Any],
    ) -> list[SearchDebugQueryDto]:
        if not query_debugs:
            return query_debugs
        updated = list(query_debugs)
        latest = updated[-1]
        next_parameters = dict(latest.parameters)
        next_parameters["text_relevance"] = text_relevance_debug
        updated[-1] = latest.model_copy(update={"parameters": next_parameters})
        return updated

    def _build_response_debug(
        self,
        *,
        request: SearchRequestDto,
        selected_model: str,
        fallback_strategy: str,
        query_debugs: list[SearchDebugQueryDto],
        intent: SearchIntentDto,
        filters: SearchFilters,
        answer_type: str,
        text_relevance_debug: dict[str, Any] | None = None,
    ) -> SearchDebugDto:
        return SearchDebugDto(
            prompt=request.prompt,
            selected_model=selected_model,
            fallback_strategy=fallback_strategy,
            retrieval_purpose=request.retrieval_purpose,
            explain_plan=self._build_explain_plan(
                request=request,
                intent=intent,
                filters=filters,
                answer_type=answer_type,
                text_relevance_debug=text_relevance_debug,
            ),
            executed_query=query_debugs[-1],
            attempted_queries=query_debugs,
        )

    def _build_explain_plan(
        self,
        *,
        request: SearchRequestDto,
        intent: SearchIntentDto,
        filters: SearchFilters,
        answer_type: str,
        text_relevance_debug: dict[str, Any] | None = None,
    ):
        if intent.intent == "document_analytics":
            query_strategy = (
                "Controlled analytics scan with catalog filters, ABAC post-filtering, "
                "and deterministic aggregation in the application layer."
            )
            steps = [
                "Classify natural language into document_analytics.",
                "Normalize filters against Bindex catalogs.",
                "Run a backend-owned read-only query template.",
                "Apply access policy before counting visible documents.",
                "Return only aggregate buckets and blocked counts.",
            ]
            limitations = [
                "Analytics is capped by the controlled scan window until a native aggregate repository is added.",
            ]
        elif intent.intent == "related_recommendations":
            query_strategy = (
                "Controlled graph recommender using current result IDs as context, "
                "with Jaccard/Cosine topic similarity."
            )
            steps = [
                "Use visible result IDs from the current search as recommendation context.",
                "Pick the first three documents as seeds.",
                "Exclude all already visible documents.",
                "Run the graph recommender and apply access policy.",
            ]
            limitations = [
                "Requires at least one visible result from a previous document search.",
            ]
        elif intent.intent == "guided_limit":
            query_strategy = "No graph query. Planner returns a guided answer for a known future capability."
            steps = [
                "Recognize the user's requested capability.",
                "Avoid unsafe or unsupported query execution.",
                "Return practical supported alternatives.",
            ]
            limitations = ["Capability recognized but not implemented in this Search Level 1 release."]
        else:
            query_strategy = "Controlled document retrieval query with deterministic filters and ABAC."
            steps = [
                "Classify natural language into document_search.",
                "Normalize filters against Bindex catalogs.",
                "Run a backend-owned read-only query template.",
                "Apply deterministic Soft AND text coverage before ABAC and ranking.",
                "Apply access policy before ranking.",
                "Rank allowed and blocked matches together.",
                "Return allowed documents with content and blocked documents as redacted discovery cards.",
            ]
            limitations = []
            if text_relevance_debug and text_relevance_debug.get("no_results_reason") == "low_text_coverage":
                limitations.append("No visible results met the minimum textual coverage policy for this prompt.")

        return {
            "capability": intent.intent,
            "answer_type": answer_type,
            "operation": intent.operation,
            "group_by": intent.group_by,
            "filters": self._applied_filters(filters),
            "context_doc_ids": self._dedupe_doc_ids(request.context_doc_ids),
            "query_strategy": query_strategy,
            "safety": [
                "LLM returns a structured plan, never raw query code.",
                "Backend validates capability and catalog values before querying.",
                "Only read-only, backend-owned query templates can execute.",
                "ABAC is enforced before documents or aggregates are exposed.",
                "Blocked search hits expose only safe discovery signals; protected content and detail endpoints remain blocked.",
            ],
            "execution_steps": steps,
            "limitations": limitations,
        }

    def _planner_debug(self, *, intent: SearchIntentDto, request: SearchRequestDto) -> SearchDebugQueryDto:
        return SearchDebugQueryDto(
            query_name=f"search_level1_{intent.intent}",
            query_language="planner",
            query_code="No graph query executed; capability resolved by the controlled planner.",
            parameters={
                "prompt": request.prompt,
                "retrieval_purpose": request.retrieval_purpose,
                "intent": intent.intent,
                "operation": intent.operation,
                "group_by": intent.group_by,
                "filters": intent.filters.model_dump(),
                "doc_id": intent.doc_id,
                "review_query": intent.review_query,
            },
        )

    def _planner_debug_for_name(self, query_name: str, request: SearchRequestDto) -> SearchDebugQueryDto:
        return SearchDebugQueryDto(
            query_name=query_name,
            query_language="planner",
            query_code="No graph query executed; missing capability context.",
            parameters={
                "prompt": request.prompt,
                "retrieval_purpose": request.retrieval_purpose,
                "context_doc_ids": request.context_doc_ids,
            },
        )

    def _applied_filters(self, filters: SearchFilters) -> dict[str, Any]:
        return {
            "intent": filters.intent,
            "topics": filters.topic_ids,
            "domain": filters.domain_id,
            "domains": filters.domain_ids,
            "collection": filters.collection_id,
            "collections": filters.collection_ids,
            "sensitivity_level": filters.sensitivity_level,
            "sensitivity_levels": filters.sensitivity_levels,
            "file_type": filters.file_type,
            "file_types": filters.file_types,
            "compliance_policy": filters.compliance_policy,
            "compliance_policies": filters.compliance_policies,
            "lifecycle_status": filters.lifecycle_status,
            "lifecycle_statuses": filters.lifecycle_statuses,
            "source_system": filters.source_system,
            "source_systems": filters.source_systems,
            "encryption_method": filters.encryption_method,
            "encryption_methods": filters.encryption_methods,
            "tags": filters.tags,
            "legal_hold": filters.legal_hold,
            "is_externally_visible": filters.is_externally_visible,
            "review_required": filters.review_required,
            "free_text": filters.free_text,
        }

    def _should_relax(self, filters: SearchFilters) -> bool:
        return bool(
            filters.topic_ids
            or filters.domain_id
            or filters.domain_ids
            or filters.collection_id
            or filters.collection_ids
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
            or filters.legal_hold is not None
            or filters.is_externally_visible is not None
            or filters.review_required is not None
            or filters.free_text
        )

    def _relaxed_filters(self, filters: SearchFilters) -> SearchFilters:
        return SearchFilters(
            intent=filters.intent,
            sensitivity_level=filters.sensitivity_level,
            sensitivity_levels=filters.sensitivity_levels,
            file_type=filters.file_type,
            file_types=filters.file_types,
            compliance_policy=filters.compliance_policy,
            compliance_policies=filters.compliance_policies,
            lifecycle_status=filters.lifecycle_status,
            lifecycle_statuses=filters.lifecycle_statuses,
            source_system=filters.source_system,
            source_systems=filters.source_systems,
            encryption_method=filters.encryption_method,
            encryption_methods=filters.encryption_methods,
            tags=filters.tags,
            legal_hold=filters.legal_hold,
            is_externally_visible=filters.is_externally_visible,
            review_required=filters.review_required,
            free_text=filters.free_text,
        )

    def _retrieval_filters(self, filters: SearchFilters) -> SearchFilters:
        return filters

    def _has_structured_filters(self, filters: SearchFilters) -> bool:
        return bool(
            filters.topic_ids
            or filters.domain_id
            or filters.domain_ids
            or filters.collection_id
            or filters.collection_ids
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
            or filters.legal_hold is not None
            or filters.is_externally_visible is not None
            or filters.review_required is not None
        )

    def _recover_benign_blocked_intent(self, intent: SearchIntentDto, prompt: str) -> SearchIntentDto:
        """Recover from model-side unsupported-intent false positives.

        The deterministic guardrail remains the security source of truth. If it
        sees no risk and the prompt still looks like read-only discovery, the
        model plan can be recovered to a supported L1 capability.
        """

        supported_intents = {
            "document_search",
            "document_analytics",
            "related_recommendations",
            "guided_limit",
        }
        if intent.intent != "blocked_intent" and intent.intent in supported_intents:
            return intent
        if self._intent_security_service.inspect_prompt(prompt):
            return intent
        if not self._intent_normalizer.looks_like_read_only_search(prompt, intent):
            return intent

        recovered_intent = "document_analytics" if intent.group_by or intent.operation else "document_search"
        recovered_filters = intent.filters
        if recovered_intent == "document_search" and not recovered_filters.free_text:
            recovered_filters = recovered_filters.model_copy(update={"free_text": prompt})
        return intent.model_copy(
            update={
                "intent": recovered_intent,
                "operation": intent.operation if recovered_intent == "document_analytics" else None,
                "group_by": intent.group_by if recovered_intent == "document_analytics" else None,
                "filters": recovered_filters,
            }
        )

    def _coerce_synthesis_evidence_intent(self, intent: SearchIntentDto, prompt: str) -> SearchIntentDto:
        """Turn safe non-document capabilities into document evidence retrieval.

        Search Level 3 needs citable documents, not an interactive aggregate or
        guidance response. This conversion is intentionally private to internal
        requests and keeps guardrails, catalog validation, explicit filters, and
        ABAC unchanged. Unsafe, blocked, or non-read-only intents are not
        converted.
        """

        if intent.intent == "document_search":
            return intent
        if intent.intent == "blocked_intent":
            return intent
        if self._intent_security_service.inspect_prompt(prompt):
            return intent
        if intent.intent not in {"document_analytics", "related_recommendations", "guided_limit"}:
            return intent
        if not self._intent_normalizer.looks_like_read_only_search(prompt, intent):
            return intent

        filters = self._synthesis_evidence_filters(intent.filters, prompt)
        return intent.model_copy(
            update={
                "intent": "document_search",
                "operation": None,
                "group_by": None,
                "filters": filters,
            }
        )

    def _synthesis_evidence_filters(
        self,
        filters: SearchCapabilityFiltersDto,
        prompt: str,
    ) -> SearchCapabilityFiltersDto:
        """Build filters suitable for SL3 evidence retrieval.

        Long synthesis prompts often contain business prose such as "riesgos",
        "experimentos" or "mejorar documentación". If the parser already found
        catalog-backed filters, those should drive candidate retrieval; using the
        entire prompt as hard free text would incorrectly suppress valid
        evidence. When no catalog filters exist, the prompt remains the only
        textual signal and is kept as ``free_text``.
        """

        if self._has_catalog_filters(filters):
            return filters.model_copy(update={"free_text": None})
        if not filters.free_text:
            return filters.model_copy(update={"free_text": prompt})
        return filters

    def _has_catalog_filters(self, filters: SearchCapabilityFiltersDto) -> bool:
        """Return whether filters contain structured catalog/governance signals."""

        return bool(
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
            or filters.legal_hold is not None
            or filters.is_externally_visible is not None
            or filters.review_required is not None
        )

    def _coerce_blocked_discovery_intent(self, intent: SearchIntentDto, prompt: str) -> SearchIntentDto:
        """Treat blocked-document discovery as safe document search with redacted cards only."""

        if intent.intent not in {"document_search", "blocked_intent"}:
            return intent
        if not self._looks_like_blocked_discovery_prompt(prompt):
            return intent
        return intent.model_copy(
            update={
                "intent": "document_search",
                "operation": None,
                "group_by": None,
                "filters": intent.filters.model_copy(update={"free_text": None}),
            }
        )

    def _looks_like_blocked_discovery_prompt(self, prompt: str) -> bool:
        return self._intent_security_service.classify_prompt(prompt).decision == "ALLOW_REDACTED"

    def _coerce_contextless_recommendation_intent(
        self,
        intent: SearchIntentDto,
        prompt: str,
        *,
        context_doc_ids: list[str],
    ) -> SearchIntentDto:
        """Treat context-free recommendation false positives as document search."""

        if intent.intent != "related_recommendations":
            return intent
        if context_doc_ids:
            return intent
        if not self._intent_normalizer.looks_like_read_only_search(prompt, intent):
            return intent
        return intent.model_copy(
            update={
                "intent": "document_search",
                "operation": None,
                "group_by": None,
            }
        )

    def _resolve_model(self, requested_model: str | None) -> str:
        selected_model = requested_model or self._default_model
        if selected_model not in self._allowed_models:
            raise ModelNotAllowedError(f"Model is not allowed: {selected_model}")
        return selected_model
