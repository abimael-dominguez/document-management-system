import { useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent, ReactNode, WheelEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, ExternalLink, Loader2 } from "lucide-react";

import { ApiClientError } from "../../shared/api/client";
import {
  createDocumentReview,
  deleteReviewVote,
  getGraphRecommendations,
  getDocumentReviews,
  setReviewVote,
  reportReview,
} from "../../shared/api/bindexApi";
import type {
  CreateReviewReportRequest,
  CreateReviewRequest,
  DocumentResult,
  PersonRef,
  Review,
  ReviewSort,
  ReviewVoteValue,
  SearchResponse,
} from "../../shared/api/types";
import { formatAccessDecision } from "../../domain/access";
import { formatDocumentDate, formatDocumentDateTime, getDocumentDisplayName } from "../../domain/documents";
import { buildDocumentHighlightTerms, splitHighlightedText } from "../../domain/highlights";
import type { SearchModeLevel } from "../../domain/search";
import { BindexIcon, type BindexIconName } from "../../shared/ui/BindexIcon";
import { SourceSystemBadge } from "../../shared/ui/SourceSystemBadge";
import { accessTone, StatusPill } from "../../shared/ui/StatusPill";
import { GraphPreview } from "../graph-preview/GraphPreview";
import { RecommenderTab } from "./RecommenderTab";
import { ReviewsTab } from "./ReviewsTab";

export type InspectorTab = "summary" | "reviews" | "recommender" | "access" | "graph" | "debug";

type DocumentInspectorProps = {
  document?: DocumentResult | null;
  response?: SearchResponse | null;
  personId: string;
  isRefreshing: boolean;
  detailError?: ApiClientError | null;
  onRefresh: () => void;
  onSelectDocument: (document: DocumentResult) => void;
  onRequestAccess: (document: DocumentResult) => void;
  searchModeLevel: SearchModeLevel;
  activeTab: InspectorTab;
  onActiveTabChange: (tab: InspectorTab) => void;
  initialReviewId?: string | null;
};

const tabs: Array<{ id: InspectorTab; label: string; icon: BindexIconName }> = [
  { id: "summary", label: "Summary", icon: "document" },
  { id: "reviews", label: "Reviews", icon: "sign-and-review" },
  { id: "recommender", label: "Recommender", icon: "graphics" },
  { id: "access", label: "Access", icon: "automatic-access" },
  { id: "graph", label: "Graph", icon: "graphics" },
  { id: "debug", label: "Debug", icon: "configuration" },
];

const TAB_DRAG_THRESHOLD_PX = 10;

const lifecycleStages = [
  { code: "DRAFT", label: "Borrador" },
  { code: "IN_REVIEW", label: "En revisión" },
  { code: "CURRENT", label: "Versión vigente" },
  { code: "SUPERSEDED", label: "Reemplazado" },
  { code: "ARCHIVED", label: "Archivado" },
  { code: "PENDING_DELETION", label: "Pendiente de eliminación" },
  { code: "DELETED", label: "Eliminado" },
] as const;

