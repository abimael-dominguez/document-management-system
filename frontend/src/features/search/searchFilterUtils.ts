import type { CatalogContext, SearchFiltersPayload } from "../../shared/api/types";

export type FilterFieldKey =
  | "source_systems"
  | "domains"
  | "sensitivity_levels"
  | "topics"
  | "file_types"
  | "collections"
  | "lifecycle_statuses"
  | "encryption_methods"
  | "compliance_policies"
  | "tags";

type SingularFilterFieldKey =
  | "source_system"
  | "domain"
  | "sensitivity_level"
  | "file_type"
  | "collection"
  | "lifecycle_status"
  | "encryption_method"
  | "compliance_policy";

export type FilterOption = {
  value: string;
  label: string;
};

export type FilterFieldDefinition = {
  key: FilterFieldKey;
  label: string;
  shortLabel: string;
  description: string;
  options: FilterOption[];
};

export type ActiveFilterChip = {
  field: FilterFieldKey;
  fieldLabel: string;
  value?: string;
  valueLabel: string;
};

export function buildFilterDefinitions(context?: CatalogContext): FilterFieldDefinition[] {
  if (!context) {
    return [];
  }
  const definitions: FilterFieldDefinition[] = [
    {
      key: "source_systems",
      label: "Origen",
      shortLabel: "Origen",
      description: "Sistema donde vive o nació el documento.",
      options: optionList(context.source_systems, formatCatalogCode),
    },
    {
      key: "domains",
      label: "Dominio",
      shortLabel: "Domain",
      description: "Área de negocio o producto al que pertenece.",
      options: context.domains.map((domain) => ({ value: domain.domain_id, label: domain.domain_name })),
    },
    {
      key: "sensitivity_levels",
      label: "Sensibilidad",
      shortLabel: "Sensitivity",
      description: "Clasificación de acceso y exposición del contenido.",
      options: optionList(context.sensitivity_levels),
    },
    {
      key: "topics",
      label: "Topic",
      shortLabel: "Topic",
      description: "Conceptos detectados por contenido o intención.",
      options: context.topics.map((topic) => ({
        value: topic.topic_id,
        label: topic.topic_name ?? topic.topic_id,
      })),
    },
    {
      key: "file_types",
      label: "Extensión",
      shortLabel: "Tipo",
      description: "Formato del archivo: PDF, TXT, XLSX, DOCX.",
      options: optionList(context.file_types ?? []),
    },
    {
      key: "collections",
      label: "Colección",
      shortLabel: "Collection",
      description: "Agrupación documental o repositorio lógico.",
      options: context.collections.map((collection) => ({
        value: collection.collection_id,
        label: collection.collection_name,
      })),
    },
    {
      key: "lifecycle_statuses",
      label: "Ciclo de vida",
      shortLabel: "Ciclo",
      description: "Vigencia documental: borrador, vigente o archivado.",
      options: lifecycleOptionList(context.lifecycle_statuses),
    },
    {
      key: "encryption_methods",
      label: "Protección",
      shortLabel: "Protección",
      description: "Método de cifrado o resguardo del recurso.",
      options: optionList(context.encryption_methods, formatCatalogCode),
    },
    {
      key: "compliance_policies",
      label: "Compliance",
      shortLabel: "Compliance",
      description: "Norma, política o marco regulatorio asociado.",
      options: optionList(context.compliance_policies),
    },
    {
      key: "tags",
      label: "Tag",
      shortLabel: "Tag",
      description: "Etiqueta operativa adicional, flexible y manual.",
      options: optionList(context.tags),
    },
  ];
  return definitions
    .filter((definition) => definition.options.length > 0)
    .sort((left, right) => left.label.localeCompare(right.label, "es", { sensitivity: "base" }));
}

export function buildActiveFilterChips(filters: SearchFiltersPayload, context?: CatalogContext): ActiveFilterChip[] {
  const definitions = buildFilterDefinitions(context);
  const definitionByKey = Object.fromEntries(
    definitions.map((definition) => [definition.key, definition]),
  ) as Partial<Record<FilterFieldKey, FilterFieldDefinition>>;
  const chips: ActiveFilterChip[] = [];
  addArrayChips(chips, definitionByKey.source_systems, [filters.source_system ?? "", ...(filters.source_systems ?? [])]);
  addArrayChips(chips, definitionByKey.domains, [filters.domain ?? "", ...(filters.domains ?? [])]);
  addArrayChips(chips, definitionByKey.sensitivity_levels, [
    filters.sensitivity_level ?? "",
    ...(filters.sensitivity_levels ?? []),
  ]);
  for (const topic of filters.topics ?? []) {
    addScalarChip(chips, definitionByKey.topics, topic);
  }
  addArrayChips(chips, definitionByKey.file_types, [filters.file_type ?? "", ...(filters.file_types ?? [])]);
  addArrayChips(chips, definitionByKey.collections, [filters.collection ?? "", ...(filters.collections ?? [])]);
  addArrayChips(chips, definitionByKey.lifecycle_statuses, [
    filters.lifecycle_status ?? "",
    ...(filters.lifecycle_statuses ?? []),
  ]);
  addArrayChips(chips, definitionByKey.encryption_methods, [
    filters.encryption_method ?? "",
    ...(filters.encryption_methods ?? []),
  ]);
  addArrayChips(chips, definitionByKey.compliance_policies, [
    filters.compliance_policy ?? "",
    ...(filters.compliance_policies ?? []),
  ]);
  for (const tag of filters.tags ?? []) {
    addScalarChip(chips, definitionByKey.tags, tag);
  }
  return chips;
}

