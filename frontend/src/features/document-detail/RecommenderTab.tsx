import type { ApiClientError } from "../../shared/api/client";
import type { DocumentResult, GraphRecommendation, GraphRecommendationResponse } from "../../shared/api/types";
import { formatDocumentDate } from "../../domain/documents";
import { BindexIcon } from "../../shared/ui/BindexIcon";
import { CircleHelp, ExternalLink } from "lucide-react";

type RecommenderTabProps = {
  searchResults: DocumentResult[];
  recommendations?: GraphRecommendationResponse;
  selectedDocId?: string | null;
  isLoading: boolean;
  error?: ApiClientError | null;
  onGenerate: () => void;
  onSelectDocument: (document: DocumentResult) => void;
};

export function RecommenderTab({
  searchResults,
  recommendations,
  selectedDocId,
  isLoading,
  error,
  onGenerate,
  onSelectDocument,
}: RecommenderTabProps) {
  const canRecommend = searchResults.length > 0;
  const recommendationCount = recommendations?.recommendations.length ?? 0;
  const seedCount = Math.min(searchResults.length, 3);

  return (
    <div className="space-y-4">
      <section className="rounded-lg border border-bindex-border bg-white p-4" data-tour-id="recommender-panel">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-sm font-black text-bindex-navy">
              <BindexIcon name="graphics" className="h-4 w-4 text-bindex-action" />
              Recommender
            </div>
            <p className="mt-1.5 text-[13px] leading-5 text-bindex-grayText">
              No usa embeddings semánticos: parte de resultados visibles y encuentra vecinos por topics, grafo y permisos ABAC.
            </p>
            {canRecommend ? (
              <p className="mt-2 text-[11px] font-bold text-bindex-grayText">
                {seedCount} semillas autorizadas · excluye {searchResults.length} ya vistos
              </p>
            ) : null}
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            <MethodHint />
            <span className="whitespace-nowrap rounded-md border border-bindex-sky/40 bg-bindex-sky/10 px-2 py-1 text-[11px] font-black text-bindex-core">
              L1
            </span>
          </div>
        </div>

        <button
          type="button"
          disabled={!canRecommend || isLoading}
          onClick={onGenerate}
          data-tour-id="recommender-generate"
          className="mt-4 inline-flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-bindex-core px-4 text-sm font-black text-white transition hover:bg-bindex-navy disabled:cursor-not-allowed disabled:bg-bindex-light disabled:text-bindex-grayText"
        >
          <BindexIcon name="graphics" className="h-4 w-4" />
          {isLoading ? "Generando..." : "Generar recomendaciones"}
        </button>

        {!canRecommend ? (
          <p className="mt-3 text-xs font-semibold text-bindex-grayText">
            Ejecuta una búsqueda para usar sus resultados como contexto de recomendación.
          </p>
        ) : null}
      </section>

      {error ? <RecommendationError error={error} /> : null}
      {isLoading ? <RecommendationSkeleton /> : null}

      {!isLoading && !error && recommendations ? (
        <div className="space-y-3" data-tour-id="recommender-cards">
          <div className="flex items-center justify-between gap-3 px-0.5 text-xs font-black text-bindex-grayText">
            <span>{recommendationCount} recomendaciones</span>
            {recommendations.blocked_by_policy_count > 0 ? (
              <span className="text-bindex-muted">
                {recommendations.blocked_by_policy_count} bloqueadas por política
              </span>
            ) : null}
          </div>
          {recommendations.recommendations.length === 0 ? (
            <div className="rounded-lg border border-dashed border-bindex-border bg-white p-6 text-center">
              <div className="text-sm font-black text-bindex-navy">Sin recomendaciones nuevas</div>
              <p className="mt-2 text-sm text-bindex-grayText">
                El grafo no encontró documentos cercanos fuera de los resultados actuales y visibles para esta persona.
              </p>
            </div>
          ) : (
            recommendations.recommendations.map((recommendation) => (
              <RecommendationCard
                key={recommendation.document.doc_id}
                recommendation={recommendation}
                isSelected={selectedDocId === recommendation.document.doc_id}
                onSelectDocument={onSelectDocument}
              />
            ))
          )}
        </div>
      ) : null}
    </div>
  );
}

function MethodHint() {
  const explanation =
    "Método determinístico: compara topics compartidos, detecta temas nuevos, excluye resultados actuales y filtra candidatos por ABAC. No usa snippets, paths ni contenido bloqueado.";

  return (
    <span className="group relative inline-flex">
      <button
        type="button"
        className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-bindex-border bg-white text-bindex-grayText transition hover:border-bindex-sky hover:bg-bindex-sky/10 hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
        aria-label={explanation}
      >
        <CircleHelp className="h-3.5 w-3.5" />
      </button>
      <span className="pointer-events-none absolute right-0 top-8 z-30 hidden w-64 rounded-lg border border-bindex-border bg-white p-3 text-left text-[11px] font-semibold leading-5 text-bindex-ink shadow-panel group-hover:block group-focus-within:block">
        {explanation}
      </span>
    </span>
  );
}

