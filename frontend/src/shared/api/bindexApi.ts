import { API_BASE_URL } from "../config/env";
import { ApiClientError, apiRequest } from "./client";
import type {
  AccessRequest,
  AutocompleteResponse,
  CatalogContext,
  CreateAccessRequestRequest,
  CreateReviewReportRequest,
  CreateReviewRequest,
  DocumentResult,
  DocumentReviews,
  GraphRecommendationRequest,
  GraphRecommendationResponse,
  HealthResponse,
  ModelConfig,
  Review,
  ReviewReport,
  ReviewSort,
  ReviewVoteValue,
  SearchLevel3Request,
  SearchLevel3StreamStatus,
  SearchRequest,
  SearchResponse,
} from "./types";

export function getHealth() {
  return apiRequest<HealthResponse>("/health");
}

export function getSearchContext() {
  return apiRequest<CatalogContext>("/search/context");
}

export function getSearchModels() {
  return apiRequest<ModelConfig>("/search/models");
}

export function getSearchAutocomplete(query: string, personId: string, signal?: AbortSignal) {
  const params = new URLSearchParams();
  params.set("q", query);
  return apiRequest<AutocompleteResponse>(`/search/autocomplete?${params.toString()}`, {
    personId,
    signal,
  });
}

export function runSearchLevel1(request: SearchRequest, personId: string, signal?: AbortSignal) {
  return apiRequest<SearchResponse>("/search/level-1", {
    method: "POST",
    personId,
    signal,
    body: JSON.stringify(request),
  });
}

export function runSearchLevel2(request: SearchRequest, personId: string, signal?: AbortSignal) {
  return apiRequest<SearchResponse>("/search/level-2", {
    method: "POST",
    personId,
    signal,
    body: JSON.stringify(request),
  });
}

export function runSearchLevel3(request: SearchLevel3Request, personId: string, signal?: AbortSignal) {
  return apiRequest<SearchResponse>("/search/level-3", {
    method: "POST",
    personId,
    signal,
    body: JSON.stringify(request),
  });
}

export type SearchLevel3StreamCallbacks = {
  onStatus?: (status: SearchLevel3StreamStatus) => void;
  onDelta?: (text: string) => void;
};

