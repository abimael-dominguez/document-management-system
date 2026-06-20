import { useEffect, useId, useState } from "react";
import { Check, ChevronDown, Copy, ExternalLink } from "lucide-react";

import type { ApiClientError } from "../../shared/api/client";
import type {
  DocumentResult,
  GraphRecommendation,
  SearchAggregateRow,
  SearchLevel3StreamStatus,
  SearchResponse,
  SynthesisMode,
} from "../../shared/api/types";
import { formatDocumentDate } from "../../domain/documents";
import { searchModeOptions, synthesisModeOptions, type SearchModeLevel } from "../../domain/search";
import { BindexIcon } from "../../shared/ui/BindexIcon";
import { StatusPill } from "../../shared/ui/StatusPill";
import { SearchResultCard } from "./SearchResultCard";

type SearchResultsProps = {
  response?: SearchResponse | null;
  selectedDocId?: string | null;
  onSelect: (document: DocumentResult) => void;
  onRequestAccess: (document: DocumentResult) => void;
  onAggregateRowSelect?: (row: SearchAggregateRow, groupBy?: string | null) => void;
  drilldownReturn?: { title: string; label: string; resultLimit?: number; totalCount?: number } | null;
  onReturnToAggregate?: () => void;
  isSearching: boolean;
  error?: ApiClientError | null;
  submittedPrompt?: string;
  intentTopicIds?: string[];
  resultLimit?: number;
  searchModeLevel: SearchModeLevel;
  synthesisMode: SynthesisMode;
  onSynthesisModeChange: (value: SynthesisMode) => void;
  onGenerateSynthesis?: () => void;
};

