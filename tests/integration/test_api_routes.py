"""FastAPI route tests using fake application use cases."""

from __future__ import annotations

import unittest
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
except ModuleNotFoundError:
    TestClient = None

from src.application.dtos.access_request_dto import AccessRequestDto
from src.application.dtos.catalog_context_dto import CatalogContextDto, TopicCatalogItemDto
from src.application.dtos.document_result_dto import AccessDecisionDto, DocumentResultDto
from src.application.dtos.graph_recommendation_dto import (
    GraphRecommendationDto,
    GraphRecommendationResponseDto,
)
from src.application.dtos.model_config_dto import ModelConfigDto
from src.application.dtos.review_dto import (
    DocumentReviewsDto,
    RatingBucketDto,
    ReviewAuthorDto,
    ReviewDto,
    ReviewReportDto,
    ReviewSummaryDto,
    SetReviewVoteRequestDto,
)
from src.application.dtos.search_response_dto import SearchResponseDto
from src.application.dtos.search_level3_dto import SearchLevel3ResponseDto
from src.application.exceptions.model_not_allowed import ModelNotAllowedError
from src.domain.exceptions.access_denied import AccessDeniedError
from src.domain.exceptions.invalid_intent import InvalidIntentError
from src.domain.exceptions.review_errors import ReviewSelfVoteNotAllowedError, ReviewWriteNotAllowedError

if TestClient is not None:
    from src.infrastructure.api.main import create_app
else:
    create_app = None


class FakeGetSearchContextUseCase:
    def run(self) -> CatalogContextDto:
        return CatalogContextDto(
            topics=[
                TopicCatalogItemDto(
                    topic_id="TOP_CUENTA_DEPOSITO",
                    topic_name="Cuenta de depósito",
                    topic_slug="cuenta_de_deposito",
                )
            ]
        )


class FakeRunSearchLevel1UseCase:
    def __init__(
        self,
        *,
        invalid_intent: bool = False,
        model_not_allowed: bool = False,
        unknown_user: bool = False,
    ) -> None:
        self.invalid_intent = invalid_intent
        self.model_not_allowed = model_not_allowed
        self.unknown_user = unknown_user
        self.received_person_id: str | None = None
        self.received_model: str | None = None
        self.received_debug: bool | None = None
        self.received_context_doc_ids: list[str] | None = None
        self.received_filters = None
        self.received_filter_mode: str | None = None

    def run(self, *, request) -> SearchResponseDto:
        if self.unknown_user:
            raise PermissionError("Unknown or inactive Bindex user.")
        if self.invalid_intent:
            raise InvalidIntentError("Invalid topic IDs: ['BAD_TOPIC']")
        if self.model_not_allowed:
            raise ModelNotAllowedError("Model is not allowed: modelo-no-permitido")
        self.received_person_id = request.user.person_id
        self.received_model = request.model
        self.received_debug = request.debug
        self.received_context_doc_ids = request.context_doc_ids
        self.received_filters = request.filters
        self.received_filter_mode = request.filter_mode
        return SearchResponseDto(
            thread_id=request.thread_id or "thread_test",
            interpreted_intent={"intent": "document_search", "topics": ["TOP_CUENTA_DEPOSITO"]},
            results=[
                DocumentResultDto(
                    doc_id="DOC001",
                    title="Documento permitido",
                    access=AccessDecisionDto(
                        decision="ALLOWED_BY_DIRECT_ACCESS",
                        reason="Direct person access grants access.",
                        access_level="READ",
                    ),
                )
            ],
            applied_filters={"topics": ["TOP_CUENTA_DEPOSITO"]},
            model_used=request.model or "gpt-4o-mini",
            audit_id="audit_test",
        )


