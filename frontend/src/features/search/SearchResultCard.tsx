import { useState } from "react";

import { formatDocumentDate } from "../../domain/documents";
import type { DocumentResult } from "../../shared/api/types";
import { BindexIcon } from "../../shared/ui/BindexIcon";
import { SourceSystemBadge } from "../../shared/ui/SourceSystemBadge";
import { StatusPill } from "../../shared/ui/StatusPill";

type SearchResultCardProps = {
  document: DocumentResult;
  index: number;
  isSelected: boolean;
  isSearching: boolean;
  intentTopicIds: string[];
  onSelect: (document: DocumentResult) => void;
  onRequestAccess: (document: DocumentResult) => void;
};

export function SearchResultCard({
  document,
  index,
  isSelected,
  isSearching,
  intentTopicIds,
  onSelect,
  onRequestAccess,
}: SearchResultCardProps) {
  const isRedacted = isRedactedDocument(document);
  const resultCardClassName = [
    "bindex-result-card",
    isRedacted ? "bindex-result-card--blocked" : "",
    isSelected ? "bindex-result-card--selected" : "",
    isRedacted && isSelected ? "bindex-result-card--blocked-selected" : "",
  ]
    .filter(Boolean)
    .join(" ");
  const className = `relative isolate block min-w-0 w-full rounded-lg border p-4 text-left transition ${resultCardClassName} ${
    isRedacted
      ? isSelected
        ? "border-red-300 bg-white"
        : "border-red-200 bg-white"
      : isSelected
        ? "border-bindex-sky bg-white"
        : "border-bindex-border bg-white hover:border-bindex-sky"
  } ${isSearching ? "bindex-search-processing-card" : ""}`;
  const content = (
    <>
      <div className="flex min-w-0 items-start justify-between gap-4 max-sm:flex-col">
        <div className="min-w-0 max-w-full">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex h-8 w-8 items-center justify-center rounded-lg ${
                isRedacted ? "bg-red-100 text-red-700" : "bg-bindex-sky/10 text-bindex-core"
              }`}
            >
              <BindexIcon name={isRedacted ? "lock" : "document"} className="h-4 w-4" />
            </span>
            <h3 className="min-w-0 max-w-full text-[15px] font-bold leading-5 text-bindex-ink [overflow-wrap:anywhere]">
              {document.title}
            </h3>
          </div>
          {isRedacted ? (
            <>
              <p className="mt-2 text-sm font-semibold leading-6 text-red-800">
                Contenido protegido. Se muestran solo señales de descubrimiento autorizadas.
              </p>
              <DocumentDateMeta document={document} />
            </>
          ) : (
            <>
              <p className="mt-2 line-clamp-2 text-sm leading-6 text-bindex-grayText">
                {document.abstract ?? "Sin resumen disponible para este documento."}
              </p>
              <DocumentDateMeta document={document} />
            </>
          )}
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <SourceSystemBadge sourceSystem={document.source_system} />
        {document.file_type ? <StatusPill tone="aqua">{document.file_type}</StatusPill> : null}
        {responsibleArea(document) ? (
          <StatusPill tone="neutral" className="border-slate-200 bg-slate-50 text-slate-700">
            Área: {responsibleArea(document)}
          </StatusPill>
        ) : null}
        <StatusPill tone="blue" className="border-bindex-sky/45 bg-bindex-sky/10 text-bindex-core">
          {formatFieldPill("Domain", document.domain_name ?? document.domain_id, "Sin dominio")}
        </StatusPill>
        {document.collection_name || document.collection_id ? (
          <StatusPill tone="neutral" className="border-violet-200/70 bg-violet-50/50 text-violet-900/70">
            {formatFieldPill("Collection", document.collection_name ?? document.collection_id, "Sin colección")}
          </StatusPill>
        ) : null}
        <StatusPill tone="aqua" className="border-cyan-200/80 bg-cyan-50/60 text-cyan-900/75">
          {formatFieldPill("Sensitivity", document.sensitivity_level, "Sin sensibilidad")}
        </StatusPill>
        {document.lifecycle_status ? (
          <StatusPill tone="neutral" className="border-amber-200/80 bg-amber-50/70 text-amber-800">
            {formatFieldPill("Lifecycle", document.lifecycle_status)}
          </StatusPill>
        ) : null}
        {isRedacted ? <StatusPill tone="red">{accessLevelLabel(document)}</StatusPill> : null}
        {isRedacted && document.version ? <StatusPill tone="neutral">Versión {formatDocumentVersion(document.version)}</StatusPill> : null}
        {isRedacted && document.compliance_policy ? (
          <StatusPill tone="neutral">{document.compliance_policy}</StatusPill>
        ) : null}
        <TopicPills document={document} intentTopicIds={intentTopicIds} />
        <TagPills tags={document.tags ?? []} />
        <RetrievalRoutePills sources={document.retrieval_sources ?? []} />
        {isRedacted ? (
          <button
            type="button"
            onClick={(event) => {
              event.stopPropagation();
              onSelect(document);
              onRequestAccess(document);
            }}
            className="ml-auto inline-flex min-h-8 items-center gap-2 rounded-md border border-red-200 bg-white px-3 text-xs font-black text-red-700 transition hover:border-red-300 hover:bg-red-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-300"
            title="Solicitar permiso"
            data-tour-id={index === 0 ? "request-access-button" : undefined}
          >
            <BindexIcon name="automatic-access" className="h-3.5 w-3.5" />
            Solicitar permiso
          </button>
        ) : null}
      </div>
    </>
  );

  return (
    <article
      data-tour-id={index === 0 ? "search-result-primary" : undefined}
      role="button"
      tabIndex={0}
      onClick={() => onSelect(document)}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelect(document);
        }
      }}
      className={`${className} cursor-pointer ${isRedacted ? "hover:border-red-300 hover:bg-red-50/40" : ""}`}
    >
      {content}
    </article>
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

function formatFieldPill(label: string, value?: string | null, fallback = "n/a") {
  const displayValue = value?.trim() || fallback;
  return displayValue.toLowerCase().startsWith(`${label.toLowerCase()}:`) ? displayValue : `${label}: ${displayValue}`;
}

function RetrievalRoutePills({ sources }: { sources: string[] }) {
  const labels = retrievalRouteLabels(sources);
  if (labels.length === 0) {
    return null;
  }
  return (
    <>
      {labels.map((label, index) => (
        <StatusPill
          key={`${label}-${index}`}
          tone="neutral"
          className="border-fuchsia-200/60 bg-fuchsia-50/35 text-fuchsia-900/65"
        >
          {label}
        </StatusPill>
      ))}
    </>
  );
}

function retrievalRouteLabels(sources: string[]) {
  const normalizedSources = sources.map((source) => source.trim().toLowerCase()).filter(Boolean);
  const hasSemantic = normalizedSources.includes("semantic");
  const hasGraph = normalizedSources.includes("graph");

  if (hasSemantic && hasGraph) {
    return ["Retrieval: Hybrid (graph + embeddings)"];
  }
  return normalizedSources.map((source) => retrievalRouteLabel(source));
}

function retrievalRouteLabel(source: string) {
  if (source === "semantic") {
    return "Retrieval: Embeddings only";
  }
  if (source === "graph") {
    return "Retrieval: Graph only";
  }
  return source
    .split(/[_\s-]+/)
    .filter(Boolean)
    .map((part) => `${part.slice(0, 1).toUpperCase()}${part.slice(1)}`)
    .join(" ");
}

function TopicPills({
  document,
  intentTopicIds,
}: {
  document: DocumentResult;
  intentTopicIds: string[];
}) {
  const [isExpanded, setIsExpanded] = useState(false);
  const intentTopicIdSet = new Set(intentTopicIds);
  const orderedTopics = [...document.topics].sort((left, right) => {
    const leftIsIntentMatch = intentTopicIdSet.has(left.topic_id);
    const rightIsIntentMatch = intentTopicIdSet.has(right.topic_id);
    if (leftIsIntentMatch === rightIsIntentMatch) {
      return 0;
    }
    return leftIsIntentMatch ? -1 : 1;
  });
  const visibleTopics = isExpanded ? orderedTopics : orderedTopics.slice(0, 4);
  const remainingTopics = orderedTopics.length - visibleTopics.length;

  if (visibleTopics.length === 0) {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-semibold text-bindex-grayText">
        <BindexIcon name="hashtag" className="h-3.5 w-3.5" />
        Sin tópicos
      </span>
    );
  }

  return (
    <>
      {visibleTopics.map((topic) => {
        const isIntentMatch = intentTopicIdSet.has(topic.topic_id);
        return (
          <span
            key={topic.topic_id}
            className="inline-flex h-6 max-w-[180px] items-center gap-1 rounded-md border border-sky-200/70 bg-sky-50/45 px-2 text-[11px] text-sky-950/75"
            title={topic.topic_name ?? topic.topic_id}
          >
            <BindexIcon name="hashtag" className="h-3 w-3 shrink-0 text-sky-700/65" />
            <span className={`truncate ${isIntentMatch ? "font-black" : "font-semibold"}`}>
              {topic.topic_name ?? topic.topic_id}
            </span>
          </span>
        );
      })}
      {remainingTopics > 0 ? (
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            setIsExpanded(true);
          }}
          className="inline-flex h-6 items-center rounded-md border border-bindex-border bg-white px-2 text-[11px] font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky"
          aria-expanded={isExpanded}
          aria-label={`Mostrar ${remainingTopics} topics adicionales`}
        >
          +{remainingTopics} topics
        </button>
      ) : isExpanded && orderedTopics.length > 4 ? (
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            setIsExpanded(false);
          }}
          className="inline-flex h-6 items-center rounded-md border border-bindex-border bg-white px-2 text-[11px] font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky"
          aria-expanded={isExpanded}
          aria-label="Ocultar topics adicionales"
        >
          Ver menos topics
        </button>
      ) : null}
    </>
  );
}

function TagPills({ tags }: { tags: string[] }) {
  const [isExpanded, setIsExpanded] = useState(false);
  const orderedTags = [...tags]
    .map((tag) => tag.trim())
    .filter(Boolean)
    .sort((left, right) => left.localeCompare(right, "es", { sensitivity: "base" }));

  if (orderedTags.length === 0) {
    return null;
  }

  if (!isExpanded) {
    return (
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation();
          setIsExpanded(true);
        }}
        className="inline-flex h-6 items-center rounded-md border border-bindex-border bg-white px-2 text-[11px] font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky"
        aria-expanded={isExpanded}
        aria-label={`Mostrar ${orderedTags.length} tags`}
      >
        +{orderedTags.length} tags
      </button>
    );
  }

  return (
    <>
      {orderedTags.map((tag, index) => (
        <span
          key={`${tag}-${index}`}
          className="inline-flex h-6 max-w-[180px] items-center gap-1 rounded-md border border-emerald-200/70 bg-emerald-50/45 px-2 text-[11px] font-semibold text-emerald-900/75"
          title={tag}
        >
          <BindexIcon name="hashtag" className="h-3 w-3 shrink-0 text-emerald-700/65" />
          <span className="truncate">{tag}</span>
        </span>
      ))}
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation();
          setIsExpanded(false);
        }}
        className="inline-flex h-6 items-center rounded-md border border-bindex-border bg-white px-2 text-[11px] font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bindex-sky"
        aria-expanded={isExpanded}
        aria-label="Ocultar tags"
      >
        Ver menos tags
      </button>
    </>
  );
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
