import type { RefObject } from "react";
import { IconFilter } from "@tabler/icons-react";

import type { SearchFiltersPayload } from "../../shared/api/types";
import { BindexIcon } from "../../shared/ui/BindexIcon";
import {
  filterOptions,
  getFilterValues,
  hasFilterValue,
  type ActiveFilterChip,
  type FilterFieldDefinition,
  type FilterFieldKey,
  type FilterOption,
} from "./searchFilterUtils";

type FilterChipsBarProps = {
  chips: ActiveFilterChip[];
  interpretationChips?: ActiveFilterChip[];
  definitions: FilterFieldDefinition[];
  selectedDefinition?: FilterFieldDefinition;
  selectedOptions: FilterOption[];
  draftField: FilterFieldKey;
  searchQuery: string;
  filterSource: "none" | "manual";
  isOpen: boolean;
  rootRef: RefObject<HTMLDivElement>;
  filters: SearchFiltersPayload;
  compact?: boolean;
  onDraftFieldChange: (field: FilterFieldKey) => void;
  onSearchQueryChange: (value: string) => void;
  onOpenChange: (isOpen: boolean) => void;
  onSelectValue: (value: string) => void;
  onSelectAllValues: () => void;
  onClearField: () => void;
  onRemove: (field: FilterFieldKey, value?: string) => void;
  onReset: () => void;
};