class FakeRunSearchLevel3UseCase:
    def __init__(
        self,
        *,
        invalid_intent: bool = False,
        model_not_allowed: bool = False,
        unknown_user: bool = False,
    ) -> None:
        self.invalid_intent = invalid_intent
        self.model_not_allowed = model_not_allowed
        self.unknown_user = unknown_user
        self.received_person_id: str | None = None
        self.received_model: str | None = None
        self.received_synthesis_mode: str | None = None
        self.received_context_doc_ids: list[str] | None = None

    def run(self, *, request) -> SearchLevel3ResponseDto:
        if self.unknown_user:
            raise PermissionError("Unknown or inactive Bindex user.")
        if self.invalid_intent:
            raise InvalidIntentError("Invalid request")
        if self.model_not_allowed:
            raise ModelNotAllowedError("Model is not allowed")
        self.received_person_id = request.user.person_id
        self.received_model = request.model
        self.received_synthesis_mode = request.synthesis_mode
        self.received_context_doc_ids = request.context_doc_ids
        return SearchLevel3ResponseDto(
            thread_id=request.thread_id or "thread_level3",
            answer_markdown="## Memo\n\nDocumento citado [DOC001].",
            synthesis_mode=request.synthesis_mode,
            template_version=f"{request.synthesis_mode}_v1",
            model_used=request.model or "gpt-4o-mini",
            audit_id="audit_level3",
            results=[
                DocumentResultDto(
                    doc_id="DOC001",
                    title="Documento sintetizado",
                    access=AccessDecisionDto(
                        decision="ALLOWED_BY_DIRECT_ACCESS",
                        reason="Direct person access grants access.",
                        access_level="READ",
                    ),
                )
            ],
            applied_filters={"topics": ["TOP_CUENTA_DEPOSITO"]},
        )

    def stream(self, *, request):
        response = self.run(request=request)
        yield {
            "event": "status",
            "data": {
                "stage": "synthesizing",
                "message": "Redactando memo consultivo...",
            },
        }
        yield {"event": "delta", "data": {"text": response.answer_markdown}}
        yield {"event": "final", "data": response.model_dump(mode="json")}


class FakeGetDocumentDetailUseCase:
    def __init__(self, *, deny: bool = False, unknown_user: bool = False) -> None:
        self.deny = deny
        self.unknown_user = unknown_user

    def run(self, *, doc_id: str, user) -> DocumentResultDto | None:
        if self.unknown_user:
            raise PermissionError("Unknown or inactive Bindex user.")
        if self.deny:
            raise AccessDeniedError("blocked")
        if doc_id == "MISSING":
            return None
        return DocumentResultDto(
            doc_id=doc_id,
            title="Detalle autorizado",
            access=AccessDecisionDto(
                decision="ALLOWED_BY_DIRECT_ACCESS",
                reason="Direct person access grants access.",
                access_level="READ",
            ),
        )


class FakeGetGraphRecommendationsUseCase:
    def __init__(self, *, unknown_user: bool = False) -> None:
        self.unknown_user = unknown_user
        self.received_seed_doc_ids: list[str] | None = None
        self.received_excluded_doc_ids: list[str] | None = None

    def run(self, *, request, user) -> GraphRecommendationResponseDto:
        if self.unknown_user:
            raise PermissionError("Unknown or inactive Bindex user.")
        self.received_seed_doc_ids = request.seed_doc_ids
        self.received_excluded_doc_ids = request.excluded_doc_ids
        return GraphRecommendationResponseDto(
            recommendations=[
                GraphRecommendationDto(
                    document=DocumentResultDto(
                        doc_id="DOC_REC",
                        title="Documento recomendado",
                        access=AccessDecisionDto(
                            decision="ALLOWED_BY_DIRECT_ACCESS",
                            reason="Direct person access grants access.",
                            access_level="READ",
                        ),
                    ),
                    shared_topic_count=2,
                    jaccard_score=0.5,
                    cosine_score=0.7,
                    recommender_score=0.6,
                    recommendation_type="Contexto ampliado",
                    shared_topics=[{"topic_id": "TOP_A", "topic_name": "A", "topic_slug": "a"}],
                    differentiator_topics=[{"topic_id": "TOP_B", "topic_name": "B", "topic_slug": "b"}],
                )
            ]
        )


