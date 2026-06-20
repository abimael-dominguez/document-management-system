"""Composition root for Bindex backend dependencies."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from src.application.dtos.model_config_dto import ModelConfigDto
from src.application.interfaces.audit_logger import AuditLogger
from src.application.interfaces.search_level1_workflow import SearchLevel1Workflow
from src.application.interfaces.search_level2_workflow import SearchLevel2Workflow
from src.application.mappers.document_result_mapper import DocumentResultMapper
from src.application.services.search_level1_aggregate_builder import SearchLevel1AggregateBuilder
from src.application.services.search_level1_intent_normalizer import SearchLevel1IntentNormalizer
from src.application.services.search_level2_evidence_packet_builder import SearchLevel2EvidencePacketBuilder
from src.application.services.search_level2_filter_factory import SearchLevel2FilterFactory
from src.application.services.search_level2_result_merger import SearchLevel2ResultMerger
from src.application.services.search_level3_citation_validator import SearchLevel3CitationValidator
from src.application.services.search_level3_lens_evidence_policy import SearchLevel3LensEvidencePolicy
from src.application.services.search_level3_prompt_builder import SearchLevel3PromptBuilder
from src.application.services.search_level3_retrieval_planner import SearchLevel3RetrievalPlanner
from src.application.services.search_level3_review_insight_builder import SearchLevel3ReviewInsightBuilder
from src.application.services.search_level3_template_registry import SynthesisTemplateRegistry
from src.application.use_cases.create_document_review_use_case import CreateDocumentReviewUseCase
from src.application.use_cases.delete_review_vote_use_case import DeleteReviewVoteUseCase
from src.application.use_cases.get_document_detail_use_case import GetDocumentDetailUseCase
from src.application.use_cases.get_graph_recommendations_use_case import GetGraphRecommendationsUseCase
from src.application.use_cases.get_search_context_use_case import GetSearchContextUseCase
from src.application.use_cases.list_document_reviews_use_case import ListDocumentReviewsUseCase
from src.application.use_cases.request_document_access_use_case import RequestDocumentAccessUseCase
from src.application.use_cases.report_review_use_case import ReportReviewUseCase
from src.application.use_cases.review_authorization import ReviewAuthorization
from src.application.use_cases.run_search_level1_use_case import RunSearchLevel1UseCase
from src.application.use_cases.run_search_level3_use_case import RunSearchLevel3UseCase
from src.application.use_cases.set_review_vote_use_case import SetReviewVoteUseCase
from src.domain.services.access_policy_service import AccessPolicyService
from src.domain.services.document_ranker import DocumentRanker
from src.domain.services.intent_security_service import IntentSecurityService
from src.domain.services.text_relevance_policy import TextRelevancePolicy
from src.infrastructure.adapters.in_memory_audit_logger import InMemoryAuditLogger
from src.infrastructure.adapters.langgraph_search_level1_workflow import LangGraphSearchLevel1Workflow
from src.infrastructure.adapters.langgraph_search_level2_workflow import LangGraphSearchLevel2Workflow
from src.infrastructure.adapters.neo4j_document_repository import Neo4jDocumentRepository
from src.infrastructure.adapters.rule_based_intent_parser import RuleBasedIntentParser
from src.infrastructure.adapters.search_level2.neo4j_search_level2_repository import Neo4jSearchLevel2Repository
from src.infrastructure.adapters.search_level2_unavailable_embedding_provider import SearchLevel2UnavailableEmbeddingProvider
from src.infrastructure.adapters.static_synthesis_provider import StaticSynthesisProvider
from src.infrastructure.config.settings import Settings
from src.infrastructure.llm_providers.openai_embedding_provider import OpenAIEmbeddingProvider
from src.infrastructure.llm_providers.openai_intent_parser import OpenAIIntentParser
from src.infrastructure.llm_providers.openai_synthesis_provider import OpenAISynthesisProvider


@dataclass(frozen=True)
class Container:
    """Application services and infrastructure cleanup hooks."""

    get_search_context: GetSearchContextUseCase
    run_search_level1: SearchLevel1Workflow
    run_search_level2: SearchLevel2Workflow
    run_search_level3: RunSearchLevel3UseCase
    get_document_detail: GetDocumentDetailUseCase
    get_graph_recommendations: GetGraphRecommendationsUseCase
    list_document_reviews: ListDocumentReviewsUseCase
    create_document_review: CreateDocumentReviewUseCase
    request_document_access: RequestDocumentAccessUseCase
    set_review_vote: SetReviewVoteUseCase
    delete_review_vote: DeleteReviewVoteUseCase
    report_review: ReportReviewUseCase
    model_config: ModelConfigDto
    audit_logger: AuditLogger
    close_callbacks: tuple[Callable[[], None], ...] = field(default_factory=tuple)

    def close(self) -> None:
        """Close external resources opened by the infrastructure layer."""

        for callback in self.close_callbacks:
            callback()


def build_container(settings: Settings | None = None) -> Container:
    """Build concrete adapters and use cases for local execution."""

    settings = settings or Settings()
    try:
        from neo4j import GraphDatabase
    except ImportError as exc:
        raise RuntimeError("Install neo4j to run the Bindex API.") from exc

    driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_username, settings.neo4j_password),
    )
    repository = Neo4jDocumentRepository(driver=driver, database=settings.neo4j_database)
    search_level2_repository = Neo4jSearchLevel2Repository(driver=driver, database=settings.neo4j_database)
    access_policy_service = AccessPolicyService()
    audit_logger = InMemoryAuditLogger()
    allowed_models = settings.allowed_openai_model_list()
    if settings.openai_model not in allowed_models:
        raise ValueError("OPENAI_MODEL must be included in OPENAI_ALLOWED_MODELS.")
    if settings.openai_synthesis_model not in allowed_models:
        raise ValueError("OPENAI_SYNTHESIS_MODEL must be included in OPENAI_ALLOWED_MODELS.")

    if settings.openai_api_key:
        intent_parser = OpenAIIntentParser(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        embedding_provider = OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        synthesis_provider = OpenAISynthesisProvider(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
    else:
        intent_parser = RuleBasedIntentParser()
        embedding_provider = SearchLevel2UnavailableEmbeddingProvider()
        synthesis_provider = StaticSynthesisProvider()

    document_result_mapper = DocumentResultMapper()
    review_authorization = ReviewAuthorization(
        document_repository=repository,
        access_policy_service=access_policy_service,
    )
    list_document_reviews_use_case = ListDocumentReviewsUseCase(
        review_repository=repository,
        review_authorization=review_authorization,
    )
    get_graph_recommendations_use_case = GetGraphRecommendationsUseCase(
        document_repository=repository,
        graph_recommendation_repository=repository,
        access_policy_service=access_policy_service,
        document_result_mapper=document_result_mapper,
        debug_responses_enabled=settings.bindex_debug_responses,
    )
    run_search_level1_use_case = RunSearchLevel1UseCase(
        catalog_provider=repository,
        intent_parser=intent_parser,
        document_repository=repository,
        audit_logger=audit_logger,
        access_policy_service=access_policy_service,
        document_ranker=DocumentRanker(),
        intent_security_service=IntentSecurityService(),
        intent_normalizer=SearchLevel1IntentNormalizer(),
        text_relevance_policy=TextRelevancePolicy(),
        aggregate_builder=SearchLevel1AggregateBuilder(),
        default_model=settings.openai_model,
        allowed_models=allowed_models,
        debug_responses_enabled=settings.bindex_debug_responses,
        document_result_mapper=document_result_mapper,
        graph_recommendations_use_case=get_graph_recommendations_use_case,
        security_alert_repository=repository,
    )
    workflow = LangGraphSearchLevel1Workflow(
        use_case=run_search_level1_use_case,
        postgres_dsn=settings.postgres_dsn,
        postgres_pool_min_size=settings.postgres_pool_min_size,
        postgres_pool_max_size=settings.postgres_pool_max_size,
    )
    search_level2_workflow = LangGraphSearchLevel2Workflow(
        search_level1_workflow=workflow,
        document_repository=repository,
        semantic_repository=search_level2_repository,
        embedding_provider=embedding_provider,
        access_policy_service=access_policy_service,
        document_result_mapper=document_result_mapper,
        result_merger=SearchLevel2ResultMerger(),
        filter_factory=SearchLevel2FilterFactory(),
        audit_logger=audit_logger,
        intent_security_service=IntentSecurityService(),
        text_relevance_policy=TextRelevancePolicy(),
        embedding_model=settings.openai_embedding_model,
        embedding_dimensions=settings.openai_embedding_dimensions,
        semantic_min_score=settings.search_level2_semantic_min_score,
        semantic_confident_score=settings.search_level2_semantic_confident_score,
        postgres_dsn=settings.postgres_dsn,
        postgres_pool_min_size=settings.postgres_pool_min_size,
        postgres_pool_max_size=settings.postgres_pool_max_size,
    )
    run_search_level3_use_case = RunSearchLevel3UseCase(
        search_level2_workflow=search_level2_workflow,
        evidence_packet_builder=SearchLevel2EvidencePacketBuilder(),
        template_registry=SynthesisTemplateRegistry(),
        retrieval_planner=SearchLevel3RetrievalPlanner(),
        review_insight_builder=SearchLevel3ReviewInsightBuilder(
            reviews_reader=list_document_reviews_use_case,
        ),
        lens_evidence_policy=SearchLevel3LensEvidencePolicy(),
        prompt_builder=SearchLevel3PromptBuilder(),
        citation_validator=SearchLevel3CitationValidator(),
        synthesis_provider=synthesis_provider,
        audit_logger=audit_logger,
        default_model=settings.openai_synthesis_model,
    )

    return Container(
        get_search_context=GetSearchContextUseCase(catalog_provider=repository),
        run_search_level1=workflow,
        run_search_level2=search_level2_workflow,
        run_search_level3=run_search_level3_use_case,
        get_document_detail=GetDocumentDetailUseCase(
            document_repository=repository,
            access_policy_service=access_policy_service,
            document_result_mapper=document_result_mapper,
        ),
        get_graph_recommendations=get_graph_recommendations_use_case,
        list_document_reviews=list_document_reviews_use_case,
        create_document_review=CreateDocumentReviewUseCase(
            review_repository=repository,
            review_authorization=review_authorization,
        ),
        request_document_access=RequestDocumentAccessUseCase(
            document_repository=repository,
            access_request_repository=repository,
            audit_logger=audit_logger,
            access_policy_service=access_policy_service,
        ),
        set_review_vote=SetReviewVoteUseCase(
            review_repository=repository,
            review_authorization=review_authorization,
        ),
        delete_review_vote=DeleteReviewVoteUseCase(
            review_repository=repository,
            review_authorization=review_authorization,
        ),
        report_review=ReportReviewUseCase(
            review_repository=repository,
            review_authorization=review_authorization,
        ),
        model_config=ModelConfigDto(
            default_model=settings.openai_model,
            synthesis_default_model=settings.openai_synthesis_model,
            allowed_models=allowed_models,
        ),
        audit_logger=audit_logger,
        close_callbacks=(workflow.close, search_level2_workflow.close, driver.close),
    )
