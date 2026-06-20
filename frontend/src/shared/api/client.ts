import { API_BASE_URL } from "../config/env";
import type { ApiErrorCode } from "./types";

type ApiRequestOptions = RequestInit & {
  personId?: string;
};

export class ApiClientError extends Error {
  status: number;
  detail: ApiErrorCode;
  body: unknown;

  constructor(message: string, status: number, detail: ApiErrorCode, body: unknown) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.detail = detail;
    this.body = body;
  }
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (options.personId) {
    headers.set("X-Bindex-Person-Id", options.personId);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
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

  const contentType = response.headers.get("content-type") ?? "";
  const payload = contentType.includes("application/json") ? await response.json() : null;

  if (!response.ok) {
    const detail = normalizeDetail(payload);
    throw new ApiClientError(String(detail), response.status, detail, payload);
  }

  return payload as T;
}

function normalizeDetail(payload: unknown): ApiErrorCode {
  if (typeof payload === "object" && payload !== null && "detail" in payload) {
    const detail = (payload as { detail?: unknown }).detail;
    if (typeof detail === "string") {
      return detail;
    }
    if (typeof detail === "object" && detail !== null && "code" in detail) {
      const code = (detail as { code?: unknown }).code;
      if (typeof code === "string") {
        return code;
      }
    }
  }
  return "invalid_request";
}
