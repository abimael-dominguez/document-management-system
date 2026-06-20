import { describe, expect, it } from "vitest";

import type { CatalogContext } from "../../shared/api/types";
import { buildFilterDefinitions } from "./searchFilterUtils";

describe("search filter definitions", () => {
  it("orders filter fields alphabetically by visible label", () => {
    const definitions = buildFilterDefinitions(
      buildCatalogContext({
        source_systems: ["GOOGLE_DRIVE"],
        domains: [{ domain_id: "dom_cards", domain_name: "Tarjetas" }],
        sensitivity_levels: ["Internal"],
        topics: [{ topic_id: "fees", topic_name: "Comisiones" }],
        file_types: ["PDF"],
        collections: [{ collection_id: "core", collection_name: "Core" }],
        lifecycle_statuses: ["CURRENT"],
        encryption_methods: ["KMS"],
        compliance_policies: ["PCI-DSS"],
        tags: ["payments"],
      }),
    );

    expect(definitions.map((definition) => definition.label)).toEqual([
      "Ciclo de vida",
      "Colección",
      "Compliance",
      "Dominio",
      "Extensión",
      "Origen",
      "Protección",
      "Sensibilidad",
      "Tag",
      "Topic",
    ]);
  });

  it("orders lifecycle statuses chronologically and formats raw catalog codes", () => {
    const context = buildCatalogContext({
      lifecycle_statuses: ["CURRENT", "DELETED", "DRAFT", "IN_REVIEW", "ARCHIVED", "PENDING_DELETION", "SUPERSEDED"],
    });

    const lifecycleDefinition = buildFilterDefinitions(context).find(
      (definition) => definition.key === "lifecycle_statuses",
    );

    expect(lifecycleDefinition?.options).toEqual([
      { value: "DRAFT", label: "Draft" },
      { value: "IN_REVIEW", label: "In Review" },
      { value: "CURRENT", label: "Current" },
      { value: "SUPERSEDED", label: "Superseded" },
      { value: "ARCHIVED", label: "Archived" },
      { value: "PENDING_DELETION", label: "Pending Deletion" },
      { value: "DELETED", label: "Deleted" },
    ]);
  });
});

function buildCatalogContext(overrides: Partial<CatalogContext> = {}): CatalogContext {
  return {
    intents: [],
    topics: [],
    domains: [],
    collections: [],
    departments: [],
    sensitivity_levels: [],
    file_types: [],
    compliance_policies: [],
    lifecycle_statuses: [],
    source_systems: [],
    encryption_methods: [],
    tags: [],
    ...overrides,
  };
}