export function FilterChipsBar({
  chips,
  interpretationChips = [],
  definitions,
  selectedDefinition,
  selectedOptions,
  draftField,
  searchQuery,
  filterSource,
  isOpen,
  rootRef,
  filters,
  compact = false,
  onDraftFieldChange,
  onSearchQueryChange,
  onOpenChange,
  onSelectValue,
  onSelectAllValues,
  onClearField,
  onRemove,
  onReset,
}: FilterChipsBarProps) {
  const isSelectedFilterSearchable = selectedDefinition?.key !== "lifecycle_statuses";
  const filteredOptions = isSelectedFilterSearchable ? filterOptions(selectedOptions, searchQuery) : selectedOptions;
  const canAddFilters = definitions.length > 0;
  const hasChips = chips.length > 0;
  const hasInterpretationChips = interpretationChips.length > 0;
  const selectedCount = selectedDefinition ? getFilterValues(filters, selectedDefinition.key).length : 0;
  const allSelected = selectedOptions.length > 0 && selectedCount === selectedOptions.length;
  const sourceCopy = filterSource === "manual" ? "Filtros aplicados" : "Filtros opcionales";

  return (
    <div
      ref={rootRef}
      className={`${compact ? "mt-2 p-2" : "mt-3 p-3"} rounded-lg border border-bindex-border/70 bg-white shadow-[inset_0_0_0_1px_rgba(20,100,165,0.04)]`}
    >
      {hasInterpretationChips ? (
        <div className={`${compact ? "mb-1.5 px-2 py-1.5" : "mb-2 px-2.5 py-2"} flex flex-wrap items-center gap-x-2 gap-y-1.5 rounded-md border border-bindex-border/40 bg-bindex-light/35 max-sm:items-start`}>
          <div className="inline-flex h-6 shrink-0 items-center text-[11px] font-black text-bindex-navy">
            Señales detectadas
          </div>
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-1 text-[11px] font-semibold leading-4 text-bindex-grayText">
            {interpretationChips.slice(0, 5).map((chip) => (
              <span
                key={`intent:${chip.field}:${chip.value ?? "flag"}`}
                className="inline-flex max-w-full items-center overflow-hidden"
                title={`${chip.fieldLabel}: ${chip.valueLabel}`}
              >
                <span className="text-bindex-grayText/80">{chip.fieldLabel}</span>
                <span className="mx-1 text-bindex-grayText/45">/</span>
                <span className="min-w-0 truncate font-bold text-bindex-core/80">{chip.valueLabel}</span>
              </span>
            ))}
            {interpretationChips.length > 5 ? (
              <span className="font-bold text-bindex-grayText">
                +{interpretationChips.length - 5}
              </span>
            ) : null}
          </div>
          <span className="ml-auto shrink-0 text-[10.5px] font-semibold leading-4 text-bindex-grayText/70 max-sm:ml-0 max-sm:w-full">
            ranking, no filtros
          </span>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-2 max-sm:items-start">
        <div className="inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md border border-bindex-border bg-white px-2 text-[11px] font-semibold text-bindex-navy">
          <IconFilter aria-hidden="true" className="h-3.5 w-3.5 text-bindex-action" stroke={2} />
          {sourceCopy}
        </div>
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2 max-sm:order-3 max-sm:w-full max-sm:basis-full">
          {hasChips ? (
            chips.map((chip) => (
              <button
                key={`${chip.field}:${chip.value ?? "flag"}`}
                type="button"
                onClick={() => onRemove(chip.field, chip.value)}
                className="group inline-flex min-h-7 max-w-full items-center overflow-hidden rounded-md border border-bindex-border bg-white text-[11px] font-bold text-bindex-ink shadow-sm transition hover:border-bindex-sky hover:bg-bindex-sky/10 hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
                title={`Quitar ${chip.fieldLabel}: ${chip.valueLabel}`}
              >
                <span className="border-r border-bindex-border/70 px-2 py-1 text-bindex-grayText group-hover:border-bindex-sky/50">
                  {chip.fieldLabel}
                </span>
                <span className="min-w-0 truncate px-2 py-1">{chip.valueLabel}</span>
                <span className="px-1.5 py-1 text-bindex-grayText transition group-hover:text-bindex-core" aria-hidden="true">
                  x
                </span>
              </button>
            ))
          ) : (
            <span className="text-[11px] font-semibold leading-4 text-bindex-grayText">
              Acota resultados con catálogos.
            </span>
          )}
        </div>
        <button
          type="button"
          disabled={!canAddFilters}
          onClick={() => onOpenChange(!isOpen)}
          className={`inline-flex min-h-7 items-center gap-1.5 rounded-md border px-2 text-[11px] font-black transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 ${
            isOpen
              ? "border-bindex-sky bg-white text-bindex-core shadow-sm"
              : "border-bindex-sky/50 bg-white text-bindex-core hover:border-bindex-sky hover:bg-bindex-sky/10"
          } disabled:cursor-not-allowed disabled:border-bindex-border disabled:text-bindex-grayText`}
        >
          <span className="text-sm leading-none">+</span>
          Filtro
        </button>
        {filterSource === "manual" ? (
          <button
            type="button"
            onClick={onReset}
            className="inline-flex min-h-7 items-center rounded-md border border-bindex-border bg-white px-2 text-[11px] font-bold text-bindex-grayText transition hover:border-bindex-sky hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
          >
            Restablecer
          </button>
        ) : null}
      </div>

      {isOpen ? (
        <div className="mt-3 grid gap-3 border-t border-bindex-border pt-3">
          <div className="bindex-filter-rail flex gap-2 overflow-x-auto pb-1">
            {definitions.map((definition) => {
              const isSelected = definition.key === draftField;
              return (
                <button
                  key={definition.key}
                  type="button"
                  onClick={() => onDraftFieldChange(definition.key)}
                  className={`inline-flex h-8 shrink-0 items-center rounded-full border px-3 text-xs font-black transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 ${
                    isSelected
                      ? "border-bindex-sky bg-bindex-sky/10 text-bindex-core shadow-sm"
                      : "border-bindex-border bg-bindex-light text-bindex-grayText hover:border-bindex-sky hover:bg-white hover:text-bindex-core"
                  }`}
                >
                  {definition.label}
                </button>
              );
            })}
          </div>

          <div className="grid gap-3 lg:grid-cols-[minmax(0,220px)_minmax(0,1fr)]">
            <div className="rounded-lg border border-bindex-sky/35 bg-bindex-sky/10 px-3 py-3 text-bindex-navy">
              <p className="text-[11px] font-black uppercase tracking-normal text-bindex-core/70">Filtro activo</p>
              <p className="mt-1 text-sm font-black">{selectedDefinition?.label ?? "Filtro"}</p>
              <p className="mt-1 text-[11px] font-semibold leading-4 text-bindex-navy/75">
                {selectedDefinition?.description ?? "Acota resultados con valores del catálogo."}
              </p>
              <p className="mt-2 text-[11px] font-semibold leading-4 text-bindex-navy/65">
                {selectedOptions.length} valores disponibles · {selectedCount} seleccionados
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={allSelected || selectedOptions.length === 0}
                  onClick={onSelectAllValues}
                  className="inline-flex h-7 items-center rounded-md border border-bindex-sky/45 bg-white px-2 text-[11px] font-black text-bindex-core transition hover:border-bindex-sky hover:bg-bindex-sky/10 disabled:cursor-not-allowed disabled:opacity-45"
                >
                  Todos
                </button>
                <button
                  type="button"
                  disabled={selectedCount === 0}
                  onClick={onClearField}
                  className="inline-flex h-7 items-center rounded-md border border-bindex-sky/30 px-2 text-[11px] font-black text-bindex-core/70 transition hover:border-bindex-sky hover:bg-white hover:text-bindex-core disabled:cursor-not-allowed disabled:opacity-45"
                >
                  Ninguno
                </button>
              </div>
            </div>

            <div className="grid min-w-0 gap-2">
              {isSelectedFilterSearchable ? (
                <label className="relative block">
                  <BindexIcon
                    name="search"
                    className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-bindex-action"
                  />
                  <input
                    value={searchQuery}
                    onChange={(event) => onSearchQueryChange(event.target.value)}
                    placeholder={`Buscar ${selectedDefinition?.label.toLowerCase() ?? "valor"}...`}
                    className="h-9 w-full rounded-md border border-bindex-border bg-white pl-9 pr-3 text-xs font-bold text-bindex-ink outline-none transition placeholder:text-bindex-grayText/70 focus:border-bindex-sky focus:ring-2 focus:ring-bindex-sky/20"
                  />
                </label>
              ) : null}

              <div className="bindex-filter-values grid max-h-[184px] gap-2 overflow-y-auto pr-1 sm:grid-cols-2 xl:grid-cols-3">
                {filteredOptions.length > 0 ? (
                  filteredOptions.map((option) => {
                    const isSelected = hasFilterValue(filters, draftField, option.value);
                    return (
                      <button
                        key={option.value}
                        type="button"
                        onClick={() => onSelectValue(option.value)}
                        className={`group flex min-h-9 min-w-0 items-center gap-2 rounded-md border px-2.5 text-left text-xs font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 ${
                          isSelected
                            ? "border-bindex-sky bg-bindex-sky/10 text-bindex-core shadow-sm"
                            : "border-bindex-border bg-bindex-light text-bindex-ink hover:border-bindex-sky hover:bg-white hover:text-bindex-core"
                        }`}
                      >
                        <span
                          className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border transition ${
                            isSelected
                              ? "border-bindex-core bg-bindex-core"
                              : "border-bindex-border bg-white group-hover:border-bindex-sky"
                          }`}
                          aria-hidden="true"
                        >
                          {isSelected ? <span className="text-[10px] font-black leading-none text-white">✓</span> : null}
                        </span>
                        <span className="min-w-0 truncate">{option.label}</span>
                      </button>
                    );
                  })
                ) : (
                  <div className="rounded-md border border-dashed border-bindex-border bg-bindex-light px-3 py-4 text-xs font-semibold text-bindex-grayText sm:col-span-2 xl:col-span-3">
                    Sin coincidencias en este catálogo.
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