export function addFilterToPayload(
  filters: SearchFiltersPayload,
  field: FilterFieldKey,
  value: string,
): SearchFiltersPayload {
  const values = dedupeFilterValues([...getFilterValues(filters, field), value]);
  return withFilterValues(filters, field, values);
}

export function hasFilterValue(filters: SearchFiltersPayload, field: FilterFieldKey, value: string) {
  return getFilterValues(filters, field).includes(value);
}

export function removeFilterFromPayload(
  filters: SearchFiltersPayload,
  field: FilterFieldKey,
  value?: string,
): SearchFiltersPayload {
  const nextValues = value ? getFilterValues(filters, field).filter((item) => item !== value) : [];
  return withFilterValues(filters, field, nextValues);
}

export function getFilterValues(filters: SearchFiltersPayload, field: FilterFieldKey): string[] {
  const values = filters[field];
  const singularField = singularFilterFieldByKey[field];
  const singularValue = singularField ? filters[singularField] : undefined;
  return dedupeFilterValues([
    typeof singularValue === "string" ? singularValue : "",
    ...(Array.isArray(values) ? values : []),
  ]);
}

export function withFilterValues(
  filters: SearchFiltersPayload,
  field: FilterFieldKey,
  values: string[],
): SearchFiltersPayload {
  const next: SearchFiltersPayload = { ...filters };
  const nextValues = dedupeFilterValues(values);
  const singularField = singularFilterFieldByKey[field];
  if (nextValues.length === 0) {
    delete next[field];
    if (singularField) {
      delete next[singularField];
    }
    return next;
  }
  next[field] = nextValues;
  if (singularField) {
    next[singularField] = nextValues[0];
  }
  return next;
}

export function filterOptions(options: FilterOption[], query: string) {
  const normalizedQuery = normalizeFilterText(query);
  if (!normalizedQuery) {
    return options;
  }
  return options.filter((option) => {
    const label = normalizeFilterText(option.label);
    const value = normalizeFilterText(option.value);
    return label.includes(normalizedQuery) || value.includes(normalizedQuery);
  });
}

function addArrayChips(chips: ActiveFilterChip[], definition: FilterFieldDefinition | undefined, values: string[]) {
  for (const value of dedupeFilterValues(values)) {
    addScalarChip(chips, definition, value);
  }
}

function addScalarChip(chips: ActiveFilterChip[], definition?: FilterFieldDefinition, value?: string | null) {
  if (!definition || !value) {
    return;
  }
  chips.push({
    field: definition.key,
    fieldLabel: definition.shortLabel,
    value,
    valueLabel: definition.options.find((option) => option.value === value)?.label ?? formatCatalogCode(value),
  });
}

const singularFilterFieldByKey: Partial<Record<FilterFieldKey, SingularFilterFieldKey>> = {
  source_systems: "source_system",
  domains: "domain",
  sensitivity_levels: "sensitivity_level",
  file_types: "file_type",
  collections: "collection",
  lifecycle_statuses: "lifecycle_status",
  encryption_methods: "encryption_method",
  compliance_policies: "compliance_policy",
};

function optionList(values: string[], labelFormatter: (value: string) => string = (value) => value): FilterOption[] {
  return dedupeFilterValues(values).map((value) => ({ value, label: labelFormatter(value) }));
}

const lifecycleStatusOrder = [
  "DRAFT",
  "IN_REVIEW",
  "CURRENT",
  "SUPERSEDED",
  "ARCHIVED",
  "PENDING_DELETION",
  "DELETED",
];

const lifecycleStatusLabels: Record<string, string> = {
  DRAFT: "Draft",
  IN_REVIEW: "In Review",
  CURRENT: "Current",
  SUPERSEDED: "Superseded",
  ARCHIVED: "Archived",
  PENDING_DELETION: "Pending Deletion",
  DELETED: "Deleted",
};

function lifecycleOptionList(values: string[]): FilterOption[] {
  return optionList(values, formatLifecycleStatus).sort((left, right) => {
    const leftRank = lifecycleStatusRank(left.value);
    const rightRank = lifecycleStatusRank(right.value);
    if (leftRank !== rightRank) {
      return leftRank - rightRank;
    }
    return left.label.localeCompare(right.label, "es", { sensitivity: "base" });
  });
}

function lifecycleStatusRank(value: string) {
  const index = lifecycleStatusOrder.indexOf(normalizeCatalogKey(value));
  return index === -1 ? Number.MAX_SAFE_INTEGER : index;
}

function formatLifecycleStatus(value: string) {
  return lifecycleStatusLabels[normalizeCatalogKey(value)] ?? formatCatalogCode(value);
}

function dedupeFilterValues(values: string[]) {
  const deduped: string[] = [];
  for (const value of values) {
    const normalized = value.trim();
    if (normalized && !deduped.includes(normalized)) {
      deduped.push(normalized);
    }
  }
  return deduped;
}

function normalizeFilterText(value: string) {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function normalizeCatalogKey(value: string) {
  return value.trim().replace(/[\s-]+/g, "_").toUpperCase();
}

function formatCatalogCode(value: string) {
  if (!value) {
    return "";
  }
  if (/^[A-Z0-9]{2,5}$/.test(value)) {
    return value;
  }
  return value
    .split("_")
    .filter(Boolean)
    .map((part) => `${part.slice(0, 1).toUpperCase()}${part.slice(1).toLowerCase()}`)
    .join(" ");
}