function RecommendationCard({
  recommendation,
  isSelected,
  onSelectDocument,
}: {
  recommendation: GraphRecommendation;
  isSelected: boolean;
  onSelectDocument: (document: DocumentResult) => void;
}) {
  const document = recommendation.document;
  const isContextExpanded = recommendation.recommendation_type === "Contexto ampliado";
  const cardClassName = `relative block w-full rounded-lg border bg-white p-4 text-left transition hover:border-bindex-sky hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/50 ${
    isSelected
      ? "border-bindex-sky shadow-sm before:absolute before:inset-y-3 before:left-0 before:w-1 before:rounded-r-full before:bg-bindex-sky before:content-['']"
      : "border-bindex-border"
  }`;
  const cardContent = (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex min-w-0 items-center gap-2">
            <BindexIcon name="document" className="h-4 w-4 text-bindex-action" />
            <h3 className="truncate text-sm font-black leading-5 text-bindex-ink">{document.title}</h3>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] font-bold text-bindex-grayText">
            <span
              className={`rounded-md border px-2 py-1 leading-none ${
                isContextExpanded
                  ? "border-bindex-aqua/50 bg-bindex-aqua/10 text-bindex-core"
                  : "border-bindex-sky/40 bg-bindex-sky/10 text-bindex-core"
              }`}
            >
              {recommendation.recommendation_type}
            </span>
            {document.domain_name ? <span>{document.domain_name}</span> : null}
            {document.collection_name ? <span>{document.collection_name}</span> : null}
          </div>
        </div>
        <div className="shrink-0 text-right">
          <div className="text-[15px] font-black leading-5 text-bindex-navy">
            {recommendation.recommender_score.toFixed(3)}
          </div>
          <div className="text-[9px] font-bold uppercase tracking-normal text-bindex-grayText">score</div>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2 rounded-md border border-bindex-border bg-bindex-light px-3 py-2 text-[11px] font-bold text-bindex-grayText">
        <Metric label="Solape" value={recommendation.jaccard_score.toFixed(3)} />
        <Metric label="Afinidad" value={recommendation.cosine_score.toFixed(3)} />
        <Metric label="Topics" value={String(recommendation.shared_topic_count)} />
        <Metric label="Actualizado" value={formatDocumentDate(document.last_modified_at)} />
      </div>

      <div className="mt-4 space-y-4">
        <TopicPillGroup label="Comparte" topics={recommendation.shared_topics} />
        <TopicPillGroup label="Aporta" topics={recommendation.differentiator_topics} highlight />
      </div>

      {document.url ? (
        <div className="mt-4 flex items-center justify-end gap-1.5 text-[11px] font-black text-bindex-action">
          Abrir documento
          <ExternalLink className="h-3.5 w-3.5" />
        </div>
      ) : null}
    </>
  );

  if (document.url) {
    return (
      <a
        href={document.url}
        target="_blank"
        rel="noreferrer"
        onClick={() => onSelectDocument(document)}
        aria-current={isSelected ? "true" : undefined}
        className={cardClassName}
      >
        {cardContent}
      </a>
    );
  }

  return (
    <button
      type="button"
      onClick={() => onSelectDocument(document)}
      aria-pressed={isSelected}
      className={cardClassName}
    >
      {cardContent}
    </button>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <div className="text-[9px] font-black uppercase text-bindex-grayText">{label}</div>
      <div className="mt-0.5 truncate text-[12px] font-black text-bindex-ink">{value}</div>
    </div>
  );
}

function TopicPillGroup({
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
  const visibleTopics = topics.slice(0, highlight ? 3 : 5);
  const hiddenCount = topics.length - visibleTopics.length;

  return (
    <div>
      <div className="mb-2 text-[11px] font-black uppercase tracking-normal text-bindex-grayText">{label}</div>
      <div className="flex flex-wrap gap-2">
        {visibleTopics.map((topic) => (
          <span
            key={`${label}-${topic.topic_id}`}
            className={`rounded-md border px-2 py-1 text-[11px] font-bold leading-none ${
              highlight
                ? "border-bindex-aqua bg-bindex-aqua/20 text-bindex-core"
                : "border-bindex-border bg-bindex-light text-bindex-grayText"
            }`}
          >
            {topic.topic_name ?? topic.topic_id}
          </span>
        ))}
        {hiddenCount > 0 ? (
          <span className="rounded-md border border-bindex-border bg-white px-2 py-1 text-[11px] font-bold leading-none text-bindex-grayText">
            +{hiddenCount}
          </span>
        ) : null}
      </div>
    </div>
  );
}

function RecommendationError({ error }: { error: ApiClientError }) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <div className="font-black">Error {error.status}</div>
      <div className="mt-1">No se pudieron generar recomendaciones.</div>
      <div className="mt-2 text-xs font-bold">Technical: {String(error.detail)}</div>
    </div>
  );
}

function RecommendationSkeleton() {
  return (
    <div className="space-y-3">
      {[0, 1, 2].map((item) => (
        <div key={item} className="rounded-lg border border-bindex-border bg-white p-4">
          <div className="h-4 w-2/3 rounded bg-bindex-light" />
          <div className="mt-3 h-3 w-full rounded bg-bindex-light" />
          <div className="mt-2 h-3 w-3/4 rounded bg-bindex-light" />
        </div>
      ))}
    </div>
  );
}
