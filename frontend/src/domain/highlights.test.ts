import { describe, expect, it } from "vitest";

import type { DocumentResult, SearchResponse } from "../shared/api/types";
import { buildDocumentHighlightTerms, buildReviewHighlightTerms, splitHighlightedText } from "./highlights";

const baseDocument: DocumentResult = {
  doc_id: "DOC006",
  title: "TCR_LibretonPremium_20251001_v1",
  abstract:
    "Libretón Premium es una cuenta de depósito con tarjeta de débito. También detalla comisiones por saldo promedio.",
  file_type: "PDF",
  domain_id: "DOM_CUENTAS_TDD",
  domain_name: "Cuentas y TDD",
  collection_id: "COLL_PDF_2026",
  collection_name: "PDF 2026",
  sensitivity_level: "Public",
  compliance_policy: "LFPDPPP-MX",
  title_content_match_score: 0.98,
  last_modified_at: "2025-09-02T00:00:00",
  topics: [
    {
      topic_id: "TOP_TARJETA_DEBITO",
      topic_name: "Tarjeta de débito",
      topic_slug: "tarjeta_de_debito",
    },
    {
      topic_id: "TOP_CUENTA_DEPOSITO",
      topic_name: "Cuenta de depósito",
      topic_slug: "cuenta_de_deposito",
    },
    {
      topic_id: "TOP_COMISIONES",
      topic_name: "Comisiones y costos",
      topic_slug: "comisiones_y_costos",
    },
  ],
  rank_score: 49.8,
  access: {
    decision: "ALLOWED_BY_DIRECT_ACCESS",
    reason: "Direct person access grants access.",
    access_level: "READ",
  },
};

const response: SearchResponse = {
  results: [baseDocument],
  applied_filters: {
    topics: ["TOP_TARJETA_DEBITO", "TOP_COMISIONES"],
  },
  interpreted_intent: {
    intent: "document_search",
    topics: ["TOP_TARJETA_DEBITO", "TOP_COMISIONES"],
  },
  blocked_by_policy_count: 0,
};

describe("document summary highlights", () => {
  it("builds deterministic terms from document topics and search filters", () => {
    const terms = buildDocumentHighlightTerms(baseDocument, response, "level_1");

    expect(terms).toContain("Tarjeta de débito");
    expect(terms).toContain("Cuenta de depósito");
    expect(terms).toContain("Comisiones y costos");
    expect(terms).toContain("Cuentas y TDD");
  });

  it("matches terms without requiring the same accent form", () => {
    const segments = splitHighlightedText("Pago con tarjeta de débito y comisiones.", ["tarjeta de debito"]);

    expect(segments).toContainEqual({ text: "tarjeta de débito", highlighted: true });
  });

  it("prioritizes long phrases over shorter topic tokens", () => {
    const segments = splitHighlightedText("La tarjeta de débito tiene comisiones.", ["tarjeta", "tarjeta de débito"]);
    const highlighted = segments.filter((segment) => segment.highlighted).map((segment) => segment.text);

    expect(highlighted).toEqual(["tarjeta de débito"]);
  });

  it("does not break empty topics, repeated terms, or plain summaries", () => {
    const terms = buildDocumentHighlightTerms({ ...baseDocument, topics: [] }, null, "level_1");
    const segments = splitHighlightedText("Sin coincidencias relevantes.", [...terms, "comisiones", "comisiones"]);

    expect(segments).toEqual([{ text: "Sin coincidencias relevantes.", highlighted: false }]);
  });

  it("returns text segments instead of HTML so unsafe text is not interpreted", () => {
    const unsafeText = "Consulta <script>alert(1)</script> sobre comisiones.";
    const segments = splitHighlightedText(unsafeText, ["comisiones"]);

    expect(segments.map((segment) => segment.text).join("")).toBe(unsafeText);
    expect(segments).toContainEqual({ text: "comisiones", highlighted: true });
  });
});

describe("review text highlights", () => {
  it("combines keyword search and selected topic terms", () => {
    const terms = buildReviewHighlightTerms({
      query: "beneficios",
      selectedTopic: {
        review_topic_id: "RVT_REQUISITOS",
        topic_name: "Requisitos",
        topic_slug: "requisitos",
        topic_type: "theme",
        mention_count: 1,
      },
    });
    const segments = splitHighlightedText(
      "El documento sirve para una revisión rápida de requisitos y beneficios.",
      terms,
    );

    expect(segments).toContainEqual({ text: "requisitos", highlighted: true });
    expect(segments).toContainEqual({ text: "beneficios", highlighted: true });
  });

  it("uses review topic aliases to highlight the raw text that appears in the review", () => {
    const terms = buildReviewHighlightTerms({
      selectedTopic: {
        review_topic_id: "RVT_CALIDAD",
        topic_name: "Calidad documental",
        topic_slug: "calidad_documental",
        topic_type: "theme",
        mention_count: 1,
      },
    });
    const segments = splitHighlightedText("El documento sirve como evidencia final.", terms);

    expect(segments).toContainEqual({ text: "documento", highlighted: true });
    expect(segments).toContainEqual({ text: "evidencia", highlighted: true });
  });
});
