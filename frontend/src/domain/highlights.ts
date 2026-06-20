import type { DocumentResult, ReviewTopic, SearchResponse } from "../shared/api/types";
import { getSearchIntentTopicIds, type SearchModeLevel } from "./search";

export type HighlightSegment = {
  text: string;
  highlighted: boolean;
};

const MAX_HIGHLIGHT_TERMS = 16;
const MIN_TOKEN_LENGTH = 4;

const STOPWORDS = new Set([
  "para",
  "como",
  "con",
  "sin",
  "del",
  "los",
  "las",
  "por",
  "una",
  "uno",
  "unos",
  "unas",
  "que",
  "este",
  "esta",
  "estos",
  "estas",
  "documento",
  "documentos",
  "costos",
]);

const REVIEW_TOPIC_ALIASES: Record<string, string[]> = {
  "calidad documental": ["documento", "documentos", "documental", "evidencia"],
  "atencion a clientes": ["atencion", "cliente", "clientes"],
  "canales digitales": ["canales digitales", "canales", "digitales"],
  comisiones: ["comision", "comisiones", "costos"],
  "operacion cotidiana": ["operacion", "operaciones", "cotidiana", "cotidiano"],
  requisitos: ["requisito", "requisitos"],
  vigencia: ["vigencia", "vigente"],
};

export function buildDocumentHighlightTerms(
  document: DocumentResult,
  response?: SearchResponse | null,
  searchModeLevel: SearchModeLevel = "level_1",
) {
  const terms: string[] = [];
  const intentTopicIds = new Set(getSearchIntentTopicIds(response?.interpreted_intent));

  if (searchModeLevel === "level_1") {
    for (const topic of document.topics) {
      if (intentTopicIds.has(topic.topic_id)) {
        addTerm(terms, topic.topic_name);
      }
    }
  }

  for (const topic of document.topics) {
    addTerm(terms, topic.topic_name);
  }

  addStringFilterTerms(terms, response?.applied_filters?.topics);
  addTerm(terms, document.domain_name);
  addTerm(terms, document.collection_name);
  addTerm(terms, document.sensitivity_level);
  addTerm(terms, document.compliance_policy);
  addTerm(terms, document.file_type);
  addTerm(terms, document.access.access_level);

  for (const topic of document.topics) {
    for (const token of tokenizeTerm(topic.topic_name)) {
      addTerm(terms, token);
    }
  }

  return sortAndLimitTerms(terms);
}

export function splitHighlightedText(text: string, terms: string[]): HighlightSegment[] {
  if (!text || terms.length === 0) {
    return [{ text, highlighted: false }];
  }

  const normalizedText = normalizeText(text);
  const indexMap = buildNormalizedIndexMap(text);
  const matches: Array<{ start: number; end: number }> = [];

  for (const term of sortAndLimitTerms(terms, Number.POSITIVE_INFINITY)) {
    const normalizedTerm = normalizeText(term);
    if (!normalizedTerm) {
      continue;
    }

    let searchFrom = 0;
    while (searchFrom < normalizedText.length) {
      const index = normalizedText.indexOf(normalizedTerm, searchFrom);
      if (index === -1) {
        break;
      }

      const end = index + normalizedTerm.length;
      if (isWordBoundary(normalizedText, index - 1) && isWordBoundary(normalizedText, end)) {
        const originalStart = indexMap[index];
        const originalEnd = indexMap[end - 1] + 1;
        if (!overlaps(matches, originalStart, originalEnd)) {
          matches.push({ start: originalStart, end: originalEnd });
        }
      }
      searchFrom = end;
    }
  }

  if (matches.length === 0) {
    return [{ text, highlighted: false }];
  }

  matches.sort((left, right) => left.start - right.start);
  const segments: HighlightSegment[] = [];
  let cursor = 0;
  for (const match of matches) {
    if (match.start > cursor) {
      segments.push({ text: text.slice(cursor, match.start), highlighted: false });
    }
    segments.push({ text: text.slice(match.start, match.end), highlighted: true });
    cursor = match.end;
  }
  if (cursor < text.length) {
    segments.push({ text: text.slice(cursor), highlighted: false });
  }
  return segments;
}

export function buildReviewHighlightTerms({
  query,
  selectedTopic,
}: {
  query?: string | null;
  selectedTopic?: ReviewTopic | null;
}) {
  const terms: string[] = [];
  addTerm(terms, query);

  for (const token of tokenizeTerm(query)) {
    addTerm(terms, token);
  }

  addReviewTopicTerms(terms, selectedTopic);
  return sortAndLimitTerms(terms);
}

function addStringFilterTerms(terms: string[], value: unknown) {
  if (typeof value === "string") {
    addTerm(terms, value);
    return;
  }
  if (!Array.isArray(value)) {
    return;
  }
  for (const item of value) {
    if (typeof item === "string") {
      addTerm(terms, item);
    }
  }
}

function addTerm(terms: string[], value?: string | null) {
  const term = value?.trim();
  if (!term || term.length < MIN_TOKEN_LENGTH) {
    return;
  }
  if (terms.some((existing) => normalizeText(existing) === normalizeText(term))) {
    return;
  }
  terms.push(term);
}

function addReviewTopicTerms(terms: string[], topic?: ReviewTopic | null) {
  if (!topic) {
    return;
  }

  addTerm(terms, topic.topic_name);
  for (const token of tokenizeTerm(topic.topic_name)) {
    addTerm(terms, token);
  }
  if (topic.topic_slug) {
    addTerm(terms, topic.topic_slug);
    for (const token of tokenizeTerm(topic.topic_slug)) {
      addTerm(terms, token);
    }
  }

  const aliasKey = normalizeText(topic.topic_slug ?? topic.topic_name);
  for (const alias of REVIEW_TOPIC_ALIASES[aliasKey] ?? []) {
    addTerm(terms, alias);
  }
}

function tokenizeTerm(value?: string | null) {
  return normalizeText(value ?? "")
    .split(/\s+/)
    .filter((token) => token.length >= MIN_TOKEN_LENGTH && !STOPWORDS.has(token));
}

function sortAndLimitTerms(terms: string[], limit = MAX_HIGHLIGHT_TERMS) {
  return [...terms]
    .filter((term) => normalizeText(term).length >= MIN_TOKEN_LENGTH)
    .sort((left, right) => normalizeText(right).length - normalizeText(left).length)
    .slice(0, limit);
}

function normalizeText(value: string) {
  return value
    .toLocaleLowerCase("es-MX")
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replace(/_/g, " ")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim()
    .replace(/\s+/g, " ");
}

function buildNormalizedIndexMap(value: string) {
  const indexMap: number[] = [];
  let normalized = "";

  for (let index = 0; index < value.length; index += 1) {
    const normalizedChar = normalizeText(value[index]);
    if (!normalizedChar) {
      if (normalized[normalized.length - 1] !== " ") {
        normalized += " ";
        indexMap.push(index);
      }
      continue;
    }
    for (const char of normalizedChar) {
      normalized += char;
      indexMap.push(index);
    }
  }

  while (normalized.startsWith(" ")) {
    normalized = normalized.slice(1);
    indexMap.shift();
  }
  while (normalized.endsWith(" ")) {
    normalized = normalized.slice(0, -1);
    indexMap.pop();
  }

  return indexMap;
}

function isWordBoundary(value: string, index: number) {
  if (index < 0 || index >= value.length) {
    return true;
  }
  return !/[\p{L}\p{N}]/u.test(value[index]);
}

function overlaps(matches: Array<{ start: number; end: number }>, start: number, end: number) {
  return matches.some((match) => start < match.end && end > match.start);
}
