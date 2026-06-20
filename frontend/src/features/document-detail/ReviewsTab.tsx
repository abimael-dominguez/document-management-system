import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";

import type {
  ApiErrorCode,
  CreateReviewReportRequest,
  CreateReviewRequest,
  DocumentReviews,
  Review,
  ReviewReportReason,
  ReviewSort,
  ReviewVoteValue,
} from "../../shared/api/types";
import type { ApiClientError } from "../../shared/api/client";
import type { DocumentResult } from "../../shared/api/types";
import { formatDocumentDate } from "../../domain/documents";
import { buildReviewHighlightTerms, splitHighlightedText } from "../../domain/highlights";
import { BindexIcon } from "../../shared/ui/BindexIcon";
import { StatusPill } from "../../shared/ui/StatusPill";

type ReviewsTabProps = {
  document: DocumentResult;
  reviews?: DocumentReviews;
  isLoading: boolean;
  error?: ApiClientError | null;
  sort: ReviewSort;
  query: string;
  topicId: string | null;
  highlightReviewId?: string | null;
  onSortChange: (sort: ReviewSort) => void;
  onQueryChange: (query: string) => void;
  onTopicChange: (topicId: string | null) => void;
  onCreateReview: (request: CreateReviewRequest) => void;
  onVote: (review: Review, voteValue: ReviewVoteValue) => void;
  onReport: (review: Review, request: CreateReviewReportRequest) => void;
  isCreating: boolean;
  votingReviewId?: string | null;
  reportingReviewId?: string | null;
  reportedReviewIds?: Set<string>;
};

const sortOptions: Array<{ value: ReviewSort; label: string }> = [
  { value: "most_helpful", label: "Más útiles" },
  { value: "most_recent", label: "Más recientes" },
  { value: "highest_rating", label: "Valoración más alta" },
  { value: "lowest_rating", label: "Valoración más baja" },
];

const reportReasonOptions: Array<{ value: ReviewReportReason; label: string }> = [
  { value: "SENSITIVE_CONTENT", label: "Información sensible" },
  { value: "INCORRECT", label: "Información incorrecta" },
  { value: "OBSOLETE", label: "Obsoleta" },
  { value: "INAPPROPRIATE", label: "Inapropiada" },
  { value: "OTHER", label: "Otra razón" },
];

const writeAccessLevels = new Set(["COMMENT", "WRITE", "REVIEW", "PUBLISH", "OWNER", "ADMIN"]);