export function SearchResults({
  response,
  selectedDocId,
  onSelect,
  onRequestAccess,
  onAggregateRowSelect,
  drilldownReturn,
  onReturnToAggregate,
  isSearching,
  error,
  submittedPrompt = "",
  intentTopicIds = [],
  resultLimit,
  searchModeLevel,
  synthesisMode,
  onSynthesisModeChange,
  onGenerateSynthesis,
}: SearchResultsProps) {
  const errorCopy = error ? getSearchErrorCopy(error, submittedPrompt) : null;
  const displayResponse = errorCopy ? null : response;
  const results = displayResponse?.results ?? [];
  const answerType = displayResponse?.answer_type ?? "documents";
  const noResultsCopy = displayResponse ? getNoResultsCopy(displayResponse) : null;
  const isStreamingSynthesis = isSearching && displayResponse?.answer_type === "synthesis";
  const isSynthesis = answerType === "synthesis";
  const [isSynthesisLensMenuOpen, setIsSynthesisLensMenuOpen] = useState(false);
  const canGenerateSynthesis =
    searchModeLevel === "level_2" && !isSearching && answerType === "documents" && results.length > 0;
  const activeSynthesisMode =
    synthesisModeOptions.find((option) => option.id === synthesisMode) ?? synthesisModeOptions[0];

  return (
    <section
      className={`relative min-w-0 rounded-lg border border-bindex-border bg-white shadow-panel ${isSynthesis ? "min-h-0" : "min-h-[520px]"}`}
      data-tour-id="search-results"
    >
      <div className={`flex flex-wrap items-center justify-between gap-3 border-b border-bindex-border px-5 max-sm:px-4 ${isSynthesis ? "py-3" : "py-4"}`}>
        <div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <h2 className="text-sm font-bold text-bindex-navy">{isSynthesis ? "Síntesis" : "Resultados"}</h2>
            {!isSynthesis && typeof resultLimit === "number" ? (
              <span className="text-xs font-semibold text-bindex-grayText">Hasta {resultLimit} documentos</span>
            ) : null}
          </div>
          <p className="mt-1 text-xs text-bindex-grayText">
            {displayResponse
              ? resultSummary(displayResponse, answerType, results.length)
              : "Ejecuta una consulta para ver ranking y acceso."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 sm:gap-3 max-sm:w-full">
          {canGenerateSynthesis ? (
            <div className="flex flex-col items-end gap-1.5 max-sm:w-full max-sm:items-stretch">
              <div className="inline-flex max-w-full items-center gap-1 rounded-full border border-bindex-border/80 bg-bindex-light/65 p-1 shadow-[0_1px_8px_rgba(7,33,70,0.05)] max-sm:flex max-sm:w-full max-sm:flex-wrap max-sm:rounded-xl">
                <div className="relative min-w-0 max-sm:flex-1">
                  <button
                    type="button"
                    onClick={() => setIsSynthesisLensMenuOpen((isOpen) => !isOpen)}
                    className="inline-flex h-8 max-w-[210px] items-center gap-2 rounded-full border border-transparent bg-white/90 px-3 text-[11px] font-semibold text-bindex-ink transition hover:border-bindex-border hover:bg-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky max-sm:w-full max-sm:max-w-none max-sm:justify-between"
                    aria-haspopup="listbox"
                    aria-expanded={isSynthesisLensMenuOpen}
                    title="Cambiar lente de síntesis"
                  >
                    <span className="truncate">{activeSynthesisMode.label}</span>
                    <ChevronDown
                      aria-hidden="true"
                      className={`h-3.5 w-3.5 shrink-0 text-bindex-grayText transition ${isSynthesisLensMenuOpen ? "rotate-180" : ""}`}
                    />
                  </button>
                  {isSynthesisLensMenuOpen ? (
                    <div className="absolute right-0 z-30 mt-2 w-64 overflow-hidden rounded-xl border border-bindex-border bg-white p-1.5 text-left shadow-dropdown max-sm:left-0 max-sm:right-auto max-sm:w-[min(18rem,calc(100vw-3rem))]">
                      <div className="px-2.5 py-2 text-[10px] font-black uppercase tracking-wide text-bindex-grayText">
                        Output lens
                      </div>
                      <div role="listbox" aria-label="Output lens" className="grid gap-1">
                        {synthesisModeOptions.map((option) => {
                          const isSelected = option.id === synthesisMode;
                          return (
                            <button
                              key={option.id}
                              type="button"
                              role="option"
                              aria-selected={isSelected}
                              onClick={() => {
                                onSynthesisModeChange(option.id);
                                setIsSynthesisLensMenuOpen(false);
                              }}
                              className={`grid grid-cols-[18px_minmax(0,1fr)] items-start gap-2 rounded-lg px-2.5 py-2 text-left transition ${
                                isSelected
                                  ? "bg-bindex-sky/10 text-bindex-core"
                                  : "text-bindex-ink hover:bg-bindex-light hover:text-bindex-core"
                              }`}
                            >
                              <span className="mt-0.5 flex h-4 w-4 items-center justify-center">
                                {isSelected ? <Check className="h-3.5 w-3.5" /> : null}
                              </span>
                              <span className="min-w-0">
                                <span className="block truncate text-xs font-black">{option.label}</span>
                                <span className="mt-0.5 block text-[11px] font-semibold leading-4 text-bindex-grayText">
                                  {option.description}
                                </span>
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={onGenerateSynthesis}
                  className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-full border border-bindex-sky/40 bg-bindex-sky/10 px-3.5 text-[11px] font-bold text-bindex-core shadow-[0_1px_5px_rgba(73,170,245,0.14)] transition hover:border-bindex-sky/70 hover:bg-bindex-sky/20 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky max-sm:flex-1"
                  title={`Generar síntesis con ${activeSynthesisMode.label}`}
                >
                  <BindexIcon name="ai" className="h-3.5 w-3.5" />
                  <span>Generar síntesis</span>
                </button>
              </div>
            </div>
          ) : null}
        </div>
      </div>

      {errorCopy ? (
        <div className={`m-5 rounded-lg border p-4 text-sm ${errorCopy.className}`} data-tour-id="search-error">
          <div className="flex items-center gap-2 font-bold">
            <BindexIcon name="warning" className="h-4 w-4" />
            {errorCopy.title}
          </div>
          <p className="mt-2">{errorCopy.description}</p>
          <p className="mt-2 text-xs font-semibold opacity-75">
            Technical: HTTP {errorCopy.httpStatus} · code {errorCopy.code}
            {"reason" in errorCopy && errorCopy.reason ? ` · reason ${errorCopy.reason}` : ""}
          </p>
        </div>
      ) : null}

      {isSearching && !isStreamingSynthesis ? <ResultSkeleton /> : null}

      {!isSearching && !errorCopy && !response ? <EmptyResults /> : null}

      {!isSearching && displayResponse && answerType === "documents" && drilldownReturn ? (
        <DrilldownReturnBar drilldownReturn={drilldownReturn} onReturn={onReturnToAggregate} />
      ) : null}

      {!isSearching && displayResponse && answerType === "documents" && results.length === 0 ? (
        <div className="m-5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          <div className="flex items-center gap-2 font-bold">
            <BindexIcon name="warning" className="h-4 w-4" />
            {noResultsCopy?.title}
          </div>
          <p className="mt-2">{noResultsCopy?.description}</p>
          <p className="mt-2 text-xs font-semibold opacity-75">Technical: HTTP 200 · result_code {noResultsCopy?.code}</p>
        </div>
      ) : null}

      {!isSearching && displayResponse?.aggregate && answerType === "aggregate" ? (
        <AggregateAnswer response={displayResponse} onRowSelect={onAggregateRowSelect} />
      ) : null}

      {!isSearching && displayResponse?.recommendations && answerType === "recommendations" ? (
        <RecommendationAnswer response={displayResponse} onSelect={onSelect} />
      ) : null}

      {!isSearching && displayResponse?.guidance && answerType === "guided_limit" ? (
        <GuidedLimitAnswer response={displayResponse} />
      ) : null}

      {displayResponse && answerType === "synthesis" ? (
        <SynthesisAnswer response={displayResponse} onSelect={onSelect} />
      ) : null}

      {!isSearching && displayResponse && answerType === "documents" ? (
        <div className="grid gap-6 rounded-b-lg bg-white p-5 max-sm:gap-4 max-sm:p-3">
          {results.map((document, index) => (
            <SearchResultCard
              key={document.doc_id}
              document={document}
              index={index}
              isSelected={selectedDocId === document.doc_id}
              isSearching={isSearching}
              intentTopicIds={intentTopicIds}
              onSelect={onSelect}
              onRequestAccess={onRequestAccess}
            />
          ))}
        </div>
      ) : null}
    </section>
  );
}

function SynthesisAnswer({
  response,
  onSelect,
}: {
  response: SearchResponse;
  onSelect: (document: DocumentResult) => void;
}) {
  const [copied, setCopied] = useState(false);
  const answer = response.answer_markdown?.trim();
  const streamStatus = response.stream_status;
  const synthesisModeLabel = getSynthesisModeLabel(response);
  const visibleEvidenceCount = synthesisVisibleEvidenceCount(response);
  const citationCount = (response.citations?.length ?? 0) || visibleEvidenceCount;
  const reviewInsightCount = synthesisReviewInsightCount(response);
  const blockedEvidenceCount = synthesisBlockedEvidenceCount(response);
  const documentsByCitation = new Map<string, DocumentResult>();
  for (const document of response.results) {
    documentsByCitation.set(document.doc_id, document);
  }
  for (const citation of response.citations ?? []) {
    const document = response.results.find((result) => result.doc_id === citation.doc_id);
    if (document) {
      documentsByCitation.set(citation.citation_id, document);
      documentsByCitation.set(citation.doc_id, document);
    }
  }
  if (!answer && !streamStatus) {
    return (
      <div className="m-5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
        No hubo evidencia suficiente para redactar una síntesis.
      </div>
    );
  }

  return (
    <div className="grid min-w-0 max-w-full gap-3 overflow-hidden rounded-b-lg bg-white p-4 max-sm:p-3" data-tour-id="synthesis-answer">
      <div className="grid min-w-0 gap-3 rounded-lg border border-bindex-border bg-white px-4 py-3 shadow-sm">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2 text-sm">
          <div className="min-w-0">
            <span className="font-black text-bindex-navy">Memo consultivo</span>
            <span
              className="ml-2 font-semibold text-bindex-grayText"
              title={response.template_version ? `Plantilla auditada: ${response.template_version}` : undefined}
            >
              {synthesisModeLabel}
            </span>
          </div>
          <div className="flex min-w-0 flex-wrap gap-2 text-xs font-bold text-bindex-grayText">
            <span>{citationCount} citas</span>
            <span>{reviewInsightCount} reviews</span>
            <span>{blockedEvidenceCount} omitidos</span>
          </div>
        </div>

        <SynthesisTrace response={response} streamStatus={streamStatus} hasAnswer={Boolean(answer)} />
      </div>

      {answer ? <VerifiedMetadataBand response={response} documentsByCitation={documentsByCitation} /> : null}
      {answer || response.results.length > 0 ? (
        <SynthesisEvidenceDocuments response={response} documentsByCitation={documentsByCitation} onSelect={onSelect} />
      ) : null}

      <article className="min-w-0 overflow-hidden rounded-lg border border-bindex-border bg-white px-7 py-6 shadow-sm max-sm:px-4 max-sm:py-5">
        {answer ? (
          <MarkdownMemo
            markdown={answer}
            documentsByCitation={documentsByCitation}
            isStreaming={Boolean(streamStatus)}
            onSelect={onSelect}
          />
        ) : (
          <div className="grid gap-3 text-sm text-bindex-grayText">
            <div className="h-4 w-2/3 animate-pulse rounded bg-bindex-light" />
            <div className="h-4 w-5/6 animate-pulse rounded bg-bindex-light" />
            <div className="h-4 w-1/2 animate-pulse rounded bg-bindex-light" />
          </div>
        )}
      </article>

      {answer ? (
        <div className="flex justify-end px-1">
          <button
            type="button"
            onClick={() => {
              const writeAction = navigator.clipboard?.writeText(answer);
              if (writeAction) {
                void writeAction.then(() => {
                  setCopied(true);
                  window.setTimeout(() => setCopied(false), 1400);
                });
              }
            }}
            className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-transparent text-bindex-grayText transition hover:border-bindex-border hover:bg-bindex-light hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
            aria-label={copied ? "Memo copiado" : "Copiar memo"}
            title={copied ? "Copiado" : "Copiar memo"}
          >
            {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
          </button>
        </div>
      ) : null}

      {response.review_insights && response.review_insights.length > 0 ? (
        <div className="min-w-0 overflow-hidden rounded-lg border border-bindex-border bg-white p-4">
          <div className="text-xs font-black uppercase tracking-normal text-bindex-grayText">Señales de reviews usadas</div>
          <div className="mt-3 grid min-w-0 gap-2 md:grid-cols-2">
            {response.review_insights.map((insight) => (
              <div key={insight.doc_id} className="min-w-0 rounded-md border border-bindex-border bg-bindex-light/40 p-3 text-xs">
                <div className="break-words font-black text-bindex-navy">{insight.doc_id}</div>
                <p className="mt-1 line-clamp-2 font-semibold leading-5 text-bindex-grayText">
                  {insight.summary_text ?? "Sin señales de usuarios disponibles."}
                </p>
                <div className="mt-2 font-bold text-bindex-ink">
                  {insight.review_count} reviews · rating {insight.avg_rating.toFixed(1)}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function SynthesisTrace({
  hasAnswer,
  response,
  streamStatus,
}: {
  hasAnswer: boolean;
  response: SearchResponse;
  streamStatus?: SearchLevel3StreamStatus | null;
}) {
  const currentStage = streamStatus?.stage;
  const processingStepLabel = getProcessingSynthesisStepLabel(currentStage);
  const visibleEvidenceCount = synthesisVisibleEvidenceCount(response);
  const blockedEvidenceCount = synthesisBlockedEvidenceCount(response);
  const reviewInsightCount = synthesisReviewInsightCount(response);
  const hasAccessChecked = hasAnswer || Boolean(streamStatus) || (response.results?.length ?? 0) > 0;
  const hasEvidence =
    hasAnswer
    || currentStage === "evidence_ready"
    || currentStage === "synthesizing"
    || (response.results?.length ?? 0) > 0;
  const hasReviews =
    hasAnswer
    || currentStage === "synthesizing"
    || (response.review_insights?.length ?? 0) > 0;
  const hasMemo = hasAnswer || currentStage === "synthesizing";
  const steps = [
    {
      done: hasAccessChecked,
      label: "Permisos",
      meta: blockedEvidenceCount > 0 ? `${blockedEvidenceCount} documentos omitidos` : "...",
    },
    {
      done: hasEvidence,
      label: "Documentos de referencia",
      meta: hasEvidence
        ? visibleEvidenceCount > 0
          ? `${visibleEvidenceCount} documentos usados`
          : "sin documentos usados"
        : "...",
    },
    {
      done: hasReviews,
      label: "Opiniones de usuarios",
      meta: hasReviews
        ? reviewInsightCount > 0
          ? `${reviewInsightCount} señales`
          : "sin señales disponibles"
        : "...",
    },
    {
      done: hasMemo,
      label: "Síntesis",
      meta: streamStatus ? "..." : hasAnswer ? "lista" : "...",
    },
  ];

  return (
    <div
      className="grid gap-1 text-xs font-bold text-bindex-grayText"
      aria-label="Fases de síntesis"
      data-tour-id="synthesis-process"
    >
      {steps.map((step) => (
        <SynthesisTraceStep key={step.label} step={step} isProcessing={step.label === processingStepLabel} />
      ))}
      {streamStatus ? <div className="mt-2 text-bindex-grayText">{streamStatus.message}</div> : null}
    </div>
  );
}

function SynthesisTraceStep({
  step,
  isProcessing,
}: {
  step: { done: boolean; label: string; meta: string };
  isProcessing: boolean;
}) {
  const isChecked = step.done || isProcessing;

  return (
    <div className="relative grid min-h-6 grid-cols-[18px_minmax(0,1fr)] items-center gap-2">
      <span
        className={`relative z-[1] inline-flex h-4 w-4 items-center justify-center rounded-full border ${
          isChecked
            ? "border-bindex-core bg-bindex-core text-white"
            : "border-bindex-border bg-white text-transparent"
        } ${isProcessing ? "bindex-synthesis-step-processing" : ""}`}
        aria-hidden="true"
      >
        <Check className="h-2.5 w-2.5 stroke-[3]" />
      </span>
      <span className="flex flex-wrap items-baseline gap-2">
        <span className={isChecked ? "text-bindex-core" : "text-bindex-grayText"}>{step.label}</span>
        <span className="text-bindex-grayText">{step.meta}</span>
      </span>
    </div>
  );
}

function VerifiedMetadataBand({
  documentsByCitation,
  response,
}: {
  documentsByCitation: Map<string, DocumentResult>;
  response: SearchResponse;
}) {
  const citedDocuments = verifiedMetadataDocuments(response, documentsByCitation);
  const groups = buildVerifiedMetadataGroups(citedDocuments);

  if (citedDocuments.length === 0 || groups.length === 0) {
    return null;
  }

  return (
    <section className="min-w-0 overflow-hidden rounded-lg border border-bindex-border bg-white px-4 py-3 shadow-sm" aria-label="Metadatos verificados usados">
      <div className="flex min-w-0 flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs font-black uppercase tracking-wide text-bindex-grayText">Metadatos usados</div>
          <p className="mt-1 text-xs font-semibold text-bindex-grayText">
            Valores verificados en {citedDocuments.length} documentos citados; no dependen del texto generado.
          </p>
        </div>
        <div className="inline-flex shrink-0 items-center gap-1 rounded-md bg-bindex-light px-2 py-1 text-[11px] font-black text-bindex-core">
          <BindexIcon name="database" className="h-3.5 w-3.5" />
          Verificados
        </div>
      </div>
      <div className="mt-3 flex min-w-0 max-w-full flex-wrap gap-2">
        {groups.map((group) => (
          <MetadataChipGroup key={group.label} group={group} />
        ))}
      </div>
    </section>
  );
}

type MetadataGroup = {
  label: string;
  values: string[];
};

function MetadataChipGroup({ group }: { group: MetadataGroup }) {
  const visibleValues = group.values.slice(0, 3);
  const hiddenCount = group.values.length - visibleValues.length;

  return (
    <span className="inline-flex min-h-8 min-w-0 max-w-full items-center gap-1.5 rounded-full border border-bindex-border bg-bindex-light/70 px-3 text-xs font-semibold text-bindex-grayText max-sm:w-full">
      <span className="shrink-0 font-black text-bindex-navy">{group.label}</span>
      <span className="min-w-0 truncate text-bindex-ink">{visibleValues.join(", ")}</span>
      {hiddenCount > 0 ? <span className="shrink-0 text-bindex-grayText">+{hiddenCount}</span> : null}
    </span>
  );
}

function SynthesisEvidenceDocuments({
  documentsByCitation,
  onSelect,
  response,
}: {
  documentsByCitation: Map<string, DocumentResult>;
  onSelect: (document: DocumentResult) => void;
  response: SearchResponse;
}) {
  const documents = verifiedMetadataDocuments(response, documentsByCitation).slice(0, 5);

  if (documents.length === 0) {
    return null;
  }

  return (
    <section
      className="min-w-0 overflow-hidden rounded-lg border border-bindex-border bg-white px-4 py-3 shadow-sm"
      aria-label="Documentos usados por la síntesis"
      data-tour-id="synthesis-evidence-documents"
    >
      <div className="flex min-w-0 flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs font-black uppercase tracking-wide text-bindex-grayText">Documentos usados</div>
          <p className="mt-1 text-xs font-semibold text-bindex-grayText">
            Selecciona una fuente para revisar metadatos, acceso y ciclo de vida en el inspector.
          </p>
        </div>
        <div className="inline-flex shrink-0 items-center gap-1 rounded-md bg-bindex-light px-2 py-1 text-[11px] font-black text-bindex-core">
          <BindexIcon name="document" className="h-3.5 w-3.5" />
          {documents.length} fuentes
        </div>
      </div>

      <div className="mt-3 grid min-w-0 gap-2 md:grid-cols-2">
        {documents.map((document, index) => (
          <button
            key={document.doc_id}
            type="button"
            onClick={() => onSelect(document)}
            className="group grid min-h-16 min-w-0 grid-cols-[28px_minmax(0,1fr)] items-start gap-2 overflow-hidden rounded-lg border border-bindex-border bg-white px-3 py-2 text-left transition hover:border-bindex-sky hover:bg-bindex-sky/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
            data-tour-id={index === 0 ? "synthesis-evidence-primary" : undefined}
          >
            <span className="mt-0.5 inline-flex h-7 w-7 items-center justify-center rounded-md bg-bindex-light text-bindex-action transition group-hover:bg-white">
              <BindexIcon name="document" className="h-4 w-4" />
            </span>
            <span className="min-w-0">
              <span className="block truncate text-xs font-black text-bindex-navy">{document.title}</span>
              <span className="mt-1 block truncate text-[11px] font-semibold text-bindex-grayText">
                {document.doc_id} · {document.domain_name ?? document.domain_id ?? "Sin dominio"} · {formatLifecycleForEvidence(document.lifecycle_status)}
              </span>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}

function formatLifecycleForEvidence(status?: string | null) {
  if (!status) {
    return "ciclo no informado";
  }
  return status.replaceAll("_", " ").toLowerCase();
}

function verifiedMetadataDocuments(response: SearchResponse, documentsByCitation: Map<string, DocumentResult>) {
  const citedDocIds = new Set((response.citations ?? []).map((citation) => citation.doc_id));
  const documents = [...documentsByCitation.values()];
  const uniqueDocuments = new Map<string, DocumentResult>();

  for (const document of documents) {
    if (document.is_redacted || document.access.decision === "BLOCKED") {
      continue;
    }
    if (citedDocIds.size > 0 && !citedDocIds.has(document.doc_id)) {
      continue;
    }
    uniqueDocuments.set(document.doc_id, document);
  }

  if (uniqueDocuments.size > 0) {
    return [...uniqueDocuments.values()];
  }

  return response.results.filter((document) => !document.is_redacted && document.access.decision !== "BLOCKED");
}

function buildVerifiedMetadataGroups(documents: DocumentResult[]): MetadataGroup[] {
  const groups: MetadataGroup[] = [
    metadataGroup("Dominio", documents.map((document) => document.domain_name ?? document.domain_id)),
    metadataGroup("Sensibilidad", documents.map((document) => document.sensitivity_level)),
    metadataGroup("Ciclo", documents.map((document) => document.lifecycle_status)),
    metadataGroup("Origen", documents.map((document) => document.source_system)),
    metadataGroup("Colección", documents.map((document) => document.collection_name ?? document.collection_id)),
    metadataGroup("Compliance", documents.map((document) => document.compliance_policy)),
    metadataGroup("Tipo", documents.map((document) => document.file_type)),
    metadataGroup(
      "Topics",
      documents.flatMap((document) => document.topics.map((topic) => topic.topic_name ?? topic.topic_id)),
    ),
    metadataGroup("Tags", documents.flatMap((document) => document.tags ?? [])),
  ];

  return groups.filter((group) => group.values.length > 0).slice(0, 8);
}

function metadataGroup(label: string, values: Array<string | null | undefined>): MetadataGroup {
  return {
    label,
    values: uniqueMetadataValues(values),
  };
}

function uniqueMetadataValues(values: Array<string | null | undefined>) {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const value of values) {
    const normalized = value?.trim();
    if (!normalized || seen.has(normalized.toLowerCase())) {
      continue;
    }
    seen.add(normalized.toLowerCase());
    result.push(normalized);
  }
  return result;
}

function getProcessingSynthesisStepLabel(stage?: string | null) {
  if (!stage) {
    return null;
  }
  if (stage === "synthesizing") {
    return "Síntesis";
  }
  if (stage === "evidence_ready") {
    return "Opiniones de usuarios";
  }
  return "Permisos";
}

function MarkdownMemo({
  markdown,
  documentsByCitation,
  isStreaming,
  onSelect,
}: {
  markdown: string;
  documentsByCitation: Map<string, DocumentResult>;
  isStreaming?: boolean;
  onSelect: (document: DocumentResult) => void;
}) {
  const lines = markdown.split("\n");
  const blocks = parseMemoBlocks(markdown);
  const activeLineIndex = isStreaming ? lastNonEmptyLineIndex(lines) : -1;
  const activeBlockIndex = isStreaming
    ? blocks.findIndex((block) => activeLineIndex >= block.startLine && activeLineIndex <= block.endLine)
    : -1;
  const informationDetailBlockIndexes = briefInformationDetailBlockIndexes(blocks);
  return (
    <div
      className={`bindex-memo-document mx-auto min-w-0 max-w-[88ch] space-y-3.5 text-[15.75px] leading-7 text-bindex-ink max-sm:text-base max-sm:leading-8 ${
        isStreaming ? "bindex-memo-streaming" : ""
      }`}
    >
      {blocks.map((block, blockIndex) => {
        const key =
          blockIndex === activeBlockIndex
            ? `${blockIndex}-${block.endLine}-${memoBlockContentLength(block)}`
            : String(blockIndex);
        if (block.type === "code") {
          return (
            <MemoCodeBlock
              key={key}
              language={block.language}
              code={block.code}
              isActive={blockIndex === activeBlockIndex}
            />
          );
        }
        if (block.type === "table") {
          return (
            <MemoTable
              key={key}
              headers={block.headers}
              rows={block.rows}
              documentsByCitation={documentsByCitation}
              isActive={blockIndex === activeBlockIndex}
              onSelect={onSelect}
            />
          );
        }
        const line = block.line;
        const isActiveLine = blockIndex === activeBlockIndex;
        if (!line.trim()) {
          return <div key={key} className="h-0.5" />;
        }
        if (line.startsWith("# ")) {
          return (
            <h3 key={key} className={memoLineClass(isActiveLine, "pt-1 text-[27px] font-black leading-tight text-bindex-navy max-sm:text-[24px]")}>
              <MemoInlineText text={line.replace(/^#\s+/, "")} documentsByCitation={documentsByCitation} onSelect={onSelect} />
            </h3>
          );
        }
        if (line.startsWith("## ")) {
          return (
            <h3 key={key} className={memoLineClass(isActiveLine, "pt-6 text-[22px] font-black leading-tight text-bindex-navy first:pt-0 max-sm:text-xl")}>
              <MemoInlineText text={line.replace(/^##\s+/, "")} documentsByCitation={documentsByCitation} onSelect={onSelect} />
            </h3>
          );
        }
        if (line.startsWith("### ")) {
          return (
            <h4
              key={key}
              className={memoLineClass(
                isActiveLine,
                "mt-8 border-t border-bindex-border/70 pt-7 text-[18px] font-black leading-7 text-bindex-navy first:mt-0 first:border-t-0 first:pt-0 max-sm:mt-6 max-sm:pt-5",
              )}
            >
              <MemoInlineText text={line.replace(/^###\s+/, "")} documentsByCitation={documentsByCitation} onSelect={onSelect} />
            </h4>
          );
        }
        if (/^\s*[-*]\s+/.test(line)) {
          const isInformationDetail = informationDetailBlockIndexes.has(blockIndex);
          const bulletClassName = isInformationDetail
            ? "mt-[0.78em] h-1.5 w-1.5 rounded-full border border-bindex-sky bg-white"
            : "mt-[0.72em] h-2 w-2 rounded-full bg-bindex-action";
          const rowClassName = isInformationDetail
            ? "ml-6 grid min-w-0 grid-cols-[14px_minmax(0,1fr)] gap-3 rounded-md border-l-2 border-bindex-sky/35 bg-bindex-sky/[0.035] py-1.5 pl-4 pr-3 text-[15px] leading-7 max-sm:ml-2 max-sm:pl-3"
            : "grid min-w-0 grid-cols-[18px_minmax(0,1fr)] gap-3 py-0.5";
          return (
            <div key={key} className={memoLineClass(isActiveLine, rowClassName)}>
              <span className={bulletClassName} aria-hidden="true" />
              <p className="min-w-0 break-words">
                <MemoInlineText
                  text={line.trim().replace(/^[-*]\s+/, "")}
                  documentsByCitation={documentsByCitation}
                  onSelect={onSelect}
                />
              </p>
            </div>
          );
        }
        if (/^\s*\d+\.\s+/.test(line)) {
          const numberLabel = line.trim().match(/^(\d+)\./)?.[1] ?? "";
          return (
            <div key={key} className={memoLineClass(isActiveLine, "grid min-w-0 grid-cols-[34px_minmax(0,1fr)] gap-3")}>
              <span className="mt-1 inline-flex h-7 w-7 items-center justify-center rounded-full bg-bindex-light text-sm font-black text-bindex-grayText">
                {numberLabel}
              </span>
              <p className="min-w-0 break-words">
                <MemoInlineText
                  text={line.trim().replace(/^\d+\.\s+/, "")}
                  documentsByCitation={documentsByCitation}
                  onSelect={onSelect}
                />
              </p>
            </div>
          );
        }
        return (
          <p key={key} className={memoLineClass(isActiveLine, "min-w-0 max-w-[82rem] break-words")}>
            <MemoInlineText text={line} documentsByCitation={documentsByCitation} onSelect={onSelect} />
          </p>
        );
      })}
    </div>
  );
}

function briefInformationDetailBlockIndexes(blocks: MemoBlock[]) {
  const indexes = new Set<number>();
  let insideInformation = false;

  blocks.forEach((block, index) => {
    if (block.type !== "line") {
      insideInformation = false;
      return;
    }

    const bulletText = memoBulletText(block.line);
    if (!bulletText) {
      if (block.line.trim()) {
        insideInformation = false;
      }
      return;
    }

    const field = briefFieldFromBulletText(bulletText);
    if (field === "information") {
      insideInformation = true;
      return;
    }
    if (field) {
      insideInformation = false;
      return;
    }
    if (insideInformation) {
      indexes.add(index);
    }
  });

  return indexes;
}

function memoBulletText(line: string) {
  return /^\s*[-*]\s+(.+)$/.exec(line)?.[1] ?? null;
}

function briefFieldFromBulletText(text: string) {
  const normalized = text
    .replace(/\*/g, "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase();

  if (/^(question|pregunta)\b/.test(normalized)) {
    return "question";
  }
  if (/^(background|contexto)\b/.test(normalized)) {
    return "background";
  }
  if (/^(relevance|relevancia)\b/.test(normalized)) {
    return "relevance";
  }
  if (/^(information|informacion)\b/.test(normalized)) {
    return "information";
  }
  if (/^(ending|cierre)\b/.test(normalized)) {
    return "ending";
  }
  if (/^(follow-up|follow up|siguiente paso)\b/.test(normalized)) {
    return "follow-up";
  }
  return null;
}

function memoBlockContentLength(block: MemoBlock) {
  if (block.type === "code") {
    return block.code.length;
  }
  if (block.type === "table") {
    return block.headers.join("|").length + block.rows.map((row) => row.join("|")).join("|").length;
  }
  return block.line.length;
}

type MemoBlock =
  | {
      endLine: number;
      line: string;
      startLine: number;
      type: "line";
    }
  | {
      code: string;
      endLine: number;
      language: string;
      startLine: number;
      type: "code";
    }
  | {
      endLine: number;
      headers: string[];
      rows: string[][];
      startLine: number;
      type: "table";
    };

function parseMemoBlocks(markdown: string): MemoBlock[] {
  const lines = markdown.split("\n");
  const blocks: MemoBlock[] = [];
  let codeStartLine: number | null = null;
  let codeLanguage = "";
  let codeLines: string[] = [];

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    const fenceMatch = /^```([A-Za-z0-9_-]+)?\s*$/.exec(line.trim());
    if (fenceMatch) {
      if (codeStartLine !== null) {
        blocks.push({
          code: codeLines.join("\n"),
          endLine: index,
          language: codeLanguage || "text",
          startLine: codeStartLine,
          type: "code",
        });
        codeStartLine = null;
        codeLanguage = "";
        codeLines = [];
        continue;
      }
      codeStartLine = index;
      codeLanguage = fenceMatch[1] ?? "text";
      codeLines = [];
      continue;
    }

    if (codeStartLine !== null) {
      codeLines.push(line);
      continue;
    }

    const nextLine = lines[index + 1];
    if (isMarkdownTableHeader(line, nextLine)) {
      const tableStartLine = index;
      const headers = splitMarkdownTableRow(line);
      const rows: string[][] = [];
      index += 2;
      while (index < lines.length && isMarkdownTableRow(lines[index])) {
        rows.push(normalizeMarkdownTableRow(splitMarkdownTableRow(lines[index]), headers.length));
        index += 1;
      }
      blocks.push({
        endLine: index - 1,
        headers,
        rows,
        startLine: tableStartLine,
        type: "table",
      });
      index -= 1;
      continue;
    }

    blocks.push({ endLine: index, line, startLine: index, type: "line" });
  }

  if (codeStartLine !== null) {
    blocks.push({
      code: codeLines.join("\n"),
      endLine: lines.length - 1,
      language: codeLanguage || "text",
      startLine: codeStartLine,
      type: "code",
    });
  }

  return blocks;
}

function isMarkdownTableHeader(line: string, nextLine?: string) {
  if (!isMarkdownTableRow(line) || !nextLine) {
    return false;
  }
  return isMarkdownTableSeparator(nextLine);
}

function isMarkdownTableRow(line: string) {
  const trimmed = line.trim();
  return trimmed.startsWith("|") && trimmed.endsWith("|") && trimmed.split("|").length >= 4;
}

function isMarkdownTableSeparator(line: string) {
  if (!isMarkdownTableRow(line)) {
    return false;
  }
  return splitMarkdownTableRow(line).every((cell) => /^:?-{3,}:?$/.test(cell.trim()));
}

function splitMarkdownTableRow(line: string) {
  const trimmed = line.trim();
  return trimmed
    .slice(1, -1)
    .split("|")
    .map((cell) => cell.trim());
}

function normalizeMarkdownTableRow(row: string[], size: number) {
  if (row.length === size) {
    return row;
  }
  if (row.length > size) {
    return [...row.slice(0, size - 1), row.slice(size - 1).join(" | ")];
  }
  return [...row, ...Array.from({ length: size - row.length }, () => "")];
}

function MemoTable({
  documentsByCitation,
  headers,
  isActive,
  onSelect,
  rows,
}: {
  documentsByCitation: Map<string, DocumentResult>;
  headers: string[];
  isActive: boolean;
  onSelect: (document: DocumentResult) => void;
  rows: string[][];
}) {
  return (
    <div className={memoLineClass(isActive, "my-7 max-w-full overflow-x-auto rounded-2xl border border-bindex-border bg-white shadow-sm bindex-memo-scrollbox")}>
      <table className="w-full min-w-[720px] border-collapse text-left text-[15px] leading-7 max-sm:min-w-[640px]">
        <thead className="bg-bindex-light/70 text-bindex-navy">
          <tr>
            {headers.map((header, index) => (
              <th key={`${header}-${index}`} scope="col" className="border-b border-bindex-border px-4 py-3 font-black">
                <MemoInlineText text={header} documentsByCitation={documentsByCitation} onSelect={onSelect} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex} className="align-top odd:bg-white even:bg-bindex-light/25">
              {headers.map((_, cellIndex) => (
                <td key={`${rowIndex}-${cellIndex}`} className="border-b border-bindex-border/70 px-4 py-3 text-bindex-ink">
                  <MemoInlineText text={row[cellIndex] ?? ""} documentsByCitation={documentsByCitation} onSelect={onSelect} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MemoCodeBlock({
  code,
  isActive,
  language,
}: {
  code: string;
  isActive: boolean;
  language: string;
}) {
  const normalizedLanguage = language.trim().toLowerCase() || "text";
  if (normalizedLanguage === "mermaid") {
    return <MemoMermaidDiagram code={code} isActive={isActive} />;
  }

  const label = normalizedLanguage === "mermaid" ? "Mermaid diagram" : normalizedLanguage;

  return (
    <figure className={memoLineClass(isActive, "my-7 max-w-full overflow-hidden rounded-2xl bg-[#f7f7f9] shadow-[inset_0_0_0_1px_rgba(18,18,18,0.05)]")}>
      <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-white px-5 py-3 text-sm font-semibold text-bindex-grayText">
        <span>{label}</span>
      </figcaption>
      <pre className="bindex-memo-scrollbox max-h-[520px] max-w-full overflow-auto px-5 py-5 text-[15px] leading-8 text-bindex-ink">
        <code className="block min-w-max whitespace-pre">{code}</code>
      </pre>
    </figure>
  );
}

function MemoMermaidDiagram({ code, isActive }: { code: string; isActive: boolean }) {
  const reactId = useId();
  const diagramId = `memo-mermaid-${reactId.replace(/[^A-Za-z0-9_-]/g, "")}`;
  const [renderedSvg, setRenderedSvg] = useState("");
  const [renderError, setRenderError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    const source = code.trim();

    if (!source) {
      setRenderedSvg("");
      setRenderError("Diagrama vacío.");
      return () => {
        isMounted = false;
      };
    }

    setRenderedSvg("");
    setRenderError(null);

    void import("mermaid")
      .then(({ default: mermaid }) => {
        mermaid.initialize({
          fontFamily: "Benton Sans, Sora, Inter, ui-sans-serif, system-ui, sans-serif",
          securityLevel: "strict",
          startOnLoad: false,
          theme: "base",
          themeVariables: {
            background: "#ffffff",
            fontFamily: "Benton Sans, Sora, Inter, ui-sans-serif, system-ui, sans-serif",
            lineColor: "#1464A5",
            mainBkg: "#F4FAFF",
            nodeBorder: "#1464A5",
            primaryBorderColor: "#1464A5",
            primaryColor: "#EAF6FF",
            primaryTextColor: "#072146",
            secondaryBorderColor: "#D3D3D3",
            secondaryColor: "#F7F7F8",
            tertiaryColor: "#ffffff",
          },
        });
        return mermaid.render(diagramId, source);
      })
      .then(({ svg }) => {
        if (isMounted) {
          setRenderedSvg(svg);
        }
      })
      .catch((error: unknown) => {
        if (isMounted) {
          setRenderError(error instanceof Error ? error.message : "No se pudo renderizar el diagrama.");
        }
      });

    return () => {
      isMounted = false;
    };
  }, [code, diagramId]);

  return (
    <figure className={memoLineClass(isActive, "my-7 max-w-full overflow-hidden rounded-2xl border border-bindex-border bg-white shadow-sm")}>
      <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-bindex-border bg-bindex-light/50 px-5 py-3 text-sm font-semibold text-bindex-grayText">
        <span className="font-black text-bindex-navy">Diagrama</span>
        <span className="text-xs">Renderizado desde Mermaid cuando el bloque es válido.</span>
      </figcaption>
      <div className="bindex-memo-scrollbox max-w-full overflow-auto bg-white px-5 py-5">
        {renderedSvg ? (
          <div
            className="bindex-mermaid-diagram min-w-[560px]"
            // Mermaid returns sanitized SVG under strict security mode.
            dangerouslySetInnerHTML={{ __html: renderedSvg }}
          />
        ) : (
          <div className="grid min-h-[180px] place-items-center rounded-lg border border-dashed border-bindex-border bg-bindex-light/40 px-4 py-8 text-center text-sm font-semibold text-bindex-grayText">
            {renderError ? "No se pudo renderizar el diagrama." : "Renderizando diagrama..."}
          </div>
        )}
      </div>
      {renderError ? (
        <details className="border-t border-bindex-border bg-[#f7f7f9] px-5 py-3 text-sm text-bindex-grayText">
          <summary className="cursor-pointer font-black text-bindex-navy">Ver fuente Mermaid</summary>
          <p className="mt-2 text-xs font-semibold leading-5">{renderError}</p>
          <pre className="bindex-memo-scrollbox mt-3 max-h-[360px] max-w-full overflow-auto rounded-lg bg-white p-4 text-xs leading-6 text-bindex-ink">
            <code className="block min-w-max whitespace-pre">{code}</code>
          </pre>
        </details>
      ) : null}
    </figure>
  );
}

function lastNonEmptyLineIndex(lines: string[]) {
  for (let index = lines.length - 1; index >= 0; index -= 1) {
    if (lines[index].trim()) {
      return index;
    }
  }
  return -1;
}

function memoLineClass(isActiveLine: boolean, className: string) {
  return isActiveLine ? `${className} bindex-memo-stream-line` : className;
}

function MemoInlineText({
  text,
  documentsByCitation,
  onSelect,
}: {
  text: string;
  documentsByCitation: Map<string, DocumentResult>;
  onSelect: (document: DocumentResult) => void;
}) {
  const parts = text.split(/(\[[A-Za-z0-9_\-:.]+\])/g);
  return (
    <>
      {parts.map((part, index) => {
        const match = /^\[([A-Za-z0-9_\-:.]+)\]$/.exec(part);
        if (!match) {
          return <FormattedMemoText key={`${part}-${index}`} text={part} />;
        }
        const citationId = match[1];
        const document = documentsByCitation.get(citationId);
        if (!document) {
          return (
            <span key={`${part}-${index}`} className="font-black text-bindex-grayText">
              {part}
            </span>
          );
        }
        const citationClassName = document.is_redacted
          ? "mx-0.5 inline-flex rounded border border-bindex-border bg-bindex-light px-1.5 py-0.5 text-xs font-black leading-4 text-bindex-grayText transition hover:border-bindex-sky hover:bg-bindex-sky/10 hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
          : "mx-0.5 inline-flex rounded border border-bindex-sky/50 bg-bindex-sky/10 px-1.5 py-0.5 text-xs font-black leading-4 text-bindex-core transition hover:border-bindex-core hover:bg-bindex-sky/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40";
        return (
          <button
            key={`${part}-${index}`}
            type="button"
            onClick={() => onSelect(document)}
            className={citationClassName}
            title={
              document.is_redacted
                ? `${document.title} · contenido no disponible por permisos`
                : document.title
            }
            aria-label={
              document.is_redacted
                ? `Abrir metadata segura de ${document.title} para solicitar permiso`
                : `Abrir ${document.title} en el inspector`
            }
          >
            {part}
          </button>
        );
      })}
    </>
  );
}

function FormattedMemoText({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return (
    <>
      {parts.map((part, index) => {
        const boldMatch = /^\*\*([^*]+)\*\*$/.exec(part);
        if (boldMatch) {
          return (
            <strong key={`${part}-${index}`} className="font-bold text-bindex-ink">
              {boldMatch[1]}
            </strong>
          );
        }
        return <span key={`${part}-${index}`}>{part}</span>;
      })}
    </>
  );
}

function DrilldownReturnBar({
  drilldownReturn,
  onReturn,
}: {
  drilldownReturn: { title: string; label: string; resultLimit?: number; totalCount?: number };
  onReturn?: () => void;
}) {
  const limitCopy =
    typeof drilldownReturn.resultLimit === "number" && typeof drilldownReturn.totalCount === "number"
      ? drilldownReturn.resultLimit < drilldownReturn.totalCount
        ? `mostrando hasta ${drilldownReturn.resultLimit} de ${drilldownReturn.totalCount}`
        : `${drilldownReturn.totalCount} documentos en la barra`
      : null;
  const metaCopy = [drilldownReturn.title, limitCopy].filter(Boolean).join(" · ");
  return (
    <div className="mx-5 mt-5 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-bindex-sky/30 bg-bindex-sky/10 px-4 py-3 max-sm:mx-3">
      <div className="min-w-0 text-sm">
        <span className="font-semibold text-bindex-grayText">Viendo documentos de </span>
        <span className="font-black text-bindex-navy">{drilldownReturn.label}</span>
        {metaCopy ? <span className="ml-2 text-xs font-semibold text-bindex-grayText">{metaCopy}</span> : null}
      </div>
      <button
        type="button"
        onClick={onReturn}
        className="inline-flex min-h-9 items-center justify-center rounded-md border border-bindex-sky bg-white px-3 text-xs font-black text-bindex-core transition hover:border-bindex-core hover:bg-bindex-light focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky max-sm:w-full"
      >
        Volver al desglose
      </button>
    </div>
  );
}

function getNoResultsCopy(response: SearchResponse) {
  const parameters = response.debug?.executed_query?.parameters;
  const textRelevance = asRecord(parameters?.text_relevance);
  const searchLevel2 = asRecord(parameters?.search_level2);
  const textReason = typeof textRelevance?.no_results_reason === "string" ? textRelevance.no_results_reason : null;
  const level2Reason = typeof searchLevel2?.result_reason === "string" ? searchLevel2.result_reason : null;
  const prompt = response.debug?.prompt?.trim();
  if (level2Reason === "semantic_relevance_below_threshold" || response.fallback_strategy === "level2_semantic_no_candidates") {
    return {
      title: "No hay documentos relevantes",
      description: prompt
        ? `No encontramos documentos con suficiente relevancia para "${prompt}". La consulta terminó correctamente y no se expuso contenido no relacionado.`
        : "No encontramos documentos con suficiente relevancia para esta consulta. La consulta terminó correctamente y no se expuso contenido no relacionado.",
      code: "semantic_relevance_below_threshold",
    };
  }
  if (textReason === "low_text_coverage") {
    return {
      title: "No hay cobertura textual suficiente",
      description:
        "No hubo documentos que cumplieran la cobertura textual mínima para el prompt actual. Ajusta términos o agrega filtros para acotar mejor.",
      code: "no_results_low_text_coverage",
    };
  }
  return {
    title: "No hay documentos visibles",
    description: "La consulta terminó correctamente, pero no hubo documentos visibles para esta persona con los filtros y permisos actuales.",
    code: "no_results",
  };
}

function asRecord(value: unknown): Record<string, unknown> {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  return {};
}

function resultSummary(response: SearchResponse, answerType: string, resultCount: number) {
  if (answerType === "aggregate" && response.aggregate) {
    const blockedCount = aggregateBlockedCount(response.aggregate.rows, response.blocked_by_policy_count);
    return `${response.aggregate.total_visible} visibles · ${blockedCount} requieren permiso`;
  }
  if (answerType === "recommendations" && response.recommendations) {
    return `${response.recommendations.recommendations.length} recomendaciones · ${response.recommendations.blocked_by_policy_count} bloqueadas por política`;
  }
  if (answerType === "guided_limit") {
    return "Capacidad guiada · sin consulta destructiva";
  }
  if (answerType === "synthesis") {
    const visibleEvidenceCount = synthesisVisibleEvidenceCount(response, resultCount);
    const blockedEvidenceCount = synthesisBlockedEvidenceCount(response);
    const citationCount = (response.citations?.length ?? 0) || visibleEvidenceCount;
    return `${visibleEvidenceCount} documentos usados · ${citationCount} citas · ${blockedEvidenceCount} omitidos`;
  }
  return `${resultCount} documentos · ${response.blocked_by_policy_count} bloqueados por política`;
}

function synthesisVisibleEvidenceCount(response: SearchResponse, fallback = 0) {
  return response.stream_status?.visible_evidence_count ?? response.results?.length ?? fallback;
}

function synthesisBlockedEvidenceCount(response: SearchResponse) {
  return response.stream_status?.blocked_evidence_count
    ?? response.blocked_evidence_count
    ?? response.blocked_by_policy_count
    ?? 0;
}

function synthesisReviewInsightCount(response: SearchResponse) {
  return response.stream_status?.review_insight_count ?? response.review_insights?.length ?? 0;
}

function aggregateBlockedCount(rows: SearchAggregateRow[], responseBlockedCount = 0) {
  const visibleRowsBlockedCount = rows.reduce((total, row) => total + (row.blocked_by_policy_count ?? 0), 0);
  return Math.max(responseBlockedCount, visibleRowsBlockedCount);
}

function AggregateAnswer({
  response,
  onRowSelect,
}: {
  response: SearchResponse;
  onRowSelect?: (row: SearchAggregateRow, groupBy?: string | null) => void;
}) {
  const aggregate = response.aggregate;
  if (!aggregate) {
    return null;
  }

  const maxValue = Math.max(1, ...aggregate.rows.map((row) => aggregateRowTotal(row)));
  const canDrillDown = Boolean(aggregate.group_by && onRowSelect);

  return (
    <div className="p-5" data-tour-id="aggregate-answer">
      <div className="rounded-lg border border-bindex-border bg-white p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-sm font-black text-bindex-navy">
              <BindexIcon name="graphics" className="h-4 w-4 text-bindex-action" />
              {aggregate.title}
            </div>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-bindex-grayText">{aggregate.summary}</p>
          </div>
          <div className="rounded-lg bg-bindex-light px-4 py-3 text-right">
            <div className="text-2xl font-black text-bindex-navy">{aggregate.total_visible}</div>
            <div className="text-[11px] font-bold uppercase tracking-normal text-bindex-grayText">Visibles</div>
          </div>
        </div>

        <div className="mt-5 space-y-3">
          {aggregate.rows.map((row) => {
            const total = aggregateRowTotal(row);
            const visibleShare = total > 0 ? (row.value / total) * 100 : 0;
            const blockedShare = total > 0 ? ((row.blocked_by_policy_count ?? 0) / total) * 100 : 0;
            const scaledWidth = Math.max(6, (total / maxValue) * 100);
            return (
              <button
                key={`${row.key ?? row.label}-${row.value}-${row.blocked_by_policy_count ?? 0}`}
                type="button"
                disabled={!canDrillDown}
                onClick={() => onRowSelect?.(row, aggregate.group_by)}
                className={`grid w-full gap-2 rounded-md p-2 text-left transition ${
                  canDrillDown
                    ? "hover:bg-bindex-light/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
                    : "cursor-default"
                }`}
                title={canDrillDown ? `Ver documentos de ${row.label}` : undefined}
              >
                <div className="flex items-center justify-between gap-3 text-xs">
                  <span className="min-w-0 truncate font-bold text-[#333333]">{row.label}</span>
                  <span className="shrink-0 font-extrabold text-[#333333]">
                    {row.value} visibles
                    {(row.blocked_by_policy_count ?? 0) > 0 ? (
                      <span className="font-extrabold text-[#C95B61]">
                        {" "}
                        · {row.blocked_by_policy_count} bloqueados
                      </span>
                    ) : null}
                  </span>
                </div>
                <div className="h-4 overflow-hidden rounded-full bg-bindex-light shadow-inner">
                  <div
                    className="flex h-full overflow-hidden rounded-full"
                    style={{ width: `${scaledWidth}%` }}
                  >
                    {row.value > 0 ? (
                      <div
                        className="h-full bg-bindex-action/70"
                        style={{ width: `${blockedShare > 0 ? visibleShare : 100}%` }}
                        aria-label={`${row.value} documentos visibles`}
                      />
                    ) : null}
                    {(row.blocked_by_policy_count ?? 0) > 0 ? (
                      <div
                        className="h-full bg-[#E88B91]"
                        style={{ width: `${visibleShare > 0 ? blockedShare : 100}%` }}
                        aria-label={`${row.blocked_by_policy_count} documentos bloqueados`}
                      />
                    ) : null}
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3 text-[11px] font-bold text-bindex-grayText">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-bindex-action/70" aria-hidden="true" />
            Visible para ti
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-[#E88B91]" aria-hidden="true" />
            Requiere permiso
          </span>
          {canDrillDown ? <span>Haz click en una barra para ver documentos.</span> : null}
        </div>

        {aggregateBlockedCount(aggregate.rows, response.blocked_by_policy_count) > 0 ? (
          <div className="mt-5 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800">
            {aggregateBlockedCount(aggregate.rows, response.blocked_by_policy_count)} documentos adicionales requieren permiso según política.
          </div>
        ) : null}
      </div>
    </div>
  );
}

function aggregateRowTotal(row: SearchAggregateRow) {
  return row.value + (row.blocked_by_policy_count ?? 0);
}

function RecommendationAnswer({
  response,
  onSelect,
}: {
  response: SearchResponse;
  onSelect: (document: DocumentResult) => void;
}) {
  const recommendations = response.recommendations;
  if (!recommendations) {
    return null;
  }

  if (recommendations.recommendations.length === 0) {
    return (
      <div className="m-5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
        <div className="flex items-center gap-2 font-bold">
          <BindexIcon name="warning" className="h-4 w-4" />
          No hay recomendaciones visibles
        </div>
        <p className="mt-2">El recommender no encontró documentos cercanos visibles para esta persona y contexto.</p>
      </div>
    );
  }

  return (
    <div className="space-y-3 p-4" data-tour-id="recommendation-answer">
      {recommendations.recommendations.map((recommendation) => (
        <RecommendationAnswerCard
          key={recommendation.document.doc_id}
          recommendation={recommendation}
          onSelect={onSelect}
        />
      ))}
    </div>
  );
}

function RecommendationAnswerCard({
  recommendation,
  onSelect,
}: {
  recommendation: GraphRecommendation;
  onSelect: (document: DocumentResult) => void;
}) {
  const document = recommendation.document;
  const className =
    "block w-full rounded-lg border border-bindex-border bg-white p-4 text-left transition hover:border-bindex-sky hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/50";
  const content = (
    <>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <BindexIcon name="graphics" className="h-4 w-4 text-bindex-action" />
            <h3 className="truncate text-sm font-black text-bindex-ink">{document.title}</h3>
          </div>
          <p className="mt-2 line-clamp-2 text-sm leading-6 text-bindex-grayText">
            {document.abstract ?? "Sin resumen disponible para este documento."}
          </p>
          <DocumentDateMeta document={document} />
        </div>
        <div className="shrink-0 text-right">
          <div className="text-lg font-black text-bindex-navy">{recommendation.recommender_score.toFixed(3)}</div>
          <div className="text-[10px] font-bold uppercase text-bindex-grayText">Score</div>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <StatusPill tone="aqua">{recommendation.recommendation_type}</StatusPill>
        <StatusPill tone="blue">{recommendation.shared_topic_count} tópicos compartidos</StatusPill>
        <StatusPill tone="neutral">{document.domain_name ?? "Sin dominio"}</StatusPill>
      </div>
      <TopicList label="Comparte" topics={recommendation.shared_topics} />
      <TopicList label="Aporta" topics={recommendation.differentiator_topics} highlight />
      {document.url ? (
        <div className="mt-3 flex items-center justify-end gap-1.5 text-xs font-black text-bindex-action">
          Abrir documento
          <ExternalLink className="h-3.5 w-3.5" />
        </div>
      ) : null}
    </>
  );

  if (document.url) {
    return (
      <a href={document.url} target="_blank" rel="noreferrer" onClick={() => onSelect(document)} className={className}>
        {content}
      </a>
    );
  }

  return (
    <button type="button" onClick={() => onSelect(document)} className={className}>
      {content}
    </button>
  );
}

function GuidedLimitAnswer({ response }: { response: SearchResponse }) {
  const guidance = response.guidance;
  if (!guidance) {
    return null;
  }
  const title = formatDiscoveryModeCopy(guidance.title);
  const message = formatDiscoveryModeCopy(guidance.message);

  return (
    <div className="p-5">
      <div className="rounded-lg border border-bindex-core/20 bg-bindex-core/5 p-5 text-bindex-core">
        <div className="flex items-center gap-2 text-sm font-black">
          <BindexIcon name="lock" className="h-4 w-4" />
          {title}
        </div>
        <p className="mt-2 text-sm leading-6">{message}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          {guidance.suggested_prompts.map((prompt) => (
            <span
              key={prompt}
              className="rounded-md border border-bindex-core/20 bg-white px-2.5 py-1.5 text-xs font-bold text-bindex-core"
            >
              {prompt}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function TopicList({
  label,
  topics,
  highlight = false,
}: {
  label: string;
  topics: Array<{ topic_id: string; topic_name?: string | null }>;
  highlight?: boolean;
}) {
  if (topics.length === 0) {
    return null;
  }

  return (
    <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
      <span className="mr-1 font-black uppercase text-bindex-grayText">{label}</span>
      {topics.slice(0, 5).map((topic) => (
        <span
          key={topic.topic_id}
          className={`rounded-md border px-2 py-1 font-bold ${
            highlight
              ? "border-bindex-aqua bg-bindex-aqua/10 text-bindex-core"
              : "border-bindex-border bg-bindex-light text-bindex-grayText"
          }`}
        >
          {topic.topic_name ?? topic.topic_id}
        </span>
      ))}
    </div>
  );
}

function getSearchErrorCopy(error: ApiClientError, submittedPrompt: string) {
  if (error.detail === "invalid_intent") {
    const backendDetail = getStructuredErrorDetail(error);
    if (backendDetail?.reason === "security_guardrail_triggered") {
      return {
        title: "Guardrail activado",
        description:
          formatDiscoveryModeCopy(backendDetail.message) ??
          "Bindex bloqueó una petición fuera de la superficie segura de consulta y registró una alerta mínima para revisión.",
        code: backendDetail.code,
        reason: backendDetail.reason,
        httpStatus: error.status,
        className: "border-amber-200 bg-amber-50 text-amber-800",
      };
    }

    if (isDirectDocumentLookupPrompt(submittedPrompt)) {
      return {
        title: "Límite reconocido",
        description:
          "El command referencia un ID directo de documento. Instant mode está enfocado en descubrimiento controlado de metadata, por eso este flujo no se enruta como resultado documental.",
        code: "invalid_intent",
        httpStatus: error.status,
        className: "border-bindex-core/30 bg-bindex-core/5 text-bindex-core",
      };
    }

    return {
      title: "Consulta fuera de alcance seguro",
      description:
        formatDiscoveryModeCopy(backendDetail?.message) ??
        "Bindex no ejecutó la petición porque no corresponde a una consulta segura de metadata en Instant mode. Intenta con dominio, topic, colección o sensibilidad.",
      code: "invalid_intent",
      reason: backendDetail?.reason,
      httpStatus: error.status,
      className: "border-amber-200 bg-amber-50 text-amber-800",
    };
  }

  if (error.status === 0) {
    return {
      title: "No hay conexión con la API",
      description: "Revisa que el backend local esté activo y que la URL base sea correcta.",
      code: error.detail,
      httpStatus: 0,
      className: "border-red-200 bg-red-50 text-red-800",
    };
  }

  return {
    title: `Error ${error.status}`,
    description: String(error.detail),
    code: error.detail,
    httpStatus: error.status,
    className: "border-red-200 bg-red-50 text-red-800",
  };
}

function isDirectDocumentLookupPrompt(prompt: string) {
  return /\bDOC\d+\b/i.test(prompt);
}

function formatDiscoveryModeCopy(value?: string | null) {
  if (!value) {
    return value;
  }
  return value
    .replace(/\bSearch Level 1\b/g, "Instant mode")
    .replace(/\bSearch Level 2\b/g, "Hybrid mode")
    .replace(/\bSearch Level 3\b/g, "Generative mode")
    .replace(/\bLevel 1\b/g, "Instant")
    .replace(/\bLevel 2\b/g, "Hybrid")
    .replace(/\bLevel 3\b/g, "Generative");
}

function getStructuredErrorDetail(error: ApiClientError) {
  const payload = asRecord(error.body);
  const detail = asRecord(payload.detail);
  const code = typeof detail.code === "string" ? detail.code : error.detail;
  const reason = typeof detail.reason === "string" ? detail.reason : null;
  const message = typeof detail.message === "string" ? detail.message : null;
  const alertType = typeof detail.alert_type === "string" ? detail.alert_type : null;
  const severity = typeof detail.severity === "string" ? detail.severity : null;
  if (!reason && !message && !alertType && !severity) {
    return null;
  }
  return {
    code,
    reason,
    message,
    alertType,
    severity,
  };
}

function getSynthesisModeLabel(response: SearchResponse) {
  const option = synthesisModeOptions.find((item) => item.id === normalizeSynthesisModeId(response.synthesis_mode));
  return option?.label ?? "Generative";
}

function normalizeSynthesisModeId(mode?: string | null) {
  if (mode === "book_recommender") {
    return "document_recommender";
  }
  if (mode === "graphrag_recommendation") {
    return "brief_discovery";
  }
  return mode;
}

function DocumentDateMeta({ document }: { document: DocumentResult }) {
  return (
    <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] font-semibold text-bindex-grayText">
      <span className="inline-flex items-center gap-1.5">
        <span className="h-1.5 w-1.5 rounded-full bg-bindex-border" />
        <span className="uppercase text-bindex-grayText/80">Creado</span>
        <span className="text-bindex-ink/80">{formatDocumentDate(document.created_at)}</span>
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="h-1.5 w-1.5 rounded-full bg-bindex-sky/50" />
        <span className="uppercase text-bindex-grayText/80">Actualizado</span>
        <span className="text-bindex-ink/80">{formatDocumentDate(document.last_modified_at)}</span>
      </span>
    </div>
  );
}

function EmptyResults() {
  return (
    <div className="flex min-h-[420px] flex-col items-center justify-center px-8 text-center">
      <div className="flex h-14 w-14 items-center justify-center rounded-lg bg-bindex-sky/10 text-bindex-core">
        <BindexIcon name="privacy-and-data" className="h-7 w-7" />
      </div>
      <h3 className="mt-4 text-lg font-black text-bindex-navy">Bindex listo para descubrir</h3>
      <p className="mt-2 max-w-md text-sm leading-6 text-bindex-grayText">
        Explora conocimiento con lenguaje natural: documentos, dominios, sensibilidad y decisiones de acceso.
      </p>
    </div>
  );
}

function ResultSkeleton() {
  return (
    <div className="grid min-w-0 max-w-full gap-6 overflow-hidden rounded-b-lg bg-white p-5 max-sm:gap-4 max-sm:p-3">
      {[0, 1, 2].map((item) => (
        <div key={item} className="bindex-search-processing-card min-w-0 max-w-full overflow-hidden rounded-lg border border-bindex-border bg-white p-4">
          <div className="flex items-center gap-3">
            <div className="h-8 w-8 animate-pulse rounded-lg bg-bindex-border" />
            <div className="h-4 w-2/5 animate-pulse rounded bg-bindex-border" />
          </div>
          <div className="mt-4 h-3 w-full animate-pulse rounded bg-bindex-light" />
          <div className="mt-2 h-3 w-4/5 animate-pulse rounded bg-bindex-light" />
          <div className="mt-4 flex max-w-full flex-wrap gap-2">
            <div className="h-6 w-24 max-w-[45%] animate-pulse rounded-md bg-bindex-light" />
            <div className="h-6 w-28 max-w-[48%] animate-pulse rounded-md bg-bindex-light" />
            <div className="h-6 w-36 max-w-full animate-pulse rounded-md bg-bindex-light" />
          </div>
        </div>
      ))}
    </div>
  );
}