class FakeListDocumentReviewsUseCase:
    def __init__(self, *, deny: bool = False) -> None:
        self.deny = deny
        self.received_sort = None

    def run(self, *, doc_id: str, user, sort="most_helpful", query=None, topic_id=None, limit=20, cursor=None):
        if self.deny:
            raise AccessDeniedError("blocked")
        self.received_sort = sort
        if doc_id == "MISSING":
            return None
        return DocumentReviewsDto(
            doc_id=doc_id,
            avg_rating=4.5,
            review_count=1,
            rating_distribution=[RatingBucketDto(rating=5, count=1)],
            summary=ReviewSummaryDto(summary_text="Reviews útiles para decidir.", status="ready"),
            reviews=[
                ReviewDto(
                    review_id="REV001",
                    doc_id=doc_id,
                    reviewer=ReviewAuthorDto(person_id="P_RESPONSABLE_TBD", name="Responsable TBD"),
                    rating=5,
                    review_text="Review clara y útil para validar vigencia.",
                    reviewed_at="2026-05-18T00:00:00+00:00",
                    helpful_count=2,
                    not_helpful_count=1,
                    review_score=1,
                )
            ],
        )


class FakeCreateDocumentReviewUseCase:
    def __init__(self, *, write_denied: bool = False) -> None:
        self.write_denied = write_denied

    def run(self, *, doc_id: str, user, request):
        if self.write_denied:
            raise ReviewWriteNotAllowedError("read only")
        return ReviewDto(
            review_id="REV_NEW",
            doc_id=doc_id,
            reviewer=ReviewAuthorDto(person_id=user.person_id, name=user.person_id),
            rating=request.rating,
            review_text=request.review_text,
            reviewed_at="2026-05-18T00:00:00+00:00",
        )


class FakeRequestDocumentAccessUseCase:
    def __init__(self, *, unknown_user: bool = False, missing: bool = False, already_allowed: bool = False) -> None:
        self.unknown_user = unknown_user
        self.missing = missing
        self.already_allowed = already_allowed
        self.received_reason: str | None = None
        self.received_duration_hours: int | None = None

    def run(self, *, doc_id: str, user, request):
        if self.unknown_user:
            raise PermissionError("Unknown or inactive Bindex user.")
        if self.already_allowed:
            raise ValueError("Document is already accessible for this user.")
        if self.missing or doc_id == "MISSING":
            return None
        self.received_reason = request.reason
        self.received_duration_hours = request.duration_hours
        return AccessRequestDto(
            request_id="access_req_test",
            doc_id=doc_id,
            person_id=user.person_id,
            status="APPROVED",
            requested_access_level=request.requested_access_level,
            override_type=request.override_type,
            reason=request.reason,
            duration_hours=request.duration_hours,
            created_at="2026-06-01T12:00:00+00:00",
            decided_at="2026-06-01T12:00:00+00:00",
            approved_by="BINDEX_DEMO_AUTO_APPROVER",
            valid_from="2026-06-01T12:00:00+00:00",
            valid_until="2026-06-02T12:00:00+00:00",
            override_id="override_test",
            audit_id="audit_test",
            approval_mode="DEMO_AUTO_APPROVED",
            message="Temporary READ access approved and audited for the selected document.",
        )


class FakeSetReviewVoteUseCase:
    def __init__(self, *, self_vote: bool = False) -> None:
        self.self_vote = self_vote

    def run(self, *, review_id: str, user, request: SetReviewVoteRequestDto):
        if self.self_vote:
            raise ReviewSelfVoteNotAllowedError("own review")
        return ReviewDto(
            review_id=review_id,
            doc_id="DOC001",
            reviewer=ReviewAuthorDto(person_id="P_RESPONSABLE_TBD", name="Responsable TBD"),
            rating=4,
            review_text="Review votada.",
            reviewed_at="2026-05-18T00:00:00+00:00",
            helpful_count=1 if request.vote_value == "HELPFUL" else 0,
            not_helpful_count=1 if request.vote_value == "NOT_HELPFUL" else 0,
            review_score=1 if request.vote_value == "HELPFUL" else -1,
            current_user_vote=request.vote_value,
        )