export async function runSearchLevel3Stream(
  request: SearchLevel3Request,
  personId: string,
  callbacks: SearchLevel3StreamCallbacks = {},
  signal?: AbortSignal,
) {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/search/level-3/stream`, {
      method: "POST",
      signal,
      headers: {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
        "X-Bindex-Person-Id": personId,
      },
      body: JSON.stringify(request),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiClientError("request_cancelled", 0, "request_cancelled", null);
    }
    throw new ApiClientError(
      error instanceof Error ? error.message : "connection_error",
      0,
      "connection_error",
      null,
    );
  }

  if (!response.ok) {
    throw new ApiClientError("invalid_request", response.status, "invalid_request", null);
  }
  if (!response.body) {
    throw new ApiClientError("empty_stream", 0, "connection_error", null);
  }

  return readSearchLevel3Stream(response.body, callbacks);
}

async function readSearchLevel3Stream(
  body: ReadableStream<Uint8Array>,
  callbacks: SearchLevel3StreamCallbacks,
): Promise<SearchResponse> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalResponse: SearchResponse | null = null;

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        break;
      }
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";
      for (const eventText of events) {
        finalResponse = handleSearchLevel3StreamEvent(eventText, callbacks) ?? finalResponse;
      }
    }
    if (buffer.trim()) {
      finalResponse = handleSearchLevel3StreamEvent(buffer, callbacks) ?? finalResponse;
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiClientError("request_cancelled", 0, "request_cancelled", null);
    }
    throw error;
  }

  if (!finalResponse) {
    throw new ApiClientError("missing_stream_final", 0, "connection_error", null);
  }
  return finalResponse;
}

function handleSearchLevel3StreamEvent(
  eventText: string,
  callbacks: SearchLevel3StreamCallbacks,
): SearchResponse | null {
  const event = parseServerSentEvent(eventText);
  if (!event) {
    return null;
  }
  if (event.event === "status") {
    callbacks.onStatus?.(event.data as SearchLevel3StreamStatus);
    return null;
  }
  if (event.event === "delta") {
    const text = asRecord(event.data).text;
    if (typeof text === "string") {
      callbacks.onDelta?.(text);
    }
    return null;
  }
  if (event.event === "final") {
    return event.data as SearchResponse;
  }
  if (event.event === "error") {
    const payload = asRecord(event.data);
    const rawDetail = payload.detail;
    const detail =
      typeof rawDetail === "string"
        ? rawDetail
        : typeof rawDetail === "object" && rawDetail !== null && typeof asRecord(rawDetail).code === "string"
          ? (asRecord(rawDetail).code as string)
          : "invalid_request";
    const status = typeof payload.status === "number" ? payload.status : 400;
    throw new ApiClientError(detail, status, detail, payload);
  }
  return null;
}

function parseServerSentEvent(eventText: string): { event: string; data: unknown } | null {
  const lines = eventText.split("\n");
  const eventLine = lines.find((line) => line.startsWith("event:"));
  const dataLines = lines
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.replace(/^data:\s?/, ""));
  if (!eventLine || dataLines.length === 0) {
    return null;
  }
  try {
    return {
      event: eventLine.replace(/^event:\s?/, "").trim(),
      data: JSON.parse(dataLines.join("\n")),
    };
  } catch {
    return null;
  }
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

export function getDocumentDetail(docId: string, personId: string) {
  return apiRequest<DocumentResult>(`/documents/${encodeURIComponent(docId)}`, {
    personId,
  });
}

export function getGraphRecommendations(request: GraphRecommendationRequest, personId: string) {
  return apiRequest<GraphRecommendationResponse>("/search/recommendations/graph", {
    method: "POST",
    personId,
    body: JSON.stringify(request),
  });
}

export function createAccessRequest(docId: string, personId: string, request: CreateAccessRequestRequest) {
  return apiRequest<AccessRequest>(`/documents/${encodeURIComponent(docId)}/access-requests`, {
    method: "POST",
    personId,
    body: JSON.stringify(request),
  });
}

export function getDocumentReviews(
  docId: string,
  personId: string,
  options: {
    sort?: ReviewSort;
    query?: string;
    topicId?: string | null;
    limit?: number;
    cursor?: string | null;
  } = {},
) {
  const params = new URLSearchParams();
  params.set("sort", options.sort ?? "most_helpful");
  params.set("limit", String(options.limit ?? 20));
  if (options.query) {
    params.set("q", options.query);
  }
  if (options.topicId) {
    params.set("topic_id", options.topicId);
  }
  if (options.cursor) {
    params.set("cursor", options.cursor);
  }
  return apiRequest<DocumentReviews>(`/documents/${encodeURIComponent(docId)}/reviews?${params.toString()}`, {
    personId,
  });
}

export function createDocumentReview(docId: string, personId: string, request: CreateReviewRequest) {
  return apiRequest<Review>(`/documents/${encodeURIComponent(docId)}/reviews`, {
    method: "POST",
    personId,
    body: JSON.stringify(request),
  });
}

export function setReviewVote(reviewId: string, personId: string, voteValue: ReviewVoteValue) {
  return apiRequest<Review>(`/reviews/${encodeURIComponent(reviewId)}/vote`, {
    method: "PUT",
    personId,
    body: JSON.stringify({ vote_value: voteValue }),
  });
}

export function deleteReviewVote(reviewId: string, personId: string) {
  return apiRequest<Review>(`/reviews/${encodeURIComponent(reviewId)}/vote`, {
    method: "DELETE",
    personId,
  });
}

export function reportReview(reviewId: string, personId: string, request: CreateReviewReportRequest) {
  return apiRequest<ReviewReport>(`/reviews/${encodeURIComponent(reviewId)}/report`, {
    method: "POST",
    personId,
    body: JSON.stringify(request),
  });
}