export function ReviewsTab({
  document,
  reviews,
  isLoading,
  error,
  sort,
  query,
  topicId,
  highlightReviewId,
  onSortChange,
  onQueryChange,
  onTopicChange,
  onCreateReview,
  onVote,
  onReport,
  isCreating,
  votingReviewId,
  reportingReviewId,
  reportedReviewIds,
}: ReviewsTabProps) {
  const [isWriteOpen, setIsWriteOpen] = useState(false);
  const canWriteReview = writeAccessLevels.has(document.access.access_level ?? "");
  const maxBucket = Math.max(1, ...(reviews?.rating_distribution.map((bucket) => bucket.count) ?? [0]));
  const selectedTopic = topicId ? (reviews?.topics ?? []).find((topic) => topic.review_topic_id === topicId) : null;

  return (
    <div className="space-y-6" data-tour-id="reviews-panel">
      <section className="rounded-lg border border-bindex-border bg-white p-5">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-sm leading-6 text-bindex-grayText">
              {reviews?.summary.summary_text || "Summary pendiente de generación por batch."}
            </p>
          </div>
          <StatusPill tone={reviews?.summary.status === "ready" ? "aqua" : "neutral"}>
            {reviews?.summary.status === "ready" ? "Ready" : "Pending"}
          </StatusPill>
        </div>

        <div className="mt-6 grid grid-cols-[110px_minmax(0,1fr)] gap-5">
          <div className="rounded-lg bg-bindex-sky/10 p-3 text-center">
            <div className="text-3xl font-black text-bindex-navy">{(reviews?.avg_rating ?? 0).toFixed(1)}</div>
            <div className="mt-1 text-xs font-bold text-bindex-grayText">{reviews?.review_count ?? 0} reviews</div>
          </div>
          <div className="space-y-1.5">
            {(reviews?.rating_distribution ?? defaultDistribution()).map((bucket) => (
              <div key={bucket.rating} className="grid grid-cols-[16px_minmax(0,1fr)_24px] items-center gap-2">
                <span className="text-xs font-bold text-bindex-grayText">{bucket.rating}</span>
                <div className="h-2 overflow-hidden rounded-full bg-bindex-light">
                  <div
                    className="h-full rounded-full bg-[#f8c400]"
                    style={{ width: `${Math.max(4, (bucket.count / maxBucket) * 100)}%` }}
                  />
                </div>
                <span className="text-right text-xs font-bold text-bindex-grayText">{bucket.count}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-6">
          <button
            type="button"
            disabled={!canWriteReview}
            onClick={() => setIsWriteOpen(true)}
            title={canWriteReview ? "Escribir una review" : "Tu acceso actual permite leer, pero no crear reviews"}
            className="inline-flex h-10 items-center gap-2 rounded-full bg-bindex-aqua/20 px-4 text-sm font-black text-bindex-core transition hover:bg-bindex-aqua/30 disabled:cursor-not-allowed disabled:bg-bindex-light disabled:text-bindex-grayText"
          >
            <BindexIcon name="sign-and-review" className="h-4 w-4" />
            Escribir una review
          </button>
          {!canWriteReview ? (
            <p className="mt-2 text-xs font-semibold text-bindex-grayText">Permisos de colaboración requeridos</p>
          ) : null}
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <div className="relative min-w-0 flex-1">
            <BindexIcon name="search" className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-bindex-action" />
            <input
              value={query}
              onChange={(event) => onQueryChange(event.target.value)}
              placeholder="Buscar dentro de reviews"
              className="h-10 w-full rounded-lg border border-bindex-border bg-white pl-9 pr-3 text-sm font-semibold text-bindex-ink outline-none transition focus:border-bindex-sky"
            />
          </div>
          <select
            value={sort}
            onChange={(event) => onSortChange(event.target.value as ReviewSort)}
            className="h-10 rounded-lg border border-bindex-border bg-white px-3 text-sm font-bold text-bindex-ink outline-none transition focus:border-bindex-sky"
            aria-label="Ordenar reviews"
          >
            {sortOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onTopicChange(null)}
            className={`rounded-full border px-3 py-1.5 text-xs font-bold transition ${
              !topicId
                ? "border-bindex-aqua bg-bindex-aqua/20 text-bindex-core"
                : "border-bindex-border bg-white text-bindex-grayText hover:border-bindex-sky hover:text-bindex-core"
            }`}
          >
            Todas
          </button>
          {(reviews?.topics ?? []).slice(0, 4).map((topic) => (
            <button
              key={topic.review_topic_id}
              type="button"
              onClick={() => onTopicChange(topic.review_topic_id)}
              title={`${topic.topic_name}, mencionado en ${topic.mention_count} reviews`}
              className={`rounded-full border px-3 py-1.5 text-xs font-bold transition ${
                topicId === topic.review_topic_id
                  ? "border-bindex-aqua bg-bindex-aqua/20 text-bindex-core"
                  : "border-bindex-border bg-white text-bindex-grayText hover:border-bindex-sky hover:text-bindex-core"
              }`}
            >
              {topic.topic_name} <span className="ml-1 text-bindex-grayText">{topic.mention_count}</span>
            </button>
          ))}
          {(reviews?.topics.length ?? 0) > 4 ? (
            <span
              title={(reviews?.topics ?? [])
                .slice(4)
                .map((topic) => `${topic.topic_name} (${topic.mention_count})`)
                .join(", ")}
              className="inline-flex items-center rounded-full border border-bindex-border bg-white px-3 py-1.5 text-xs font-bold text-bindex-grayText"
            >
              +{(reviews?.topics.length ?? 0) - 4}
            </span>
          ) : null}
        </div>
      </section>

      {error ? <ReviewError error={error} /> : null}
      {isLoading ? <ReviewSkeleton /> : null}

      {!isLoading && !error ? (
        <div className="space-y-4">
          {(reviews?.reviews ?? []).length === 0 ? (
            <div className="rounded-lg border border-dashed border-bindex-border bg-white p-6 text-center">
              <div className="text-sm font-black text-bindex-navy">Sin reviews para esta vista</div>
              <p className="mt-2 text-sm text-bindex-grayText">
                Cambia el filtro o escribe la primera review cuando tengas permisos.
              </p>
            </div>
          ) : (
            reviews?.reviews.map((review) => (
              <ReviewCard
                key={review.review_id}
                review={review}
                isHighlighted={highlightReviewId === review.review_id}
                isVoting={votingReviewId === review.review_id}
                query={query}
                selectedTopic={
                  topicId
                    ? review.topics.find((topic) => topic.review_topic_id === topicId) ?? selectedTopic
                    : null
                }
                onVote={onVote}
                onReport={onReport}
                isReporting={reportingReviewId === review.review_id}
                isReported={reportedReviewIds?.has(review.review_id) ?? false}
              />
            ))
          )}
        </div>
      ) : null}

      <AnimatePresence>
        {isWriteOpen ? (
          <WriteReviewDialog
            document={document}
            isCreating={isCreating}
            onClose={() => setIsWriteOpen(false)}
            onSubmit={(request) => {
              onCreateReview(request);
              setIsWriteOpen(false);
            }}
          />
        ) : null}
      </AnimatePresence>
    </div>
  );
}

function ReviewCard({
  review,
  isHighlighted,
  isVoting,
  query,
  selectedTopic,
  onVote,
  onReport,
  isReporting,
  isReported,
}: {
  review: Review;
  isHighlighted: boolean;
  isVoting: boolean;
  query: string;
  selectedTopic?: Review["topics"][number] | null;
  onVote: (review: Review, voteValue: ReviewVoteValue) => void;
  onReport: (review: Review, request: CreateReviewReportRequest) => void;
  isReporting: boolean;
  isReported: boolean;
}) {
  const [shareState, setShareState] = useState<"idle" | "copied">("idle");
  const [isReportOpen, setIsReportOpen] = useState(false);
  const highlightTerms = useMemo(
    () => buildReviewHighlightTerms({ query, selectedTopic }),
    [query, selectedTopic],
  );
  const reviewTextSegments = useMemo(
    () => splitHighlightedText(review.review_text, highlightTerms),
    [highlightTerms, review.review_text],
  );

  async function shareReview() {
    const url = new URL(window.location.href);
    url.searchParams.set("doc", review.doc_id);
    url.searchParams.set("review", review.review_id);
    await navigator.clipboard.writeText(url.toString());
    setShareState("copied");
    window.setTimeout(() => setShareState("idle"), 1600);
  }

  return (
    <article
      id={`review-${review.review_id}`}
      className={`grid grid-cols-[36px_minmax(0,1fr)] gap-4 rounded-lg border bg-white p-4 transition ${
        isHighlighted ? "border-bindex-sky shadow-panel" : "border-bindex-border"
      }`}
    >
      <div className="flex flex-col items-center pt-1">
        <VoteButton
          label="Marcar review como útil"
          active={review.current_user_vote === "HELPFUL"}
          disabled={isVoting}
          onClick={() => onVote(review, "HELPFUL")}
        />
        <div className="my-1.5 text-base font-black tabular-nums text-bindex-navy">{review.review_score}</div>
        <VoteButton
          label="Marcar review como poco útil"
          active={review.current_user_vote === "NOT_HELPFUL"}
          disabled={isVoting}
          down
          onClick={() => onVote(review, "NOT_HELPFUL")}
        />
      </div>

      <div className="min-w-0">
        <div className="min-w-0">
          <div className="truncate text-sm font-black text-bindex-ink">
            {review.reviewer.name || review.reviewer.person_id}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs font-semibold text-bindex-grayText">
            <span className="tracking-[0.08em] text-[#f8b400]">{starText(review.rating)}</span>
            <span>{formatDocumentDate(review.reviewed_at)}</span>
          </div>
        </div>

        <p className="mt-3 text-sm leading-6 text-bindex-ink">
          {reviewTextSegments.map((segment, index) =>
            segment.highlighted ? (
              <strong
                key={`${segment.text}-${index}`}
                className="rounded bg-bindex-aqua/15 px-0.5 font-black text-bindex-ink"
              >
                {segment.text}
              </strong>
            ) : (
              <span key={`${segment.text}-${index}`}>{segment.text}</span>
            ),
          )}
        </p>

        <div className="mt-3 flex flex-wrap gap-2">
          {review.topics.map((topic) => (
            <StatusPill key={topic.review_topic_id} tone="neutral">
              {topic.topic_name}
            </StatusPill>
          ))}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs font-bold text-bindex-grayText">
          <span className="shrink-0">{review.helpful_count} helpful</span>
          <span className="shrink-0">{review.not_helpful_count} not helpful</span>
          <button
            type="button"
            onClick={shareReview}
            className="inline-flex shrink-0 items-center gap-1.5 text-bindex-core transition hover:text-bindex-sky"
          >
            <BindexIcon name="up-arrow" className="h-3.5 w-3.5 rotate-90" />
            {shareState === "copied" ? "Link copiado" : "Compartir"}
          </button>
          <button
            type="button"
            disabled={isReporting || isReported}
            onClick={() => setIsReportOpen(true)}
            className="inline-flex shrink-0 items-center gap-1.5 text-bindex-grayText transition hover:text-bindex-incorrect disabled:cursor-not-allowed disabled:opacity-60"
          >
            <BindexIcon name="warning" className="h-3.5 w-3.5" />
            {isReported ? "Denunciada" : isReporting ? "Denunciando" : "Denunciar"}
          </button>
        </div>
      </div>
      <AnimatePresence>
        {isReportOpen ? (
          <ReportReviewDialog
            review={review}
            isReporting={isReporting}
            onClose={() => setIsReportOpen(false)}
            onSubmit={(request) => {
              onReport(review, request);
              setIsReportOpen(false);
            }}
          />
        ) : null}
      </AnimatePresence>
    </article>
  );
}

function VoteButton({
  label,
  active,
  disabled,
  down = false,
  onClick,
}: {
  label: string;
  active: boolean;
  disabled: boolean;
  down?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      title={label}
      disabled={disabled}
      onClick={onClick}
      className={`flex h-8 w-8 items-center justify-center rounded-full border transition ${
        active
          ? "border-bindex-core bg-bindex-core text-white"
          : "border-bindex-border bg-white text-bindex-grayText hover:border-bindex-sky hover:text-bindex-core"
      } disabled:cursor-wait disabled:opacity-60`}
    >
      <BindexIcon name="up-arrow" className={`h-4 w-4 ${down ? "rotate-180" : ""}`} />
    </button>
  );
}

function ReportReviewDialog({
  review,
  isReporting,
  onClose,
  onSubmit,
}: {
  review: Review;
  isReporting: boolean;
  onClose: () => void;
  onSubmit: (request: CreateReviewReportRequest) => void;
}) {
  const [reasonType, setReasonType] = useState<ReviewReportReason>("SENSITIVE_CONTENT");
  const [reason, setReason] = useState("");
  const canSubmit = reason.trim().length >= 10 && !isReporting;

  return (
    <motion.div
      className="fixed inset-0 z-50 flex items-center justify-center bg-bindex-navy/35 p-4"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
    >
      <motion.form
        className="w-full max-w-md rounded-xl border border-bindex-border bg-white p-5 shadow-2xl"
        initial={{ y: 16, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        exit={{ y: 16, opacity: 0 }}
        onSubmit={(event) => {
          event.preventDefault();
          if (canSubmit) {
            onSubmit({ reason_type: reasonType, reason: reason.trim() });
          }
        }}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-2 py-1 text-xs font-black text-red-700">
              <BindexIcon name="warning" className="h-3.5 w-3.5" />
              Moderación
            </div>
            <h3 className="mt-3 text-lg font-black text-bindex-navy">Denunciar review</h3>
            <p className="mt-1 text-sm leading-6 text-bindex-grayText">
              Se enviará una señal auditada para revisión. La review seguirá visible hasta que moderación decida.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-bindex-border px-3 py-1.5 text-sm font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core"
          >
            Cerrar
          </button>
        </div>

        <div className="mt-4 rounded-lg border border-bindex-border bg-bindex-light px-3 py-2 text-xs font-semibold text-bindex-grayText">
          Review de {review.reviewer.name || review.reviewer.person_id}
        </div>

        <label className="mt-5 block text-xs font-black text-bindex-grayText">Motivo</label>
        <div className="mt-2 grid gap-2">
          {reportReasonOptions.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => setReasonType(option.value)}
              className={`min-h-9 rounded-lg border px-3 text-left text-sm font-black transition ${
                reasonType === option.value
                  ? "border-red-200 bg-red-50 text-red-700"
                  : "border-bindex-border bg-white text-bindex-grayText hover:border-bindex-sky hover:text-bindex-core"
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>

        <label className="mt-5 block text-xs font-black text-bindex-grayText">Justificación</label>
        <textarea
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          rows={4}
          placeholder="Explica el problema sin copiar contenido protegido"
          className="mt-2 w-full resize-none rounded-lg border border-bindex-border p-3 text-sm leading-6 text-bindex-ink outline-none transition focus:border-bindex-sky"
        />

        <div className="mt-5 flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-lg border border-bindex-border px-4 text-sm font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={!canSubmit}
            className="h-10 rounded-lg bg-bindex-core px-4 text-sm font-black text-white transition hover:bg-bindex-navy disabled:cursor-not-allowed disabled:opacity-50"
          >
            Enviar denuncia
          </button>
        </div>
      </motion.form>
    </motion.div>
  );
}

function WriteReviewDialog({
  document,
  isCreating,
  onClose,
  onSubmit,
}: {
  document: DocumentResult;
  isCreating: boolean;
  onClose: () => void;
  onSubmit: (request: CreateReviewRequest) => void;
}) {
  const [rating, setRating] = useState(5);
  const [reviewText, setReviewText] = useState("");
  const canSubmit = reviewText.trim().length >= 10 && !isCreating;

  return (
    <motion.div
      className="fixed inset-0 z-50 flex items-center justify-center bg-bindex-navy/35 p-4"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
    >
      <motion.form
        className="w-full max-w-lg rounded-xl border border-bindex-border bg-white p-5 shadow-2xl"
        initial={{ y: 16, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        exit={{ y: 16, opacity: 0 }}
        onSubmit={(event) => {
          event.preventDefault();
          if (canSubmit) {
            onSubmit({ rating, review_text: reviewText.trim() });
          }
        }}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-lg font-black text-bindex-navy">Escribir una review</h3>
            <p className="mt-1 text-sm text-bindex-grayText">
              Ayuda a otros usuarios a decidir si {document.title} sirve para su búsqueda.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-bindex-border px-3 py-1.5 text-sm font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core"
          >
            Cerrar
          </button>
        </div>

        <label className="mt-5 block text-xs font-black text-bindex-grayText">Valoración</label>
        <div className="mt-2 flex gap-2">
          {[1, 2, 3, 4, 5].map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => setRating(value)}
              className={`h-9 w-9 rounded-full border text-sm font-black transition ${
                value <= rating
                  ? "border-[#f8c400] bg-[#fff5cc] text-bindex-navy"
                  : "border-bindex-border text-bindex-grayText hover:border-[#f8c400]"
              }`}
            >
              {value}
            </button>
          ))}
        </div>

        <label className="mt-5 block text-xs font-black text-bindex-grayText">Review</label>
        <textarea
          value={reviewText}
          onChange={(event) => setReviewText(event.target.value)}
          rows={6}
          placeholder="Describe qué tan útil, vigente o confiable te parece este documento"
          className="mt-2 w-full resize-none rounded-lg border border-bindex-border p-3 text-sm leading-6 text-bindex-ink outline-none transition focus:border-bindex-sky"
        />

        <div className="mt-5 flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="h-10 rounded-lg border border-bindex-border px-4 text-sm font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={!canSubmit}
            className="h-10 rounded-lg bg-bindex-core px-4 text-sm font-black text-white transition hover:bg-bindex-navy disabled:cursor-not-allowed disabled:opacity-50"
          >
            Publicar
          </button>
        </div>
      </motion.form>
    </motion.div>
  );
}

function ReviewError({ error }: { error: ApiClientError }) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <div className="font-black">Error {error.status}</div>
      <div className="mt-1">No se pudieron cargar las reviews.</div>
      <div className="mt-2 text-xs font-bold">Technical: {error.detail as ApiErrorCode}</div>
    </div>
  );
}

function ReviewSkeleton() {
  return (
    <div className="space-y-3">
      {[0, 1].map((item) => (
        <div key={item} className="rounded-lg border border-bindex-border bg-white p-4">
          <div className="h-4 w-1/2 rounded bg-bindex-light" />
          <div className="mt-3 h-3 w-full rounded bg-bindex-light" />
          <div className="mt-2 h-3 w-4/5 rounded bg-bindex-light" />
        </div>
      ))}
    </div>
  );
}

function defaultDistribution() {
  return [5, 4, 3, 2, 1].map((rating) => ({ rating, count: 0 }));
}

function starText(rating: number) {
  const rounded = Math.round(rating);
  return `${"★".repeat(rounded)}${"☆".repeat(Math.max(0, 5 - rounded))}`;
}