class FakeDeleteReviewVoteUseCase:
    def run(self, *, review_id: str, user):
        return ReviewDto(
            review_id=review_id,
            doc_id="DOC001",
            reviewer=ReviewAuthorDto(person_id="P_RESPONSABLE_TBD", name="Responsable TBD"),
            rating=4,
            review_text="Review sin voto.",
            reviewed_at="2026-05-18T00:00:00+00:00",
        )


class FakeReportReviewUseCase:
    def __init__(self) -> None:
        self.received_reason_type: str | None = None
        self.received_reason: str | None = None

    def run(self, *, review_id: str, user, request):
        self.received_reason_type = request.reason_type
        self.received_reason = request.reason
        return ReviewReportDto(
            report_id="review_report_test",
            review_id=review_id,
            doc_id="DOC001",
            reporter_person_id=user.person_id,
            reason_type=request.reason_type,
            reason=request.reason,
            status="OPEN",
            created_at="2026-06-01T12:00:00+00:00",
        )


class FakeContainer:
    def __init__(
        self,
        *,
        deny_detail: bool = False,
        invalid_intent: bool = False,
        model_not_allowed: bool = False,
        unknown_user: bool = False,
        unknown_user_detail: bool = False,
        unknown_user_recommendations: bool = False,
        deny_reviews: bool = False,
        deny_review_write: bool = False,
        access_request_unknown_user: bool = False,
        access_request_already_allowed: bool = False,
        self_vote: bool = False,
    ) -> None:
        self.get_search_context = FakeGetSearchContextUseCase()
        self.run_search_level1 = FakeRunSearchLevel1UseCase(
            invalid_intent=invalid_intent,
            model_not_allowed=model_not_allowed,
            unknown_user=unknown_user,
        )
        self.run_search_level2 = FakeRunSearchLevel1UseCase(
            invalid_intent=invalid_intent,
            model_not_allowed=model_not_allowed,
            unknown_user=unknown_user,
        )
        self.run_search_level3 = FakeRunSearchLevel3UseCase(
            invalid_intent=invalid_intent,
            model_not_allowed=model_not_allowed,
            unknown_user=unknown_user,
        )
        self.get_document_detail = FakeGetDocumentDetailUseCase(
            deny=deny_detail,
            unknown_user=unknown_user_detail,
        )
        self.get_graph_recommendations = FakeGetGraphRecommendationsUseCase(
            unknown_user=unknown_user_recommendations,
        )
        self.list_document_reviews = FakeListDocumentReviewsUseCase(deny=deny_reviews)
        self.create_document_review = FakeCreateDocumentReviewUseCase(write_denied=deny_review_write)
        self.request_document_access = FakeRequestDocumentAccessUseCase(
            unknown_user=access_request_unknown_user,
            already_allowed=access_request_already_allowed,
        )
        self.set_review_vote = FakeSetReviewVoteUseCase(self_vote=self_vote)
        self.delete_review_vote = FakeDeleteReviewVoteUseCase()
        self.report_review = FakeReportReviewUseCase()
        self.model_config = ModelConfigDto(
            default_model="gpt-4o-mini",
            allowed_models=["gpt-4o-mini", "gpt-4o"],
        )
        self.closed = False

    def close(self) -> None:
        self.closed = True