export function DocumentInspector({
  document,
  response,
  personId,
  isRefreshing,
  detailError,
  onRefresh,
  onSelectDocument,
  onRequestAccess,
  searchModeLevel,
  activeTab,
  onActiveTabChange,
  initialReviewId,
}: DocumentInspectorProps) {
  const queryClient = useQueryClient();
  const [reviewSort, setReviewSort] = useState<ReviewSort>("most_helpful");
  const [reviewQuery, setReviewQuery] = useState("");
  const [reviewTopicId, setReviewTopicId] = useState<string | null>(null);
  const [reportedReviewIds, setReportedReviewIds] = useState<Set<string>>(() => new Set());
  const tabScrollRef = useRef<HTMLDivElement | null>(null);
  const inspectorBodyRef = useRef<HTMLDivElement | null>(null);
  const tabDragRef = useRef({ startX: 0, startY: 0, scrollLeft: 0, dragging: false, canDrag: false });
  const suppressNextTabClickRef = useRef(false);
  const isAccessDenied = detailError?.status === 403 && detailError.detail === "access_denied";
  const isRedacted = document ? isRedactedDocument(document) : false;
  const docId = document?.doc_id;

  useEffect(() => {
    if (initialReviewId) {
      onActiveTabChange("reviews");
    }
  }, [initialReviewId, onActiveTabChange]);

  useEffect(() => {
    inspectorBodyRef.current?.scrollTo({ top: 0, behavior: "smooth" });
    setReportedReviewIds(new Set());
  }, [docId]);

  const reviewsQuery = useQuery({
    queryKey: ["document-reviews", docId, personId, reviewSort, reviewQuery, reviewTopicId],
    queryFn: () =>
      getDocumentReviews(docId as string, personId, {
        sort: reviewSort,
        query: reviewQuery.trim(),
        topicId: reviewTopicId,
        limit: 20,
      }),
    enabled: Boolean(docId && activeTab === "reviews" && !isAccessDenied && !isRedacted),
    retry: false,
  });

  const createReviewMutation = useMutation({
    mutationFn: (request: CreateReviewRequest) => createDocumentReview(docId as string, personId, request),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["document-reviews", docId] });
      void queryClient.invalidateQueries({ queryKey: ["document-detail", docId, personId] });
    },
  });

  const voteMutation = useMutation({
    mutationFn: ({ review, voteValue }: { review: Review; voteValue: ReviewVoteValue }) => {
      if (review.current_user_vote === voteValue) {
        return deleteReviewVote(review.review_id, personId);
      }
      return setReviewVote(review.review_id, personId, voteValue);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["document-reviews", docId] });
    },
  });

  const reportReviewMutation = useMutation({
    mutationFn: ({ review, request }: { review: Review; request: CreateReviewReportRequest }) =>
      reportReview(review.review_id, personId, request),
    onSuccess: (report) => {
      setReportedReviewIds((current) => new Set(current).add(report.review_id));
      void queryClient.invalidateQueries({ queryKey: ["document-reviews", docId] });
    },
  });

  const recommendationsMutation = useMutation({
    mutationFn: () =>
      getGraphRecommendations(
        {
          seed_doc_ids: (response?.results ?? [])
            .filter((result) => !isRedactedDocument(result))
            .slice(0, 3)
            .map((result) => result.doc_id),
          excluded_doc_ids: (response?.results ?? [])
            .filter((result) => !isRedactedDocument(result))
            .map((result) => result.doc_id),
          limit: 10,
          debug: true,
        },
        personId.trim(),
      ),
  });

  useEffect(() => {
    recommendationsMutation.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [response?.audit_id, response?.thread_id]);

  const debugPayload = useMemo(
    () => ({
      audit_id: response?.audit_id,
      thread_id: response?.thread_id,
      model_used: response?.model_used,
      interpreted_intent: response?.interpreted_intent,
      applied_filters: response?.applied_filters,
      fallback_strategy: response?.fallback_strategy,
      debug: response?.debug,
    }),
    [response],
  );

  function handleTabPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0) {
      return;
    }
    const scrollElement = tabScrollRef.current;
    const canDrag = Boolean(scrollElement && scrollElement.scrollWidth > scrollElement.clientWidth);
    tabDragRef.current = {
      startX: event.clientX,
      startY: event.clientY,
      scrollLeft: scrollElement?.scrollLeft ?? 0,
      dragging: false,
      canDrag,
    };
  }

  function handleTabPointerMove(event: PointerEvent<HTMLDivElement>) {
    const scrollElement = tabScrollRef.current;
    const dragState = tabDragRef.current;
    if (!scrollElement || !dragState.canDrag) {
      return;
    }
    const deltaX = event.clientX - dragState.startX;
    const deltaY = event.clientY - dragState.startY;
    const isHorizontalIntent = Math.abs(deltaX) > Math.abs(deltaY) && Math.abs(deltaX) > TAB_DRAG_THRESHOLD_PX;
    if (!dragState.dragging && !isHorizontalIntent) {
      return;
    }
    if (!dragState.dragging) {
      event.currentTarget.setPointerCapture(event.pointerId);
    }
    dragState.dragging = true;
    suppressNextTabClickRef.current = true;
    event.preventDefault();
    scrollElement.scrollLeft = dragState.scrollLeft - deltaX;
  }

  function handleTabPointerUp(event: PointerEvent<HTMLDivElement>) {
    const scrollElement = tabScrollRef.current;
    const wasDragging = tabDragRef.current.dragging;
    if (scrollElement?.hasPointerCapture(event.pointerId)) {
      scrollElement.releasePointerCapture(event.pointerId);
    }
    tabDragRef.current.canDrag = false;
    tabDragRef.current.dragging = false;
    if (wasDragging) {
      window.setTimeout(() => {
        suppressNextTabClickRef.current = false;
      }, 0);
      return;
    }
    const target = event.target instanceof Element ? event.target.closest<HTMLButtonElement>("[data-tab-id]") : null;
    const tabId = target?.dataset.tabId as InspectorTab | undefined;
    if (tabId) {
      onActiveTabChange(tabId);
    }
  }

  function handleTabWheel(event: WheelEvent<HTMLDivElement>) {
    const scrollElement = tabScrollRef.current;
    if (!scrollElement || scrollElement.scrollWidth <= scrollElement.clientWidth) {
      return;
    }
    if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) {
      event.preventDefault();
      scrollElement.scrollLeft += event.deltaX;
      return;
    }
    if (event.shiftKey && event.deltaY !== 0) {
      event.preventDefault();
      scrollElement.scrollLeft += event.deltaY;
    }
  }

  return (
    <aside className="rounded-lg border border-bindex-border bg-white shadow-panel xl:flex xl:h-full xl:min-h-0 xl:flex-col xl:overflow-hidden" data-tour-id="document-inspector">
      <div className="flex items-start justify-between gap-3 border-b border-bindex-border px-5 py-4 xl:shrink-0">
        <div className="min-w-0">
          <p className="text-xs font-black text-bindex-grayText">Inspector</p>
          <h2 className="mt-1 truncate text-base font-black text-bindex-navy">
            {document ? getDocumentDisplayName(document) : "Sin documento seleccionado"}
          </h2>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={!document || isRefreshing || isRedacted}
          className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-bindex-border text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core disabled:cursor-not-allowed disabled:opacity-50"
          aria-label="Refrescar detalle"
          title="Refrescar detalle"
        >
          {isRefreshing ? <Loader2 className="h-4 w-4 animate-spin" /> : <BindexIcon name="update" className="h-4 w-4" />}
        </button>
      </div>

      <div
        ref={tabScrollRef}
        className="bindex-tabs-scroll flex cursor-grab select-none overflow-x-auto border-b border-bindex-border active:cursor-grabbing xl:shrink-0"
        onPointerDown={handleTabPointerDown}
        onPointerMove={handleTabPointerMove}
        onPointerUp={handleTabPointerUp}
        onPointerCancel={handleTabPointerUp}
        onWheel={handleTabWheel}
      >
        {tabs.map((tab) => {
          return (
            <button
              key={tab.id}
              type="button"
              data-tab-id={tab.id}
              data-tour-id={`inspector-tab-${tab.id}`}
              onClick={(event) => {
                if (suppressNextTabClickRef.current) {
                  event.preventDefault();
                  event.stopPropagation();
                  return;
                }
                onActiveTabChange(tab.id);
              }}
              className={`relative flex h-14 min-w-[98px] shrink-0 items-center justify-center gap-2 px-5 text-xs font-bold transition after:absolute after:bottom-0 after:left-5 after:right-5 after:h-[3px] after:rounded-t-full after:transition ${
                activeTab === tab.id
                  ? "text-bindex-core after:bg-bindex-sky"
                  : "text-bindex-grayText after:bg-transparent hover:bg-bindex-light hover:text-bindex-core"
              }`}
            >
              <BindexIcon name={tab.icon} className="h-4 w-4" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      <div
        ref={inspectorBodyRef}
        className="bindex-workspace-scroll px-5 py-6 xl:min-h-0 xl:flex-1 xl:overflow-y-auto"
        data-tour-id="document-inspector-body"
      >
        {!document && activeTab !== "recommender" && activeTab !== "debug" ? <EmptyInspector /> : null}

        {document && isRedacted ? <RedactedInspectorNotice docId={document.doc_id} /> : null}

        {document && !isRedacted && isAccessDenied && activeTab !== "recommender" ? (
          <AccessDeniedPanel docId={document.doc_id} />
        ) : null}

        {document && isRedacted && activeTab === "summary" ? (
          <RedactedSummaryTab document={document} onRequestAccess={onRequestAccess} />
        ) : null}

        {document && !isRedacted && !isAccessDenied && activeTab === "summary" ? (
          <SummaryTab document={document} response={response} searchModeLevel={searchModeLevel} />
        ) : null}
        {document && isRedacted && activeTab === "reviews" ? (
          <ProtectedInspectorPanel title="Reviews bloqueadas" description="Las reviews pueden revelar contenido o contexto protegido del documento. Solicita permiso para verlas." />
        ) : null}
        {document && !isRedacted && !isAccessDenied && activeTab === "reviews" ? (
          <ReviewsTab
            document={document}
            reviews={reviewsQuery.data}
            isLoading={reviewsQuery.isFetching}
            error={reviewsQuery.error instanceof ApiClientError ? reviewsQuery.error : null}
            sort={reviewSort}
            query={reviewQuery}
            topicId={reviewTopicId}
            highlightReviewId={initialReviewId}
            onSortChange={setReviewSort}
            onQueryChange={setReviewQuery}
            onTopicChange={setReviewTopicId}
            onCreateReview={(request) => createReviewMutation.mutate(request)}
            onVote={(review, voteValue) => voteMutation.mutate({ review, voteValue })}
            onReport={(review, request) => reportReviewMutation.mutate({ review, request })}
            isCreating={createReviewMutation.isPending}
            votingReviewId={voteMutation.isPending ? voteMutation.variables?.review.review_id : null}
            reportingReviewId={reportReviewMutation.isPending ? reportReviewMutation.variables?.review.review_id : null}
            reportedReviewIds={reportedReviewIds}
          />
        ) : null}
        {document && isRedacted && activeTab === "recommender" ? (
          <ProtectedInspectorPanel title="Recommender bloqueado" description="Este documento bloqueado no puede usarse como semilla ni contexto de recomendación." />
        ) : null}
        {activeTab === "recommender" && !isRedacted ? (
          <RecommenderTab
            searchResults={(response?.results ?? []).filter((result) => !isRedactedDocument(result))}
            recommendations={recommendationsMutation.data}
            selectedDocId={document?.doc_id}
            isLoading={recommendationsMutation.isPending}
            error={recommendationsMutation.error instanceof ApiClientError ? recommendationsMutation.error : null}
            onGenerate={() => recommendationsMutation.mutate()}
            onSelectDocument={onSelectDocument}
          />
        ) : null}
        {document && activeTab === "access" ? (
          <AccessTab
            document={document}
            blockedCount={response?.blocked_by_policy_count ?? 0}
            error={detailError}
            onRequestAccess={onRequestAccess}
          />
        ) : null}
        {document && activeTab === "graph" ? (
          <GraphPreview
            document={document}
            documents={response?.results ?? [document]}
            personId={personId}
            intent={response?.interpreted_intent}
          />
        ) : null}
        {activeTab === "debug" && response ? <DebugTab payload={debugPayload} /> : null}
      </div>
    </aside>
  );
}

function EmptyInspector() {
  return (
    <div className="flex min-h-[420px] flex-col items-center justify-center text-center">
      <div className="flex h-14 w-14 items-center justify-center rounded-lg bg-bindex-light text-bindex-grayText">
        <BindexIcon name="fingerprint" className="h-7 w-7" />
      </div>
      <h3 className="mt-4 text-sm font-black text-bindex-ink">Selecciona un resultado</h3>
      <p className="mt-2 max-w-xs text-sm leading-6 text-bindex-grayText">
        Aquí verás metadata, ABAC, grafo y debug de la búsqueda activa.
      </p>
    </div>
  );
}

function AccessDeniedPanel({ docId }: { docId: string }) {
  return (
    <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <div className="flex items-center gap-2 font-black">
        <BindexIcon name="warning" className="h-4 w-4" />
        Acceso denegado
      </div>
      <p className="mt-2 leading-6">
        El detalle de {docId} respondió <b>access_denied</b>. Bindex conserva el resultado listado, pero evita
        renderizar datos protegidos del detalle.
      </p>
    </div>
  );
}

function RedactedInspectorNotice({ docId }: { docId: string }) {
  return (
    <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <div className="flex items-center gap-2 font-black">
        <BindexIcon name="lock" className="h-4 w-4" />
        Vista limitada por permisos
      </div>
      <p className="mt-2 leading-6">
        {docId} coincide con la búsqueda, pero tus privilegios actuales no permiten abrirlo ni ver contenido protegido.
      </p>
    </div>
  );
}

function RedactedSummaryTab({
  document,
  onRequestAccess,
}: {
  document: DocumentResult;
  onRequestAccess: (document: DocumentResult) => void;
}) {
  return (
    <div className="space-y-4" data-tour-id="summary-tab-panel">
      <section className="min-w-0 overflow-hidden rounded-lg border border-red-200 bg-white p-4">
        <div className="flex min-w-0 items-start justify-between gap-3 max-sm:flex-col">
          <div className="min-w-0 max-w-full">
            <div className="flex flex-wrap gap-2">
              <StatusPill tone="red">BLOCKED</StatusPill>
              <StatusPill tone="blue">{document.doc_id}</StatusPill>
              <StatusPill tone="aqua">{document.file_type ?? "Archivo"}</StatusPill>
              {document.version ? <StatusPill tone="neutral">Versión {formatDocumentVersion(document.version)}</StatusPill> : null}
            </div>
            <h3 className="mt-3 min-w-0 text-sm font-black leading-5 text-bindex-navy [overflow-wrap:anywhere]">
              {document.title}
            </h3>
            <p className="mt-2 text-sm font-semibold leading-6 text-red-800">
              No se muestra resumen, ruta, URL, metadata extra, personas, autores ni reviews.
            </p>
          </div>
        </div>
      </section>

      <div className="grid grid-cols-2 gap-3">
        <Fact label="Sensibilidad" value={document.sensitivity_level ?? "n/a"} />
        <Fact label="Dominio" value={document.domain_name ?? document.domain_id ?? "n/a"} />
        <Fact label="Colección" value={document.collection_name ?? document.collection_id ?? "n/a"} />
        <Fact label="Compliance" value={document.compliance_policy ?? "n/a"} />
        <Fact label="Access level" value={accessLevelLabel(document)} />
        <Fact label="Versión" value={formatDocumentVersion(document.version)} />
        <Fact label="Creado" value={formatDocumentDate(document.created_at)} />
        <Fact label="Actualizado" value={formatDocumentDate(document.last_modified_at)} />
        <Fact label="Área responsable" value={responsibleArea(document) ?? "n/a"} />
      </div>

      <div>
        <h3 className="mb-2 text-xs font-black text-bindex-grayText">Topics visibles</h3>
        <div className="flex flex-wrap gap-2">
          {document.topics.length === 0 ? (
            <StatusPill>Sin topics</StatusPill>
          ) : (
            document.topics.map((topic) => (
              <StatusPill key={topic.topic_id} tone="neutral">
                {topic.topic_name ?? topic.topic_id}
              </StatusPill>
            ))
          )}
        </div>
      </div>

      <button
        type="button"
        onClick={() => onRequestAccess(document)}
        className="inline-flex min-h-10 w-full items-center justify-center gap-2 rounded-lg border border-red-200 bg-white px-4 text-sm font-black text-red-700 transition hover:border-red-300 hover:bg-red-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-300"
        data-tour-id="request-access-button"
      >
        <BindexIcon name="automatic-access" className="h-4 w-4" />
        Solicitar permiso
      </button>
    </div>
  );
}

function ProtectedInspectorPanel({ title, description }: { title: string; description: string }) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <div className="flex items-center gap-2 font-black">
        <BindexIcon name="lock" className="h-4 w-4" />
        {title}
      </div>
      <p className="mt-2 leading-6">{description}</p>
    </div>
  );
}

function isRedactedDocument(document: DocumentResult) {
  return document.is_redacted === true || document.access.decision === "BLOCKED";
}

function accessLevelLabel(document: DocumentResult) {
  if (isRedactedDocument(document)) {
    return "BLOCKED";
  }
  return document.access.access_level ?? "n/a";
}

function responsibleArea(document: DocumentResult) {
  return document.department_name ?? document.department_id ?? null;
}

function formatDocumentVersion(version?: string | null) {
  if (!version) {
    return "n/a";
  }
  return /^\d+$/.test(version) ? `v${version}` : version;
}

function SummaryTab({
  document,
  response,
  searchModeLevel,
}: {
  document: DocumentResult;
  response?: SearchResponse | null;
  searchModeLevel: SearchModeLevel;
}) {
  const highlightTerms = useMemo(
    () => buildDocumentHighlightTerms(document, response, searchModeLevel),
    [document, response, searchModeLevel],
  );

  return (
    <div className="space-y-4" data-tour-id="summary-tab-panel">
      <div>
        <div className="flex flex-wrap gap-2">
          <StatusPill tone="blue">{document.doc_id}</StatusPill>
          <StatusPill tone="aqua">{document.file_type ?? "Archivo"}</StatusPill>
          <StatusPill tone={accessTone(document.access.decision)} className="h-auto min-h-6 max-w-full flex-wrap py-1 leading-tight">
            {formatAccessDecision(document.access.decision)}
          </StatusPill>
        </div>
        <HighlightedSummary text={document.abstract} terms={highlightTerms} />
      </div>

      <section className="space-y-3">
        <SectionHeading>Metadatos clave</SectionHeading>
        <LifecycleTimeline currentStatus={document.lifecycle_status} />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Fact label="Versión" value={formatDocumentVersion(document.version)} />
          <Fact label="Dominio" value={document.domain_name ?? document.domain_id ?? "n/a"} />
          <Fact label="Área responsable" value={responsibleArea(document) ?? "n/a"} />
          <Fact label="Colección" value={document.collection_name ?? document.collection_id ?? "n/a"} />
        </div>
      </section>

      <section className="space-y-3">
        <SectionHeading>Gobierno y acceso</SectionHeading>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Fact label="Sensibilidad" value={document.sensitivity_level ?? "n/a"} />
          <Fact label="Nivel de acceso" value={accessLevelLabel(document)} />
          <Fact label="Compliance" value={document.compliance_policy ?? "n/a"} />
          <Fact label="Origen" value={<SourceSystemBadge sourceSystem={document.source_system} size="full" />} />
          <Fact label="Protección" value={document.encryption_method ?? "n/a"} />
          <Fact label="Uso externo" value={formatNullableFlag(document.is_externally_visible)} />
        </div>
      </section>

      <PeopleSection owners={document.owners ?? []} authors={document.authors ?? []} />

      <div>
        <SectionHeading className="mb-2">Topics</SectionHeading>
        <div className="flex flex-wrap gap-2">
          {document.topics.length === 0 ? (
            <StatusPill>Sin topics</StatusPill>
          ) : (
            document.topics.map((topic) => (
              <StatusPill key={topic.topic_id} tone="neutral">
                {topic.topic_name ?? topic.topic_id}
              </StatusPill>
            ))
          )}
        </div>
      </div>

      <div>
        <SectionHeading className="mb-2">Tags</SectionHeading>
        <div className="flex flex-wrap gap-2">
          {(document.tags ?? []).length === 0 ? (
            <StatusPill>Sin tags</StatusPill>
          ) : (
            (document.tags ?? []).map((tag) => (
              <StatusPill key={tag} tone="neutral">
                {tag}
              </StatusPill>
            ))
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-bindex-border pt-4 text-xs font-semibold text-bindex-grayText">
        <div className="flex items-center gap-2">
          <BindexIcon name="update" className="h-4 w-4" />
          Actualizado {formatDocumentDate(document.last_modified_at)}
        </div>
        {document.url ? (
          <a
            href={document.url}
            target="_blank"
            rel="noreferrer"
            data-tour-id="open-document-link"
            className="inline-flex min-h-9 items-center gap-2 rounded-md border border-bindex-action/30 bg-white px-3 text-xs font-black text-bindex-action shadow-sm transition hover:border-bindex-action hover:bg-bindex-action hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-action"
            title="Abrir archivo original"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Abrir documento
          </a>
        ) : null}
      </div>
    </div>
  );
}

function PeopleSection({ owners, authors }: { owners: PersonRef[]; authors: PersonRef[] }) {
  if (owners.length === 0 && authors.length === 0) {
    return null;
  }

  return (
    <section className="rounded-md border border-bindex-border bg-white px-3 py-3">
      <SectionHeading className="mb-3">Responsables</SectionHeading>
      <div className="space-y-3">
        {owners.length > 0 ? <PeopleGroup label="Owner" people={owners} /> : null}
        {authors.length > 0 ? <PeopleGroup label="Redactores" people={authors} /> : null}
      </div>
    </section>
  );
}

function formatNullableFlag(value: boolean | string | null | undefined): string {
  if (value === true || value === "true") {
    return "Sí";
  }
  if (value === false || value === "false") {
    return "No";
  }
  return "n/a";
}

function PeopleGroup({ label, people }: { label: string; people: PersonRef[] }) {
  return (
    <div>
      <div className="mb-2 text-[11px] font-black uppercase text-bindex-grayText">{label}</div>
      <div className="space-y-2">
        {people.map((person) => (
          <PersonLine key={`${label}-${person.person_id}`} person={person} />
        ))}
      </div>
    </div>
  );
}

function PersonLine({ person }: { person: PersonRef }) {
  const displayName = person.name || person.person_id;

  return (
    <div className="min-w-0 rounded-md bg-bindex-sky/5 px-3 py-2">
      <div className="truncate text-xs font-black text-bindex-ink">{displayName}</div>
      {person.role ? <div className="mt-0.5 truncate text-[11px] font-semibold text-bindex-grayText">{person.role}</div> : null}
      {person.email ? (
        <a
          href={`mailto:${person.email}`}
          className="mt-1 block truncate text-[11px] font-bold text-bindex-action hover:underline"
        >
          {person.email}
        </a>
      ) : null}
    </div>
  );
}

function HighlightedSummary({ text, terms }: { text?: string | null; terms: string[] }) {
  const summary = text ?? "Sin resumen disponible para este documento.";
  const segments = useMemo(() => splitHighlightedText(summary, terms), [summary, terms]);

  return (
    <p className="mt-4 text-sm leading-6 text-bindex-grayText">
      {segments.map((segment, index) =>
        segment.highlighted ? (
          <strong key={`${segment.text}-${index}`} className="font-black text-bindex-ink">
            {segment.text}
          </strong>
        ) : (
          <span key={`${segment.text}-${index}`}>{segment.text}</span>
        ),
      )}
    </p>
  );
}

function AccessTab({
  document,
  blockedCount,
  error,
  onRequestAccess,
}: {
  document: DocumentResult;
  blockedCount: number;
  error?: ApiClientError | null;
  onRequestAccess: (document: DocumentResult) => void;
}) {
  const isRedacted = isRedactedDocument(document);
  const isOverrideAccess = document.access.decision === "ALLOWED_BY_OVERRIDE";
  const requestStatus = document.access.request_status ?? (isOverrideAccess ? "APPROVED" : null);
  return (
    <div className="space-y-4">
      {error ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          El refresco de detalle respondió <b>{error.detail}</b> con HTTP {error.status}.
        </div>
      ) : null}
      <div className="rounded-lg border border-bindex-border bg-bindex-light p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2">
            <BindexIcon name="unique-key" className="h-5 w-5 text-bindex-action" />
            <h3 className="text-sm font-black text-bindex-navy">Decisión ABAC</h3>
          </div>
          <StatusPill tone={accessTone(document.access.decision)}>
            {formatAccessDecision(document.access.decision)}
          </StatusPill>
        </div>
        <p className="mt-3 text-sm leading-6 text-bindex-grayText">{document.access.reason}</p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <Fact label="Nivel de acceso" value={accessLevelLabel(document)} />
        <Fact label="Blocked count" value={String(blockedCount)} />
      </div>

      {isOverrideAccess ? (
        <section className="rounded-lg border border-bindex-sky/40 bg-bindex-sky/10 p-4">
          <div className="flex items-center gap-2 text-sm font-black text-bindex-navy">
            <BindexIcon name="automatic-access" className="h-4 w-4 text-bindex-action" />
            Permiso temporal
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <Fact label="Request status" value={requestStatus ?? "n/a"} />
            <Fact label="Válido hasta" value={formatDocumentDateTime(document.access.valid_until)} />
            <Fact label="Override" value={document.access.override_id ?? "n/a"} />
            <Fact label="Audit" value={document.access.audit_id ?? "n/a"} />
          </div>
        </section>
      ) : null}

      {isRedacted ? (
        <button
          type="button"
          onClick={() => onRequestAccess(document)}
          className="inline-flex min-h-10 w-full items-center justify-center gap-2 rounded-lg border border-red-200 bg-white px-4 text-sm font-black text-red-700 transition hover:border-red-300 hover:bg-red-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-300"
          data-tour-id="request-access-button"
        >
          <BindexIcon name="automatic-access" className="h-4 w-4" />
          Solicitar permiso temporal
        </button>
      ) : null}

      <div className="rounded-lg border border-bindex-correct/30 bg-bindex-correct/10 p-4 text-sm text-bindex-correct">
        <div className="flex items-center gap-2 font-black">
          <BindexIcon name="automatic-access" className="h-4 w-4" />
          Política visible
        </div>
        <p className="mt-2 leading-6">
          La interfaz mantiene la decisión separada del ranking para que el usuario entienda por qué ve o no ve cada
          documento.
        </p>
      </div>
    </div>
  );
}

type DebugExplainPlan = {
  capability?: string;
  answer_type?: string;
  operation?: string | null;
  group_by?: string | null;
  query_strategy?: string;
  safety?: string[];
  execution_steps?: string[];
  limitations?: string[];
};

function DebugTab({ payload }: { payload: Record<string, unknown> }) {
  const [copied, setCopied] = useState(false);
  const serializedPayload = useMemo(() => JSON.stringify(payload, null, 2), [payload]);
  const debug = payload.debug as {
    explain_plan?: DebugExplainPlan | null;
    executed_query?: { query_name?: string; query_language?: string };
    fallback_strategy?: string | null;
    trace_steps?: string[];
  } | null | undefined;
  const executedQuery = debug?.executed_query;
  const explainPlan = debug?.explain_plan;
  const fallbackStrategy = String(payload.fallback_strategy ?? debug?.fallback_strategy ?? "none");
  const traceSteps = debug?.trace_steps ?? [];
  const hybridDebug = buildHybridDebugSummary(fallbackStrategy, traceSteps);
  const executionLabel = executedQuery?.query_name
    ? `${executedQuery.query_name} · Query code`
    : "Sin query ejecutada · Planner";

  async function copyDebugPayload() {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(serializedPayload);
      } else {
        const textarea = document.createElement("textarea");
        textarea.value = serializedPayload;
        textarea.setAttribute("readonly", "");
        textarea.style.position = "fixed";
        textarea.style.opacity = "0";
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand("copy");
        document.body.removeChild(textarea);
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="space-y-4" data-tour-id="debug-tab">
      <div className="grid grid-cols-2 gap-3">
        <Fact label="Audit" value={String(payload.audit_id ?? "n/a")} />
        <Fact label="Thread" value={String(payload.thread_id ?? "n/a")} />
      </div>
      {explainPlan ? (
        <div className="rounded-lg border border-bindex-border bg-white p-4">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-sm font-black text-bindex-navy">Controlled retrieval plan</div>
              <p className="mt-1 text-xs leading-5 text-bindex-grayText">{explainPlan.query_strategy}</p>
            </div>
            <StatusPill tone="blue">{explainPlan.capability ?? "planner"}</StatusPill>
          </div>
          <div className="mt-3 grid grid-cols-3 gap-2">
            <Fact label="Answer" value={explainPlan.answer_type ?? "n/a"} />
            <Fact label="Operation" value={explainPlan.operation ?? "n/a"} />
            <Fact label="Group by" value={explainPlan.group_by ?? "n/a"} />
          </div>
          <DebugList title="Execution" items={explainPlan.execution_steps ?? []} />
          <DebugList title="Safety" items={explainPlan.safety ?? []} />
          <DebugList title="Limits" items={explainPlan.limitations ?? []} />
        </div>
      ) : null}
      {hybridDebug ? (
        <div className="rounded-lg border border-bindex-sky/40 bg-bindex-sky/5 p-4">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-sm font-black text-bindex-navy">{hybridDebug.title}</div>
              <p className="mt-1 text-xs leading-5 text-bindex-grayText">{hybridDebug.description}</p>
            </div>
            <StatusPill tone="aqua">{hybridDebug.badge}</StatusPill>
          </div>
          <DebugList title="Hybrid steps" items={hybridDebug.steps} />
        </div>
      ) : null}
      <div className="rounded-lg border border-bindex-border bg-white">
        <div className="flex items-center justify-between gap-3 border-b border-bindex-border px-4 py-3">
          <div className="min-w-0">
            <div className="text-sm font-black text-bindex-navy">Debug response</div>
            <div className="mt-1 truncate text-[11px] font-bold text-bindex-grayText">
              {executionLabel}
            </div>
          </div>
          <button
            type="button"
            onClick={copyDebugPayload}
            data-tour-id="debug-copy"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-bindex-border text-bindex-grayText transition hover:border-bindex-sky hover:bg-bindex-sky/10 hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
            aria-label={copied ? "Debug copiado" : "Copiar debug"}
            title={copied ? "Copiado" : "Copiar debug"}
          >
            {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
          </button>
        </div>
        <pre className="max-h-[560px] overflow-auto rounded-b-lg bg-bindex-navy p-4 text-xs leading-5 text-white/90">
          {serializedPayload}
        </pre>
      </div>
    </div>
  );
}

function DebugList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) {
    return null;
  }

  return (
    <div className="mt-3">
      <div className="text-[11px] font-black uppercase text-bindex-grayText">{title}</div>
      <ul className="mt-1 space-y-1 text-xs leading-5 text-bindex-grayText">
        {items.map((item) => (
          <li key={item} className="flex gap-2">
            <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-bindex-sky" />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function buildHybridDebugSummary(fallbackStrategy: string, traceSteps: string[]) {
  if (!isHybridFallbackStrategy(fallbackStrategy)) {
    return null;
  }

  const steps = traceSteps
    .map(formatHybridTraceStep)
    .filter((step, index, allSteps): step is string => Boolean(step) && allSteps.indexOf(step) === index);

  return {
    title: "Hybrid extension",
    badge: formatFallbackStrategy(fallbackStrategy),
    description:
      "Después del plan controlado L1, Hybrid puede ampliar la búsqueda con señales semánticas, grafo y fusión de resultados, manteniendo ABAC.",
    steps:
      steps.length > 0
        ? steps
        : [
            "Run controlled L1 retrieval first.",
            "Expand with semantic and graph signals when available.",
            "Merge results and keep access policy in force.",
          ],
  };
}

function isHybridFallbackStrategy(strategy: string) {
  return strategy.startsWith("hybrid_") || strategy.startsWith("level2_") || strategy === "delegated_to_level1";
}

function formatFallbackStrategy(strategy: string) {
  const labels: Record<string, string> = {
    hybrid_graph_semantic: "Hybrid",
    level2_semantic_no_candidates: "Hybrid fallback",
    level2_embedding_unavailable: "L1 fallback",
    level2_semantic_unavailable: "L1 fallback",
    delegated_to_level1: "L1 only",
  };
  return labels[strategy] ?? strategy.replaceAll("_", " ");
}

function formatHybridTraceStep(step: string) {
  const labels: Record<string, string> = {
    run_level1_retrieval: "Run L1 controlled retrieval.",
    decide_hybrid_continuation: "Decide whether Hybrid should continue.",
    build_semantic_filters: "Build semantic filters from catalogs and L1 context.",
    embed_query: "Embed the prompt for semantic candidate search.",
    find_semantic_candidates: "Find semantic candidates under the same catalog context.",
    filter_semantic_candidates: "Remove candidates that do not fit filters or metadata.",
    apply_semantic_abac: "Apply ABAC before exposing semantic candidates.",
    merge_hybrid_results: "Merge L1, semantic and graph signals into one ranked list.",
    build_level2_response: "Build the Hybrid response.",
    persist_level2_audit: "Persist audit trace for the Hybrid search.",
  };
  return labels[step] ?? step.replaceAll("_", " ");
}

function SectionHeading({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <h3 className="shrink-0 text-[13px] font-black leading-5 text-bindex-navy">{children}</h3>
      <span className="h-px flex-1 bg-bindex-border" aria-hidden="true" />
    </div>
  );
}

function LifecycleTimeline({ currentStatus }: { currentStatus?: string | null }) {
  const normalizedStatus = currentStatus?.trim().toUpperCase() ?? "";
  const currentIndex = lifecycleStages.findIndex((stage) => stage.code === normalizedStatus);
  const currentLabel = currentIndex >= 0 ? lifecycleStages[currentIndex].label : currentStatus || "n/a";
  const currentBadge = currentIndex >= 0 ? "Actual" : currentStatus ? "Fuera de catálogo" : "Sin estado";

  return (
    <div className="rounded-lg border border-bindex-border bg-white px-3 py-3">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <div className="text-[11px] font-black leading-4 text-bindex-grayText">Ciclo de vida</div>
          <div className="mt-0.5 text-sm font-black text-bindex-navy">{currentLabel}</div>
        </div>
        <span className="shrink-0 rounded-full border border-bindex-sky/40 bg-bindex-sky/10 px-2.5 py-1 text-[10px] font-black text-bindex-core">
          {currentBadge}
        </span>
      </div>

      <ol className="grid gap-0.5">
        {lifecycleStages.map((stage, index) => {
          const isCurrent = index === currentIndex;
          const isPast = currentIndex >= 0 && index < currentIndex;
          const isFuture = currentIndex >= 0 && index > currentIndex;

          return (
            <li
              key={stage.code}
              className={`grid grid-cols-[18px_minmax(0,1fr)] gap-2 rounded-md px-1.5 py-1.5 transition ${
                isCurrent ? "bg-bindex-sky/10 text-bindex-core" : "text-bindex-grayText hover:bg-bindex-light/70"
              }`}
            >
              <span className="relative flex justify-center">
                {index > 0 ? (
                  <span
                    aria-hidden="true"
                    className={`absolute -top-2 h-2 w-px ${isPast || isCurrent ? "bg-bindex-sky" : "bg-bindex-border"}`}
                  />
                ) : null}
                {index < lifecycleStages.length - 1 ? (
                  <span
                    aria-hidden="true"
                    className={`absolute top-4 h-[calc(100%+2px)] w-px ${
                      isPast ? "bg-bindex-sky" : "bg-bindex-border"
                    }`}
                  />
                ) : null}
                <span
                  className={`relative z-10 flex h-4.5 w-4.5 items-center justify-center rounded-full border bg-white ${
                    isCurrent
                      ? "border-bindex-core bg-bindex-core text-white shadow-[0_0_0_3px_rgba(73,170,245,0.20)]"
                      : isPast
                        ? "border-bindex-sky bg-bindex-sky text-white"
                        : "border-bindex-border text-transparent"
                  }`}
                >
                  {isPast ? <Check className="h-3 w-3" strokeWidth={3} /> : null}
                  {isCurrent ? <span className="h-1.5 w-1.5 rounded-full bg-white" /> : null}
                </span>
              </span>
              <span className="min-w-0">
                <span className={`block text-xs leading-4 ${isCurrent ? "font-black" : "font-bold"}`}>
                  {stage.label}
                </span>
                <span
                  className={`block truncate text-[10px] font-semibold leading-4 ${
                    isCurrent ? "text-bindex-core/80" : isFuture ? "text-bindex-grayText/60" : "text-bindex-grayText/80"
                  }`}
                >
                  {stage.code}
                </span>
              </span>
            </li>
          );
        })}
      </ol>

      {currentIndex < 0 && currentStatus ? (
        <p className="mt-3 rounded-md bg-bindex-light px-2.5 py-2 text-[11px] font-semibold leading-4 text-bindex-grayText">
          Estado recibido fuera del catálogo: <span className="font-black text-bindex-ink">{currentStatus}</span>
        </p>
      ) : null}
    </div>
  );
}

function Fact({
  className = "",
  emphasis = false,
  label,
  value,
}: {
  className?: string;
  emphasis?: boolean;
  label: string;
  value: ReactNode;
}) {
  return (
    <div
      className={`min-w-0 rounded-lg border p-3 ${
        emphasis ? "border-bindex-sky/40 bg-bindex-sky/10" : "border-bindex-border bg-white"
      } ${className}`}
    >
      <div className="text-[11px] font-black leading-4 text-bindex-grayText">{label}</div>
      <div className={`mt-1 min-w-0 break-words text-sm font-bold leading-5 ${emphasis ? "text-bindex-core" : "text-bindex-ink"}`}>
        {value}
      </div>
    </div>
  );
}
