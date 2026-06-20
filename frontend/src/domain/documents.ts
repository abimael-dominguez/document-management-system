import type { DocumentResult, TopicRef } from "../shared/api/types";

export type { DocumentResult, TopicRef };

export function formatDocumentDate(value?: string | null) {
  if (!value) {
    return "Sin fecha";
  }
  return new Intl.DateTimeFormat("es-MX", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(new Date(value));
}

export function formatDocumentDateTime(value?: string | null) {
  if (!value) {
    return "Sin fecha";
  }
  return new Intl.DateTimeFormat("es-MX", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

export function getDocumentDisplayName(document: DocumentResult) {
  return document.title || document.file_name || document.doc_id;
}