class ApiRoutesTest(unittest.TestCase):
    def setUp(self) -> None:
        if TestClient is None:
            self.skipTest("FastAPI is not installed in this Python interpreter.")

    def test_health_route(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_local_frontend_origin_is_allowed_by_cors(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.options(
            "/search/level-1",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "X-Bindex-Person-Id,Content-Type",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://127.0.0.1:5173")

    def test_search_context_route_uses_fake_container(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.get("/search/context")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["topics"][0]["topic_id"], "TOP_CUENTA_DEPOSITO")

    def test_search_models_route_returns_allowlist(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.get("/search/models")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["default_model"], "gpt-4o-mini")
        self.assertEqual(response.json()["allowed_models"], ["gpt-4o-mini", "gpt-4o"])

    def test_search_level1_requires_person_header(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.post("/search/level-1", json={"prompt": "busca cuentas"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "missing_identity")

    def test_search_level1_returns_results_with_header(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.post(
            "/search/level-1",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "prompt": "busca cuentas",
                "limit": 5,
                "model": "gpt-4o",
                "debug": True,
                "context_doc_ids": ["DOC001", "DOC002"],
                "filters": {
                    "source_system": "S3",
                    "source_systems": ["S3", "GOOGLE_DRIVE"],
                    "sensitivity_level": "Internal",
                    "sensitivity_levels": ["Internal", "Public"],
                    "topics": ["TOP_COMISIONES"],
                },
                "filter_mode": "merge",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["doc_id"], "DOC001")
        self.assertEqual(response.json()["model_used"], "gpt-4o")
        self.assertEqual(container.run_search_level1.received_person_id, "P007")
        self.assertEqual(container.run_search_level1.received_model, "gpt-4o")
        self.assertTrue(container.run_search_level1.received_debug)
        self.assertEqual(container.run_search_level1.received_context_doc_ids, ["DOC001", "DOC002"])
        self.assertEqual(container.run_search_level1.received_filters.source_system, "S3")
        self.assertEqual(container.run_search_level1.received_filters.source_systems, ["S3", "GOOGLE_DRIVE"])
        self.assertEqual(container.run_search_level1.received_filters.sensitivity_level, "Internal")
        self.assertEqual(container.run_search_level1.received_filters.sensitivity_levels, ["Internal", "Public"])
        self.assertEqual(container.run_search_level1.received_filters.topics, ["TOP_COMISIONES"])
        self.assertEqual(container.run_search_level1.received_filter_mode, "merge")

    def test_search_level1_maps_invalid_intent_to_400(self):
        client = TestClient(create_app(container=FakeContainer(invalid_intent=True)))

        response = client.post(
            "/search/level-1",
            headers={"X-Bindex-Person-Id": "P007"},
            json={"prompt": "busca cuentas", "limit": 5},
        )

        self.assertEqual(response.status_code, 400)
        detail = response.json()["detail"]
        self.assertEqual(detail["code"], "invalid_intent")
        self.assertEqual(detail["reason"], "unsupported_intent")
        self.assertEqual(detail["message"], "Invalid topic IDs: ['BAD_TOPIC']")

    def test_search_level1_maps_unknown_user_to_stable_error_code(self):
        client = TestClient(create_app(container=FakeContainer(unknown_user=True)))

        response = client.post(
            "/search/level-1",
            headers={"X-Bindex-Person-Id": "P404"},
            json={"prompt": "busca cuentas", "limit": 5},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "unknown_user")

    def test_search_level1_maps_invalid_model_to_stable_error_code(self):
        client = TestClient(create_app(container=FakeContainer(model_not_allowed=True)))

        response = client.post(
            "/search/level-1",
            headers={"X-Bindex-Person-Id": "P007"},
            json={"prompt": "busca cuentas", "limit": 5, "model": "modelo-no-permitido"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "model_not_allowed")

    def test_search_level2_returns_results_with_header(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.post(
            "/search/level-2",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "prompt": "busca documentos parecidos sobre costos",
                "limit": 5,
                "model": "gpt-4o",
                "debug": True,
                "filters": {
                    "source_system": "S3",
                    "source_systems": ["S3", "GOOGLE_DRIVE"],
                    "topics": ["TOP_COMISIONES"],
                },
                "filter_mode": "merge",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"][0]["doc_id"], "DOC001")
        self.assertEqual(container.run_search_level2.received_person_id, "P007")
        self.assertEqual(container.run_search_level2.received_model, "gpt-4o")
        self.assertEqual(container.run_search_level2.received_filters.source_systems, ["S3", "GOOGLE_DRIVE"])

    def test_search_level3_returns_consultative_memo_with_header(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.post(
            "/search/level-3",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "prompt": "haz una síntesis",
                "limit": 5,
                "model": "gpt-4o",
                "debug": True,
                "context_doc_ids": ["DOC001"],
                "synthesis_mode": "architecture_technology",
                "include_reviews": True,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer_type"], "synthesis")
        self.assertIn("Documento citado", response.json()["answer_markdown"])
        self.assertEqual(response.json()["synthesis_mode"], "architecture_technology")
        self.assertEqual(container.run_search_level3.received_person_id, "P007")
        self.assertEqual(container.run_search_level3.received_model, "gpt-4o")
        self.assertEqual(container.run_search_level3.received_context_doc_ids, ["DOC001"])

    def test_search_level3_accepts_legacy_graphrag_recommendation_alias(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.post(
            "/search/level-3",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "prompt": "haz cinco argumentos brief",
                "synthesis_mode": "graphrag_recommendation",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["synthesis_mode"], "brief_discovery")
        self.assertEqual(container.run_search_level3.received_synthesis_mode, "brief_discovery")

    def test_search_level3_accepts_legacy_book_recommender_alias(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.post(
            "/search/level-3",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "prompt": "recomiéndame documentos relacionados",
                "synthesis_mode": "book_recommender",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["synthesis_mode"], "document_recommender")
        self.assertEqual(container.run_search_level3.received_synthesis_mode, "document_recommender")

    def test_search_level3_stream_returns_status_delta_and_final(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.post(
            "/search/level-3/stream",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "prompt": "haz una síntesis",
                "limit": 5,
                "model": "gpt-4o",
                "debug": True,
                "synthesis_mode": "po_discovery",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("event: status", response.text)
        self.assertIn("event: delta", response.text)
        self.assertIn("event: final", response.text)
        self.assertIn("Documento citado", response.text)

    def test_document_detail_returns_authorized_document(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.get("/documents/DOC001", headers={"X-Bindex-Person-Id": "P007"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["doc_id"], "DOC001")

    def test_document_detail_requires_person_header(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.get("/documents/DOC001")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "missing_identity")

    def test_document_detail_maps_unknown_user_to_stable_error_code(self):
        client = TestClient(create_app(container=FakeContainer(unknown_user_detail=True)))

        response = client.get("/documents/DOC001", headers={"X-Bindex-Person-Id": "P404"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "unknown_user")

    def test_document_detail_maps_access_denied_to_403(self):
        client = TestClient(create_app(container=FakeContainer(deny_detail=True)))

        response = client.get("/documents/DOC001", headers={"X-Bindex-Person-Id": "P007"})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "access_denied")

    def test_document_detail_maps_missing_document_to_404(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.get("/documents/MISSING", headers={"X-Bindex-Person-Id": "P007"})

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "document_not_found")

    def test_access_request_creates_audited_temporary_override(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.post(
            "/documents/DOC002/access-requests",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "reason": "Necesito validar comisiones para una solicitud comercial.",
                "duration_hours": 24,
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["doc_id"], "DOC002")
        self.assertEqual(payload["person_id"], "P007")
        self.assertEqual(payload["status"], "APPROVED")
        self.assertEqual(payload["approval_mode"], "DEMO_AUTO_APPROVED")
        self.assertEqual(container.request_document_access.received_duration_hours, 24)

    def test_access_request_requires_person_header(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.post(
            "/documents/DOC002/access-requests",
            json={"reason": "Necesito validar comisiones para una solicitud comercial."},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "missing_identity")

    def test_access_request_maps_unknown_user_to_stable_error_code(self):
        client = TestClient(create_app(container=FakeContainer(access_request_unknown_user=True)))

        response = client.post(
            "/documents/DOC002/access-requests",
            headers={"X-Bindex-Person-Id": "P404"},
            json={"reason": "Necesito validar comisiones para una solicitud comercial."},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "unknown_user")

    def test_access_request_rejects_already_allowed_documents(self):
        client = TestClient(create_app(container=FakeContainer(access_request_already_allowed=True)))

        response = client.post(
            "/documents/DOC001/access-requests",
            headers={"X-Bindex-Person-Id": "P007"},
            json={"reason": "Necesito validar comisiones para una solicitud comercial."},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "invalid_request")

    def test_document_reviews_return_aggregate_and_cards(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.get(
            "/documents/DOC001/reviews?sort=most_recent",
            headers={"X-Bindex-Person-Id": "P007"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["doc_id"], "DOC001")
        self.assertEqual(response.json()["reviews"][0]["review_id"], "REV001")
        self.assertEqual(container.list_document_reviews.received_sort, "most_recent")

    def test_review_report_creates_audited_moderation_signal(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.post(
            "/reviews/REV001/report",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "reason_type": "SENSITIVE_CONTENT",
                "reason": "La review parece mencionar información sensible.",
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["report_id"], "review_report_test")
        self.assertEqual(payload["status"], "OPEN")
        self.assertEqual(payload["reporter_person_id"], "P007")
        self.assertEqual(container.report_review.received_reason_type, "SENSITIVE_CONTENT")

    def test_review_report_requires_person_header(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.post(
            "/reviews/REV001/report",
            json={
                "reason_type": "OTHER",
                "reason": "Quiero que moderación revise esta review.",
            },
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "missing_identity")

    def test_graph_recommendations_return_explainable_cards(self):
        container = FakeContainer()
        client = TestClient(create_app(container=container))

        response = client.post(
            "/search/recommendations/graph",
            headers={"X-Bindex-Person-Id": "P007"},
            json={
                "seed_doc_ids": ["DOC001", "DOC002"],
                "excluded_doc_ids": ["DOC001", "DOC002", "DOC003"],
                "limit": 10,
                "debug": True,
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["recommendations"][0]["document"]["doc_id"], "DOC_REC")
        self.assertEqual(payload["recommendations"][0]["recommendation_type"], "Contexto ampliado")
        self.assertEqual(container.get_graph_recommendations.received_seed_doc_ids, ["DOC001", "DOC002"])
        self.assertEqual(container.get_graph_recommendations.received_excluded_doc_ids, ["DOC001", "DOC002", "DOC003"])

    def test_graph_recommendations_require_person_header(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.post(
            "/search/recommendations/graph",
            json={"seed_doc_ids": ["DOC001"], "excluded_doc_ids": ["DOC001"]},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "missing_identity")

    def test_graph_recommendations_map_unknown_user(self):
        client = TestClient(create_app(container=FakeContainer(unknown_user_recommendations=True)))

        response = client.post(
            "/search/recommendations/graph",
            headers={"X-Bindex-Person-Id": "P404"},
            json={"seed_doc_ids": ["DOC001"], "excluded_doc_ids": ["DOC001"]},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "unknown_user")

    def test_document_reviews_require_person_header(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.get("/documents/DOC001/reviews")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "missing_identity")

    def test_document_reviews_map_access_denied(self):
        client = TestClient(create_app(container=FakeContainer(deny_reviews=True)))

        response = client.get("/documents/DOC001/reviews", headers={"X-Bindex-Person-Id": "P007"})

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "access_denied")

    def test_create_review_maps_write_denied(self):
        client = TestClient(create_app(container=FakeContainer(deny_review_write=True)))

        response = client.post(
            "/documents/DOC001/reviews",
            headers={"X-Bindex-Person-Id": "P007"},
            json={"rating": 4, "review_text": "Review con suficiente detalle."},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "review_write_not_allowed")

    def test_set_review_vote_returns_current_vote(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.put(
            "/reviews/REV001/vote",
            headers={"X-Bindex-Person-Id": "P007"},
            json={"vote_value": "HELPFUL"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["current_user_vote"], "HELPFUL")
        self.assertEqual(response.json()["review_score"], 1)

    def test_set_review_vote_maps_self_vote(self):
        client = TestClient(create_app(container=FakeContainer(self_vote=True)))

        response = client.put(
            "/reviews/REV001/vote",
            headers={"X-Bindex-Person-Id": "P007"},
            json={"vote_value": "HELPFUL"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "review_self_vote_not_allowed")

    def test_delete_review_vote_returns_review(self):
        client = TestClient(create_app(container=FakeContainer()))

        response = client.delete(
            "/reviews/REV001/vote",
            headers={"X-Bindex-Person-Id": "P007"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["review_id"], "REV001")

    def test_lifespan_builds_and_closes_container_without_external_services(self):
        fake_container = FakeContainer()

        with patch("src.infrastructure.api.main.build_container", return_value=fake_container):
            with TestClient(create_app()) as client:
                response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(fake_container.closed)


if __name__ == "__main__":
    unittest.main()
