import {
  IconBook2,
  IconBriefcase,
  IconBulb,
  IconChartPie,
  IconHierarchy,
  IconRoute,
  IconShieldLock,
  IconSparkles,
  IconTopologyComplex,
  type Icon as TablerIcon,
} from "@tabler/icons-react";
import {
  FormEvent,
  KeyboardEvent as ReactKeyboardEvent,
  type RefObject,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Glasses, Plus } from "lucide-react";

import { getSearchAutocomplete } from "../../shared/api/bindexApi";
import type {
  AutocompleteSuggestion,
  CatalogContext,
  SearchFiltersPayload,
  SynthesisMode,
} from "../../shared/api/types";
import {
  demoPromptGroupsForMode,
  searchModeOptions,
  synthesisModeOptions,
  type SearchModeLevel,
  type SuggestedPrompt,
  type SuggestedPromptCategory,
} from "../../domain/search";
import { BindexMark } from "../../shared/ui/BindexMark";
import { BindexIcon, type BindexIconName } from "../../shared/ui/BindexIcon";
import { StopIcon } from "../../shared/ui/StopIcon";
import { FilterChipsBar } from "./FilterChipsBar";
import {
  addFilterToPayload,
  buildActiveFilterChips,
  buildFilterDefinitions,
  hasFilterValue,
  removeFilterFromPayload,
  withFilterValues,
  type FilterFieldDefinition,
  type FilterFieldKey,
} from "./searchFilterUtils";

type SearchCommandProps = {
  prompt: string;
  onPromptChange: (value: string) => void;
  onCancelSearch: () => void;
  onSubmit: () => void;
  personId: string;
  searchModeLevel: SearchModeLevel;
  onSearchModeLevelChange: (value: SearchModeLevel) => void;
  synthesisMode: SynthesisMode;
  onSynthesisModeChange: (value: SynthesisMode) => void;
  isSearching: boolean;
  context?: CatalogContext;
  backendStatus: "online" | "offline" | "checking";
  hasSearched?: boolean;
  hasSynthesisResponse?: boolean;
  filters?: SearchFiltersPayload;
  interpretationFilters?: SearchFiltersPayload;
  filterSource?: "none" | "manual";
  onFiltersChange: (filters: SearchFiltersPayload, mode: "merge" | "replace") => void;
  onResetFilters: () => void;
};

export function SearchCommand({
  prompt,
  onPromptChange,
  onCancelSearch,
  onSubmit,
  personId,
  searchModeLevel,
  onSearchModeLevelChange,
  synthesisMode,
  onSynthesisModeChange,
  isSearching,
  context,
  backendStatus,
  hasSearched = false,
  hasSynthesisResponse = false,
  filters = {},
  interpretationFilters = {},
  filterSource = "none",
  onFiltersChange,
  onResetFilters,
}: SearchCommandProps) {
  const [isDemoPromptOpen, setIsDemoPromptOpen] = useState(false);
  const [isSearchModeOpen, setIsSearchModeOpen] = useState(false);
  const [isOutputLensOpen, setIsOutputLensOpen] = useState(false);
  const [isFilterEditorOpen, setIsFilterEditorOpen] = useState(false);
  const [isPromptExpanded, setIsPromptExpanded] = useState(false);
  const [filterDraftField, setFilterDraftField] = useState<FilterFieldKey>("lifecycle_statuses");
  const [filterSearchQuery, setFilterSearchQuery] = useState("");
  const [autocompleteSuggestions, setAutocompleteSuggestions] = useState<AutocompleteSuggestion[]>([]);
  const [isAutocompleteOpen, setIsAutocompleteOpen] = useState(false);
  const [isAutocompleteLoading, setIsAutocompleteLoading] = useState(false);
  const [isPromptFocused, setIsPromptFocused] = useState(false);
  const [suppressedAutocompletePrompt, setSuppressedAutocompletePrompt] = useState("");
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const demoPromptRootRef = useRef<HTMLDivElement | null>(null);
  const searchModeChipRootRef = useRef<HTMLDivElement | null>(null);
  const outputLensRootRef = useRef<HTMLDivElement | null>(null);
  const filterEditorRootRef = useRef<HTMLDivElement | null>(null);
  const autocompleteRootRef = useRef<HTMLDivElement | null>(null);
  const activeSearchMode = searchModeOptions.find((option) => option.id === searchModeLevel) ?? searchModeOptions[0];
  const activeSynthesisMode =
    synthesisModeOptions.find((option) => option.id === synthesisMode) ?? synthesisModeOptions[0];
  const activePromptGroups = demoPromptGroupsForMode(searchModeLevel, synthesisMode);
  const isLevel3 = searchModeLevel === "level_3";
  const isCollapsedLevel3 = isLevel3 && hasSynthesisResponse && !isPromptExpanded && !isSearching;
  const isCompactLevel3 = isLevel3 && hasSearched;
  const promptVisualRows = useMemo(() => estimatePromptRows(prompt), [prompt]);
  const compactPromptRows = Math.min(5, Math.max(isLevel3 ? 3 : 2, promptVisualRows));
  const composerRows = isLevel3 ? (hasSearched ? compactPromptRows : 8) : hasSearched ? compactPromptRows : 3;
  const filterDefinitions = useMemo(() => buildFilterDefinitions(context), [context]);
  const activeFilterChips = useMemo(() => buildActiveFilterChips(filters, context), [context, filters]);
  const interpretationChips = useMemo(
    () => buildActiveFilterChips(interpretationFilters, context),
    [context, interpretationFilters],
  );
  const selectedFilterDefinition =
    filterDefinitions.find((definition) => definition.key === filterDraftField) ?? filterDefinitions[0];
  const selectedFilterOptions = selectedFilterDefinition?.options ?? [];
  const shouldShowFilterBar =
    !isCollapsedLevel3 || activeFilterChips.length > 0 || interpretationChips.length > 0 || isFilterEditorOpen;

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        inputRef.current?.focus();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  useEffect(() => {
    if (!isDemoPromptOpen && !isSearchModeOpen && !isOutputLensOpen && !isFilterEditorOpen && !isAutocompleteOpen) {
      return undefined;
    }

    function handlePointerDown(event: PointerEvent) {
      const target = event.target as Node | null;
      const isInsideDemoPrompt = Boolean(target && demoPromptRootRef.current?.contains(target));
      const isInsideSearchMode = Boolean(target && searchModeChipRootRef.current?.contains(target));
      const isInsideOutputLens = Boolean(target && outputLensRootRef.current?.contains(target));
      const isInsideFilterEditor = Boolean(target && filterEditorRootRef.current?.contains(target));
      const isInsideAutocomplete = Boolean(target && autocompleteRootRef.current?.contains(target));

      if (!isInsideDemoPrompt) {
        setIsDemoPromptOpen(false);
      }
      if (!isInsideSearchMode) {
        setIsSearchModeOpen(false);
      }
      if (!isInsideOutputLens) {
        setIsOutputLensOpen(false);
      }
      if (!isInsideFilterEditor) {
        setIsFilterEditorOpen(false);
      }
      if (!isInsideAutocomplete) {
        setIsAutocompleteOpen(false);
      }
    }

    document.addEventListener("pointerdown", handlePointerDown);
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, [isAutocompleteOpen, isDemoPromptOpen, isFilterEditorOpen, isOutputLensOpen, isSearchModeOpen]);

  useEffect(() => {
    const query = prompt.trim();
    if (!isPromptFocused || query.length < 2 || isSearching || isCollapsedLevel3 || query === suppressedAutocompletePrompt) {
      setAutocompleteSuggestions([]);
      setIsAutocompleteOpen(false);
      setIsAutocompleteLoading(false);
      return undefined;
    }

    const localSuggestions = buildCatalogAutocompleteSuggestions(filterDefinitions, query, 6);
    setAutocompleteSuggestions(localSuggestions);
    setIsAutocompleteOpen(localSuggestions.length > 0);
    setIsAutocompleteLoading(true);

    if (query.length < 4) {
      setIsAutocompleteLoading(false);
      return undefined;
    }

    const abortController = new AbortController();
    const timeoutId = window.setTimeout(() => {
      getSearchAutocomplete(query, personId, abortController.signal)
        .then((response) => {
          if (abortController.signal.aborted) {
            return;
          }
          const mergedSuggestions = mergeAutocompleteSuggestions(localSuggestions, response.suggestions);
          setAutocompleteSuggestions(mergedSuggestions);
          setIsAutocompleteOpen(mergedSuggestions.length > 0);
        })
        .catch(() => {
          if (!abortController.signal.aborted) {
            setAutocompleteSuggestions(localSuggestions);
            setIsAutocompleteOpen(localSuggestions.length > 0);
          }
        })
        .finally(() => {
          if (!abortController.signal.aborted) {
            setIsAutocompleteLoading(false);
          }
        });
    }, 650);

    return () => {
      window.clearTimeout(timeoutId);
      abortController.abort();
    };
  }, [filterDefinitions, isCollapsedLevel3, isPromptFocused, isSearching, personId, prompt, suppressedAutocompletePrompt]);

  useEffect(() => {
    if (filterDefinitions.length === 0) {
      return;
    }
    if (!filterDefinitions.some((definition) => definition.key === filterDraftField)) {
      setFilterDraftField(filterDefinitions[0].key);
    }
  }, [filterDefinitions, filterDraftField]);

  useEffect(() => {
    if (!isLevel3 || !hasSynthesisResponse) {
      setIsPromptExpanded(false);
    }
  }, [hasSynthesisResponse, isLevel3]);

  function submitSearch() {
    if (!prompt.trim() || isSearching) {
      return;
    }
    setAutocompleteSuggestions([]);
    setIsAutocompleteOpen(false);
    setIsAutocompleteLoading(false);
    setIsPromptFocused(false);
    if (isLevel3) {
      setIsPromptExpanded(false);
    }
    onSubmit();
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    submitSearch();
  }

  function handlePromptChange(value: string) {
    setSuppressedAutocompletePrompt("");
    onPromptChange(value);
  }

  function handleComposerKeyDown(event: ReactKeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) {
      return;
    }
    event.preventDefault();
    submitSearch();
  }

  function selectPrompt(text: string) {
    setSuppressedAutocompletePrompt(text.trim());
    setAutocompleteSuggestions([]);
    setIsAutocompleteOpen(false);
    setIsAutocompleteLoading(false);
    onPromptChange(text);
    requestAnimationFrame(() => {
      const input = inputRef.current;
      if (!input) {
        return;
      }
      input.focus();
      input.setSelectionRange(text.length, text.length);
    });
  }

  function selectFilterField(field: FilterFieldKey) {
    setFilterDraftField(field);
    setFilterSearchQuery("");
  }

  function selectFilterValue(value: string) {
    if (!selectedFilterDefinition || !value) {
      return;
    }
    const nextFilters = hasFilterValue(filters, selectedFilterDefinition.key, value)
      ? removeFilterFromPayload(filters, selectedFilterDefinition.key, value)
      : addFilterToPayload(filters, selectedFilterDefinition.key, value);
    onFiltersChange(nextFilters, "merge");
    setFilterSearchQuery("");
  }

  function selectAutocompleteSuggestion(suggestion: AutocompleteSuggestion) {
    setAutocompleteSuggestions([]);
    setIsAutocompleteOpen(false);
    setIsAutocompleteLoading(false);
    if (suggestion.kind === "document") {
      const insertion = insertAutocompleteText(prompt, suggestion.value || suggestion.label, inputRef.current);
      const nextPrompt = insertion.prompt;
      setSuppressedAutocompletePrompt(nextPrompt.trim());
      onPromptChange(nextPrompt);
      requestAnimationFrame(() => {
        inputRef.current?.focus();
        inputRef.current?.setSelectionRange(insertion.caret, insertion.caret);
      });
      return;
    }

    if (suggestion.filter_field && isFilterFieldKey(suggestion.filter_field)) {
      const nextFilters = addFilterToPayload(filters, suggestion.filter_field, suggestion.value);
      setSuppressedAutocompletePrompt(prompt.trim());
      onFiltersChange(nextFilters, "merge");
      requestAnimationFrame(() => inputRef.current?.focus());
      return;
    }

    const nextPrompt = suggestion.label;
    setSuppressedAutocompletePrompt(nextPrompt.trim());
    onPromptChange(nextPrompt);
    requestAnimationFrame(() => {
      inputRef.current?.focus();
      inputRef.current?.setSelectionRange(nextPrompt.length, nextPrompt.length);
    });
  }

  function selectAllFilterValues() {
    if (!selectedFilterDefinition) {
      return;
    }
    const values = selectedFilterOptions.map((option) => option.value);
    onFiltersChange(withFilterValues(filters, selectedFilterDefinition.key, values), "merge");
    setFilterSearchQuery("");
  }

  function clearSelectedFilterValues() {
    if (!selectedFilterDefinition) {
      return;
    }
    onFiltersChange(withFilterValues(filters, selectedFilterDefinition.key, []), "replace");
    setFilterSearchQuery("");
  }

  function removeFilter(field: FilterFieldKey, value?: string) {
    onFiltersChange(removeFilterFromPayload(filters, field, value), "replace");
  }

  return (
    <section
      data-tour-id="search-command"
      className={`min-w-0 rounded-lg border border-bindex-border bg-white shadow-command transition-all ${
        isCompactLevel3 ? "p-3" : hasSearched ? "p-4" : "p-5"
      }`}
    >
      <div className={`${isCompactLevel3 ? "mb-1.5" : hasSearched ? "mb-2" : "mb-3"} flex items-center justify-between gap-3`}>
        <div className="flex min-w-0 items-center gap-2 text-sm font-semibold text-bindex-navy">
          <span className={`bindex-command-icon ${backendStatus === "online" ? "bindex-command-icon--live" : ""}`}>
            <BindexIcon name="ai" className="h-4 w-4 text-bindex-action" />
          </span>
          <span className="truncate">Discovery Command</span>
        </div>
        <div className="ml-auto flex shrink-0 items-center justify-end gap-2 text-xs text-bindex-grayText">
          {isSearching ? (
            <span className="bg-[linear-gradient(105deg,#767676_0%,#767676_36%,#072146_50%,#767676_64%,#767676_100%)] bg-[length:220%_100%] bg-clip-text text-xs font-semibold text-transparent animate-bindex-thinking">
              Thinking...
            </span>
          ) : null}
        </div>
      </div>

      {isCollapsedLevel3 ? (
        <div
          className="grid gap-2 rounded-lg border border-bindex-border bg-white px-3 py-2.5 shadow-sm"
          data-tour-id="search-prompt-collapsed"
        >
          <div className="flex flex-wrap items-center gap-2.5">
            <div ref={demoPromptRootRef} className="relative shrink-0">
              <button
                type="button"
                data-tour-id="search-mode-button"
                onClick={() => {
                  setIsDemoPromptOpen((current) => !current);
                  setIsSearchModeOpen(false);
                  setIsOutputLensOpen(false);
                }}
                className={`inline-flex h-8 w-8 items-center justify-center rounded-full border text-lg font-medium leading-none shadow-sm transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/30 ${
                  isDemoPromptOpen
                    ? "border-bindex-sky bg-bindex-sky/10 text-bindex-core"
                    : "border-bindex-border bg-white text-bindex-grayText hover:border-bindex-sky/60 hover:bg-bindex-light hover:text-bindex-core"
                }`}
                aria-expanded={isDemoPromptOpen}
                aria-label="Demo prompts"
                title="Demo prompts"
              >
                <Plus className="h-4 w-4 stroke-[2.2]" aria-hidden="true" />
              </button>
              {isDemoPromptOpen ? (
                <DemoPromptsPopover
                  anchorRef={demoPromptRootRef}
                  demoPromptGroups={activePromptGroups}
                  onDemoPromptSelect={(demoPrompt) => {
                    if (demoPrompt.synthesisMode) {
                      onSynthesisModeChange(demoPrompt.synthesisMode);
                    }
                    selectPrompt(demoPrompt.text);
                    setIsDemoPromptOpen(false);
                  }}
                />
              ) : null}
            </div>

            <div className="min-w-[180px] flex-1">
              <div className="text-[10px] font-black uppercase tracking-wide text-bindex-grayText">Prompt</div>
              <p className="line-clamp-2 text-sm font-bold leading-5 text-bindex-ink">{prompt}</p>
            </div>

            <div className="flex min-w-0 flex-wrap items-center gap-2 max-sm:w-full">
              <div ref={searchModeChipRootRef} className="relative max-sm:flex-1">
                <button
                  type="button"
                  onClick={() => {
                    setIsDemoPromptOpen(false);
                    setIsOutputLensOpen(false);
                    setIsSearchModeOpen((current) => !current);
                  }}
                  className={`${composerModeChipClassName} max-sm:w-full max-sm:justify-center`}
                >
                  <DiscoveryModeIcon level={searchModeLevel} className="h-[18px] w-[18px] shrink-0 text-bindex-core" />
                  <span>{activeSearchMode.shortLabel}</span>
                </button>
                {isSearchModeOpen ? (
                  <SearchModePopover
                    anchorRef={searchModeChipRootRef}
                    value={searchModeLevel}
                    onChange={(level) => {
                      onSearchModeLevelChange(level);
                      setIsSearchModeOpen(false);
                    }}
                  />
                ) : null}
              </div>
              <div ref={outputLensRootRef} className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setIsDemoPromptOpen(false);
                    setIsSearchModeOpen(false);
                    setIsOutputLensOpen((current) => !current);
                  }}
                  className={`${composerModeChipClassName} max-w-[190px] max-sm:flex-1 max-sm:justify-center`}
                  title={activeSynthesisMode.label}
                  aria-haspopup="listbox"
                  aria-expanded={isOutputLensOpen}
                >
                  <SynthesisModeIcon mode={synthesisMode} className="h-4 w-4 shrink-0 text-bindex-core" />
                  <span className="truncate">{activeSynthesisMode.label}</span>
                </button>
                {isOutputLensOpen ? (
                  <OutputLensPopover
                    anchorRef={outputLensRootRef}
                    activeDiscoveryMode={activeSynthesisMode}
                    onSynthesisModeChange={(nextMode) => {
                      onSynthesisModeChange(nextMode);
                      setIsOutputLensOpen(false);
                    }}
                    synthesisMode={synthesisMode}
                  />
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => {
                  setIsPromptExpanded(true);
                  requestAnimationFrame(() => inputRef.current?.focus());
                }}
                className="inline-flex h-7 items-center rounded-md border border-bindex-sky/50 bg-white px-3 text-[11px] font-black text-bindex-core transition hover:border-bindex-sky hover:bg-bindex-sky/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
              >
                Editar
              </button>
            </div>
          </div>
        </div>
      ) : (
        <form className="grid gap-3" onSubmit={handleSubmit}>
          <div
            className="relative rounded-lg border border-bindex-border bg-white shadow-sm transition focus-within:border-bindex-sky focus-within:ring-2 focus-within:ring-bindex-sky/20"
          >
            <div className="relative">
              <BindexIcon
                name="search"
                className={`pointer-events-none absolute left-4 h-5 w-5 text-bindex-action ${
                  hasSearched ? "top-3.5" : "top-4"
                }`}
              />
              <textarea
                ref={inputRef}
                data-tour-id="search-prompt"
                value={prompt}
                onChange={(event) => handlePromptChange(event.target.value)}
                onFocus={() => {
                  setIsPromptFocused(true);
                  if (autocompleteSuggestions.length > 0) {
                    setIsAutocompleteOpen(true);
                  }
                }}
                onBlur={() => {
                  window.setTimeout(() => {
                    if (autocompleteRootRef.current?.contains(document.activeElement)) {
                      return;
                    }
                    setIsPromptFocused(false);
                    setIsAutocompleteOpen(false);
                  }, 120);
                }}
                onKeyDown={handleComposerKeyDown}
                rows={composerRows}
                placeholder={
                  isLevel3
                    ? "Describe el memo que necesitas: objetivo, audiencia, decisión a tomar y foco de análisis..."
                    : "Explora conocimiento: documentos, conteos, dominios, sensibilidad, tipos de archivo o recomendaciones..."
                }
                className={`w-full resize-none bg-transparent pl-12 text-[15px] font-medium leading-6 text-bindex-ink outline-none ${
                  isLevel3
                    ? hasSearched
                      ? "min-h-[106px] py-3 pr-4"
                      : "min-h-[236px] py-4 pr-4"
                    : hasSearched
                      ? "min-h-[50px] py-3 pr-4 max-sm:min-h-[82px]"
                      : "min-h-[132px] py-4 pr-4 max-sm:min-h-[152px]"
                }`}
              />
              {isAutocompleteOpen && autocompleteSuggestions.length > 0 ? (
                <AutocompleteDropdown
                  rootRef={autocompleteRootRef}
                  suggestions={autocompleteSuggestions}
                  isLoading={isAutocompleteLoading}
                  onSelect={selectAutocompleteSuggestion}
                />
              ) : null}
            </div>

            <div className="flex flex-wrap items-center gap-2.5 border-t border-white bg-white px-3 py-2.5 max-sm:items-center">
              <div ref={demoPromptRootRef} className="relative">
                <button
                  type="button"
                  data-tour-id="search-mode-button"
                  onClick={() => {
                    setIsDemoPromptOpen((current) => !current);
                    setIsSearchModeOpen(false);
                    setIsOutputLensOpen(false);
                  }}
                  className={`inline-flex h-9 w-9 items-center justify-center rounded-full border text-lg font-medium leading-none shadow-sm transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/30 ${
                    isDemoPromptOpen
                      ? "border-bindex-sky bg-bindex-sky/10 text-bindex-core"
                      : "border-bindex-border bg-white text-bindex-grayText hover:border-bindex-sky/60 hover:bg-bindex-light hover:text-bindex-core"
                  }`}
                  aria-expanded={isDemoPromptOpen}
                  aria-label="Demo prompts"
                  title="Demo prompts"
                >
                  <Plus className="h-4 w-4 stroke-[2.2]" aria-hidden="true" />
                </button>
                {isDemoPromptOpen ? (
                  <DemoPromptsPopover
                    anchorRef={demoPromptRootRef}
                    demoPromptGroups={activePromptGroups}
                    onDemoPromptSelect={(demoPrompt) => {
                      if (demoPrompt.synthesisMode) {
                        onSynthesisModeChange(demoPrompt.synthesisMode);
                      }
                      selectPrompt(demoPrompt.text);
                      setIsDemoPromptOpen(false);
                    }}
                  />
                ) : null}
              </div>
              <div className="ml-0 flex min-w-0 flex-1 flex-wrap items-center justify-end gap-2 sm:ml-auto sm:flex-none sm:flex-nowrap sm:gap-3 max-sm:justify-between">
                <div ref={searchModeChipRootRef} className="hidden max-sm:block xl:block max-sm:max-w-[calc(100%-3rem)] max-sm:flex-1">
                  <button
                    type="button"
                    onClick={() => {
                      setIsDemoPromptOpen(false);
                      setIsOutputLensOpen(false);
                      setIsSearchModeOpen((current) => !current);
                    }}
                    className={`${composerModeChipClassName} max-sm:w-full max-sm:justify-center`}
                    >
                      <DiscoveryModeIcon level={searchModeLevel} className="h-[18px] w-[18px] shrink-0 text-bindex-core" />
                      <span className="truncate">{activeSearchMode.label}</span>
                    </button>
                    {isSearchModeOpen ? (
                      <SearchModePopover
                        anchorRef={searchModeChipRootRef}
                        value={searchModeLevel}
                        onChange={(level) => {
                          onSearchModeLevelChange(level);
                          setIsSearchModeOpen(false);
                        }}
                      />
                    ) : null}
                  </div>
                {isLevel3 ? (
                  <div ref={outputLensRootRef} className="relative max-w-[160px] sm:max-w-[200px]">
                    <button
                      type="button"
                      onClick={() => {
                        setIsDemoPromptOpen(false);
                        setIsSearchModeOpen(false);
                        setIsOutputLensOpen((current) => !current);
                      }}
                      className={composerModeChipClassName}
                      title={activeSynthesisMode.label}
                      aria-haspopup="listbox"
                      aria-expanded={isOutputLensOpen}
                    >
                      <SynthesisModeIcon mode={synthesisMode} className="h-4 w-4 shrink-0 text-bindex-core" />
                      <span className="truncate">{activeSynthesisMode.label}</span>
                    </button>
                    {isOutputLensOpen ? (
                      <OutputLensPopover
                        anchorRef={outputLensRootRef}
                        activeDiscoveryMode={activeSynthesisMode}
                        onSynthesisModeChange={(nextMode) => {
                          onSynthesisModeChange(nextMode);
                          setIsOutputLensOpen(false);
                        }}
                        synthesisMode={synthesisMode}
                      />
                    ) : null}
                  </div>
                ) : null}
                <button
                  type={isSearching ? "button" : "submit"}
                  data-tour-id="search-submit"
                  title={isSearching ? "Detener consulta" : "Ejecutar consulta"}
                  onClick={isSearching ? onCancelSearch : undefined}
                  disabled={!prompt.trim() && !isSearching}
                  className="bindex-submit-action inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-bindex-core/10 bg-bindex-navy text-white shadow-sm transition hover:bg-bindex-core hover:shadow-md active:scale-95 disabled:cursor-not-allowed disabled:border-bindex-border disabled:bg-bindex-light disabled:text-bindex-grayText disabled:shadow-none"
                >
                  {isSearching ? (
                    <>
                      <span className="bindex-submit-mark relative flex h-8 w-8 items-center justify-center overflow-hidden">
                        <BindexMark className="h-[24px] w-[24px] animate-bindex-mark bindex-mark-emphasis opacity-90" />
                      </span>
                      <StopIcon className="bindex-submit-stop h-3.5 w-3.5" />
                    </>
                  ) : (
                    <BindexMark className="h-[24px] w-[24px] bindex-mark-emphasis opacity-90" />
                  )}
                  <span className="sr-only">{isSearching ? "Detener consulta" : "Ejecutar consulta"}</span>
                </button>
              </div>
            </div>
          </div>
        </form>
      )}

      {shouldShowFilterBar ? (
        <FilterChipsBar
          chips={activeFilterChips}
          interpretationChips={interpretationChips}
          definitions={filterDefinitions}
          selectedDefinition={selectedFilterDefinition}
          selectedOptions={selectedFilterOptions}
          draftField={filterDraftField}
          searchQuery={filterSearchQuery}
          filterSource={filterSource}
          isOpen={isFilterEditorOpen}
          rootRef={filterEditorRootRef}
          filters={filters}
          compact={isCompactLevel3}
          onDraftFieldChange={selectFilterField}
          onSearchQueryChange={setFilterSearchQuery}
          onOpenChange={(isOpen) => {
            setIsSearchModeOpen(false);
            setFilterSearchQuery("");
            setIsFilterEditorOpen(isOpen);
          }}
          onSelectValue={selectFilterValue}
          onSelectAllValues={selectAllFilterValues}
          onClearField={clearSelectedFilterValues}
          onRemove={removeFilter}
          onReset={onResetFilters}
        />
      ) : null}

      {context && !hasSearched ? (
        <div className="mt-4 grid grid-cols-2 gap-2 border-t border-bindex-border pt-3 text-xs text-bindex-grayText md:grid-cols-4">
          <span>
            <b className="text-bindex-ink">{context.domains.length}</b> dominios
          </span>
          <span>
            <b className="text-bindex-ink">{context.topics.length}</b> tópicos
          </span>
          <span>
            <b className="text-bindex-ink">{context.collections.length}</b> colecciones
          </span>
          <span>
            <b className="text-bindex-ink">{context.sensitivity_levels.length}</b> niveles
          </span>
        </div>
      ) : null}
    </section>
  );
}

function AutocompleteDropdown({
  isLoading,
  onSelect,
  rootRef,
  suggestions,
}: {
  isLoading: boolean;
  onSelect: (suggestion: AutocompleteSuggestion) => void;
  rootRef: RefObject<HTMLDivElement>;
  suggestions: AutocompleteSuggestion[];
}) {
  return (
    <div
      ref={rootRef}
      className="absolute left-2 right-2 top-[calc(100%+2px)] z-40 overflow-hidden rounded-lg border border-bindex-border bg-white p-0.5 text-left shadow-[0_8px_22px_rgba(7,33,70,0.09)] sm:left-10 sm:right-auto sm:w-[min(380px,calc(100%-3.5rem))]"
      data-tour-id="search-autocomplete"
    >
      <div className="sr-only">
        Sugerencias
        {isLoading ? (
          <span> actualizando</span>
        ) : null}
      </div>
      <div className="grid max-h-[176px] gap-px overflow-y-auto">
        {suggestions.slice(0, 4).map((suggestion) => (
          <button
            key={`${suggestion.kind}-${suggestion.value}-${suggestion.doc_id ?? ""}`}
            type="button"
            onClick={() => onSelect(suggestion)}
            className="grid grid-cols-[20px_minmax(0,1fr)] items-center gap-2 rounded-md px-2 py-1.5 text-left text-bindex-ink transition hover:bg-bindex-light hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 max-sm:py-2"
          >
            <span className="flex h-5 w-5 items-center justify-center rounded-md bg-bindex-sky/10 text-bindex-action">
              <BindexIcon name={autocompleteIconName(suggestion.kind)} className="h-3 w-3" />
            </span>
            <span className="min-w-0">
              <span className="block truncate text-xs font-bold">{suggestion.label}</span>
              <span className="block truncate text-[10.5px] font-semibold text-bindex-grayText">
                {autocompleteSecondaryText(suggestion)}
              </span>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

function autocompleteIconName(kind: AutocompleteSuggestion["kind"]): BindexIconName {
  const iconByKind: Record<AutocompleteSuggestion["kind"], BindexIconName> = {
    collection: "folder",
    compliance: "sign-and-review",
    document: "document",
    domain: "folder",
    file_type: "document",
    lifecycle: "update",
    sensitivity: "privacy-and-data",
    source: "database",
    tag: "hashtag",
    topic: "hashtag",
  };
  return iconByKind[kind];
}

function autocompleteSecondaryText(suggestion: AutocompleteSuggestion) {
  if (suggestion.kind === "document") {
    return suggestion.doc_id ? `Documento autorizado · ${suggestion.doc_id}` : "Documento autorizado";
  }
  return `${autocompleteKindLabel(suggestion.kind)} · ${suggestion.value}`;
}

function autocompleteKindLabel(kind: AutocompleteSuggestion["kind"]) {
  const labelByKind: Record<AutocompleteSuggestion["kind"], string> = {
    collection: "Colección",
    compliance: "Compliance",
    document: "Documento",
    domain: "Dominio",
    file_type: "Tipo de archivo",
    lifecycle: "Ciclo de vida",
    sensitivity: "Sensibilidad",
    source: "Origen",
    tag: "Tag",
    topic: "Topic",
  };
  return labelByKind[kind];
}

function insertAutocompleteText(
  currentPrompt: string,
  rawValue: string,
  input: HTMLTextAreaElement | null,
): { prompt: string; caret: number } {
  const value = rawValue.trim();
  const currentCaret = input?.selectionStart ?? currentPrompt.length;
  if (!value) {
    return { prompt: currentPrompt, caret: currentCaret };
  }

  if (currentPrompt.toLowerCase().includes(value.toLowerCase())) {
    return { prompt: currentPrompt, caret: currentCaret };
  }

  const selectionStart = input?.selectionStart ?? currentPrompt.length;
  const selectionEnd = input?.selectionEnd ?? selectionStart;
  const before = currentPrompt.slice(0, selectionStart);
  const after = currentPrompt.slice(selectionEnd);
  const leadingSpace = before.length > 0 && !/[\s([{,;:]$/.test(before) ? " " : "";
  const trailingSpace = after.length > 0 && !/^[\s,.;:)\]}]/.test(after) ? " " : "";
  const inserted = `${leadingSpace}${value}${trailingSpace}`;

  return {
    prompt: `${before}${inserted}${after}`,
    caret: before.length + leadingSpace.length + value.length,
  };
}

function estimatePromptRows(prompt: string): number {
  const trimmedPrompt = prompt.trimEnd();
  if (!trimmedPrompt) {
    return 1;
  }

  return trimmedPrompt.split("\n").reduce((rows, line) => {
    const visualRows = Math.max(1, Math.ceil(line.length / 72));
    return rows + visualRows;
  }, 0);
}

function isFilterFieldKey(value: string): value is FilterFieldKey {
  return [
    "collections",
    "compliance_policies",
    "domains",
    "file_types",
    "lifecycle_statuses",
    "sensitivity_levels",
    "source_systems",
    "tags",
    "topics",
  ].includes(value);
}

function buildCatalogAutocompleteSuggestions(
  definitions: FilterFieldDefinition[],
  query: string,
  limit: number,
): AutocompleteSuggestion[] {
  const normalizedQuery = normalizeAutocompleteText(query);
  if (!normalizedQuery) {
    return [];
  }

  const rankedSuggestions = definitions.flatMap((definition) => {
    if (definition.key === "encryption_methods") {
      return [];
    }
    return definition.options
      .filter((option) => {
        const label = normalizeAutocompleteText(option.label);
        const value = normalizeAutocompleteText(option.value);
        return label.includes(normalizedQuery) || value.includes(normalizedQuery);
      })
      .map((option) => ({
        rank: autocompleteRank(normalizedQuery, option.label, option.value, definition.key),
        suggestion: {
          filter_field: definition.key,
          kind: autocompleteKindFromFilterField(definition.key),
          label: option.label,
          value: option.value,
        } satisfies AutocompleteSuggestion,
      }));
  });

  rankedSuggestions.sort((left, right) => {
    if (left.rank[0] !== right.rank[0]) {
      return left.rank[0] - right.rank[0];
    }
    if (left.rank[1] !== right.rank[1]) {
      return left.rank[1] - right.rank[1];
    }
    return left.suggestion.label.localeCompare(right.suggestion.label);
  });

  return rankedSuggestions.slice(0, limit).map((item) => item.suggestion);
}

function mergeAutocompleteSuggestions(
  localSuggestions: AutocompleteSuggestion[],
  remoteSuggestions: AutocompleteSuggestion[],
) {
  const merged: AutocompleteSuggestion[] = [];
  const seen = new Set<string>();
  for (const suggestion of [...localSuggestions, ...remoteSuggestions]) {
    const key = `${suggestion.kind}:${suggestion.value}:${suggestion.doc_id ?? ""}`;
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    merged.push(suggestion);
  }
  return merged.slice(0, 10);
}

function autocompleteKindFromFilterField(field: FilterFieldKey): AutocompleteSuggestion["kind"] {
  const kindByField: Record<FilterFieldKey, AutocompleteSuggestion["kind"]> = {
    collections: "collection",
    compliance_policies: "compliance",
    domains: "domain",
    encryption_methods: "tag",
    file_types: "file_type",
    lifecycle_statuses: "lifecycle",
    sensitivity_levels: "sensitivity",
    source_systems: "source",
    tags: "tag",
    topics: "topic",
  };
  return kindByField[field];
}

function autocompleteRank(query: string, label: string, value: string, field: FilterFieldKey) {
  const labelIndex = normalizeAutocompleteText(label).indexOf(query);
  const valueIndex = normalizeAutocompleteText(value).indexOf(query);
  const bestIndex = Math.min(...[labelIndex, valueIndex].filter((index) => index >= 0));
  const fieldPriority = field === "topics" ? 0 : field === "domains" ? 1 : field === "collections" ? 2 : 3;
  return [bestIndex, fieldPriority] as const;
}

function normalizeAutocompleteText(value: string) {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

function DemoPromptSection({
  group,
  defaultOpen = false,
  onSelect,
}: {
  group: { title: string; description: string; prompts: SuggestedPrompt[] };
  defaultOpen?: boolean;
  onSelect: (prompt: SuggestedPrompt) => void;
}) {
  const [isOpen, setIsOpen] = useState(defaultOpen);

  return (
    <details
      className="group rounded-lg border border-bindex-border bg-white open:bg-bindex-light/35"
      open={isOpen}
      onToggle={(event) => setIsOpen(event.currentTarget.open)}
    >
      <summary className="flex cursor-pointer list-none items-center gap-3 px-3 py-2.5 [&::-webkit-details-marker]:hidden">
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="text-xs font-black text-bindex-navy">{group.title}</span>
          <span className="line-clamp-2 text-[11px] font-semibold leading-4 text-bindex-grayText">
            {group.description}
          </span>
        </span>
        <span className="rounded-md bg-white px-2 py-1 text-[10px] font-black text-bindex-grayText">
          {group.prompts.length}
        </span>
        <span className="text-bindex-grayText transition group-open:rotate-90">›</span>
      </summary>
      <div className="grid gap-2 border-t border-bindex-border/70 px-3 py-3">
        {group.prompts.map((item) => (
          <PromptChip
            key={item.text}
            prompt={item}
            isFullWidth
            onSelect={() => onSelect(item)}
          />
        ))}
      </div>
    </details>
  );
}

function SearchModePopover({
  anchorRef,
  onChange,
  value,
}: {
  anchorRef: RefObject<HTMLDivElement | null>;
  onChange: (value: SearchModeLevel) => void;
  value: SearchModeLevel;
}) {
  const [layout, setLayout] = useState<{
    left: number;
    maxHeight: number;
    top: number;
    width: number;
  } | null>(null);
  const activeOption = searchModeOptions.find((option) => option.id === value) ?? searchModeOptions[0];

  function measurePopover() {
    const rect = anchorRef.current?.getBoundingClientRect();
    const viewportPadding = 12;
    const triggerGap = 10;
    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;
    const isMobile = viewportWidth < 720;
    const panelWidth = isMobile
      ? viewportWidth - viewportPadding * 2
      : Math.min(430, viewportWidth - viewportPadding * 2);
    const preferredHeight = isMobile ? viewportHeight - viewportPadding * 2 : 280;
    const maxAvailableHeight = viewportHeight - viewportPadding * 2;
    const maxHeight = Math.max(260, Math.min(preferredHeight, maxAvailableHeight));

    if (!rect) {
      setLayout({
        left: viewportPadding,
        maxHeight,
        top: viewportPadding,
        width: panelWidth,
      });
      return;
    }

    const spaceBelow = viewportHeight - rect.bottom - viewportPadding - triggerGap;
    const spaceAbove = rect.top - viewportPadding - triggerGap;
    const shouldOpenUp = spaceBelow < 300 && spaceAbove > spaceBelow;
    const left = isMobile
      ? viewportPadding
      : Math.max(
          viewportPadding,
          Math.min(rect.left, viewportWidth - panelWidth - viewportPadding),
        );
    const availableHeight = shouldOpenUp ? spaceAbove : spaceBelow;
    const visibleHeight = Math.max(260, Math.min(maxHeight, availableHeight > 0 ? availableHeight : maxHeight));
    const rawTop = shouldOpenUp ? rect.top - triggerGap - visibleHeight : rect.bottom + triggerGap;
    const top = Math.max(
      viewportPadding,
      Math.min(rawTop, viewportHeight - visibleHeight - viewportPadding),
    );

    setLayout({
      left,
      maxHeight: visibleHeight,
      top,
      width: panelWidth,
    });
  }

  useLayoutEffect(() => {
    measurePopover();
    window.addEventListener("resize", measurePopover);
    window.addEventListener("scroll", measurePopover, true);
    return () => {
      window.removeEventListener("resize", measurePopover);
      window.removeEventListener("scroll", measurePopover, true);
    };
  }, []);

  if (!layout) {
    return null;
  }

  return (
    <div
      className="fixed z-[80] rounded-xl border border-bindex-sky/55 bg-white p-3 shadow-[0_18px_42px_rgba(7,33,70,0.16),0_0_0_1px_rgba(72,174,243,0.30),0_0_22px_rgba(72,174,243,0.18),inset_0_1px_0_rgba(255,255,255,0.96)] ring-1 ring-bindex-sky/20 before:pointer-events-none before:absolute before:inset-x-4 before:top-0 before:h-px before:bg-bindex-sky/70 before:content-['']"
      style={{
        left: layout.left,
        maxHeight: layout.maxHeight,
        overflowY: "auto",
        top: layout.top,
        width: layout.width,
      }}
    >
      <div className="grid gap-3 pr-1">
        <div className="flex items-center justify-between gap-3 px-1">
          <div className="flex min-w-0 items-center gap-2">
            <BindexIcon name="ai" className="h-4 w-4 shrink-0 text-bindex-action" />
            <span className="truncate text-sm font-black text-bindex-navy">Discovery mode</span>
          </div>
          <span className="shrink-0 rounded-full border border-bindex-sky/40 bg-bindex-sky/10 px-2.5 py-1 text-[11px] font-black text-bindex-core">
            {activeOption.label}
          </span>
        </div>

        <SearchModeDeck
          value={value}
          onChange={onChange}
        />
      </div>
    </div>
  );
}

function DemoPromptsPopover({
  anchorRef,
  demoPromptGroups,
  onDemoPromptSelect,
}: {
  anchorRef: RefObject<HTMLDivElement | null>;
  demoPromptGroups: { title: string; description: string; prompts: SuggestedPrompt[] }[];
  onDemoPromptSelect: (prompt: SuggestedPrompt) => void;
}) {
  const [layout, setLayout] = useState<{
    left: number;
    maxHeight: number;
    top: number;
    width: number;
  } | null>(null);
  const promptCount = demoPromptGroups.reduce((count, group) => count + group.prompts.length, 0);

  function measurePopover() {
    const rect = anchorRef.current?.getBoundingClientRect();
    const viewportPadding = 12;
    const triggerGap = 10;
    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;
    const isMobile = viewportWidth < 720;
    const panelWidth = isMobile ? viewportWidth - viewportPadding * 2 : Math.min(430, viewportWidth - viewportPadding * 2);
    const preferredHeight = isMobile ? viewportHeight - viewportPadding * 2 : 520;
    const maxAvailableHeight = viewportHeight - viewportPadding * 2;
    const maxHeight = Math.max(260, Math.min(preferredHeight, maxAvailableHeight));

    if (!rect) {
      setLayout({
        left: viewportPadding,
        maxHeight,
        top: viewportPadding,
        width: panelWidth,
      });
      return;
    }

    const spaceBelow = viewportHeight - rect.bottom - viewportPadding - triggerGap;
    const spaceAbove = rect.top - viewportPadding - triggerGap;
    const shouldOpenUp = spaceBelow < 300 && spaceAbove > spaceBelow;
    const left = isMobile
      ? viewportPadding
      : Math.max(
          viewportPadding,
          Math.min(rect.left, viewportWidth - panelWidth - viewportPadding),
        );
    const availableHeight = shouldOpenUp ? spaceAbove : spaceBelow;
    const visibleHeight = Math.max(260, Math.min(maxHeight, availableHeight > 0 ? availableHeight : maxHeight));
    const rawTop = shouldOpenUp ? rect.top - triggerGap - visibleHeight : rect.bottom + triggerGap;
    const top = Math.max(
      viewportPadding,
      Math.min(rawTop, viewportHeight - visibleHeight - viewportPadding),
    );

    setLayout({
      left,
      maxHeight: visibleHeight,
      top,
      width: panelWidth,
    });
  }

  useLayoutEffect(() => {
    measurePopover();
    window.addEventListener("resize", measurePopover);
    window.addEventListener("scroll", measurePopover, true);
    return () => {
      window.removeEventListener("resize", measurePopover);
      window.removeEventListener("scroll", measurePopover, true);
    };
  }, []);

  if (!layout) {
    return null;
  }

  return (
    <div
      className="fixed z-[80] rounded-xl border border-bindex-sky/55 bg-white p-3 shadow-[0_18px_42px_rgba(7,33,70,0.16),0_0_0_1px_rgba(72,174,243,0.30),0_0_22px_rgba(72,174,243,0.18),inset_0_1px_0_rgba(255,255,255,0.96)] ring-1 ring-bindex-sky/20 before:pointer-events-none before:absolute before:inset-x-4 before:top-0 before:h-px before:bg-bindex-sky/70 before:content-['']"
      style={{
        left: layout.left,
        maxHeight: layout.maxHeight,
        overflowY: "auto",
        top: layout.top,
        width: layout.width,
      }}
    >
      <div className="grid gap-3 pr-1">
        <div className="flex items-center justify-between gap-3 px-1">
          <div className="flex min-w-0 items-center gap-2">
            <BindexIcon name="ai" className="h-4 w-4 shrink-0 text-bindex-action" />
            <span className="truncate text-sm font-black text-bindex-navy">Demo prompts</span>
          </div>
          <span className="shrink-0 rounded-full border border-bindex-sky/40 bg-bindex-sky/10 px-2.5 py-1 text-[11px] font-black text-bindex-core">
            {promptCount} {promptCount === 1 ? "prompt" : "prompts"}
          </span>
        </div>

        {demoPromptGroups.length > 0 ? (
          <DemoPromptPanel
            demoPromptGroups={demoPromptGroups}
            onDemoPromptSelect={onDemoPromptSelect}
            showHeader={false}
          />
        ) : (
          <div className="rounded-lg border border-bindex-border bg-bindex-light/50 p-3 text-xs font-semibold text-bindex-grayText">
            No hay prompts demo para esta combinacion.
          </div>
        )}
      </div>
    </div>
  );
}

function OutputLensPopover({
  activeDiscoveryMode,
  anchorRef,
  onSynthesisModeChange,
  synthesisMode,
}: {
  activeDiscoveryMode: (typeof synthesisModeOptions)[number];
  anchorRef: RefObject<HTMLDivElement | null>;
  onSynthesisModeChange: (value: SynthesisMode) => void;
  synthesisMode: SynthesisMode;
}) {
  const [layout, setLayout] = useState<{
    left: number;
    maxHeight: number;
    top: number;
    width: number;
  } | null>(null);

  function measurePopover() {
    const rect = anchorRef.current?.getBoundingClientRect();
    const viewportPadding = 12;
    const triggerGap = 10;
    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;
    const isMobile = viewportWidth < 720;
    const panelWidth = isMobile ? viewportWidth - viewportPadding * 2 : Math.min(540, viewportWidth - viewportPadding * 2);
    const preferredHeight = isMobile ? viewportHeight - viewportPadding * 2 : 500;
    const maxAvailableHeight = viewportHeight - viewportPadding * 2;
    const maxHeight = Math.max(260, Math.min(preferredHeight, maxAvailableHeight));

    if (!rect) {
      setLayout({
        left: viewportPadding,
        maxHeight,
        top: viewportPadding,
        width: panelWidth,
      });
      return;
    }

    const spaceBelow = viewportHeight - rect.bottom - viewportPadding - triggerGap;
    const spaceAbove = rect.top - viewportPadding - triggerGap;
    const shouldOpenUp = spaceBelow < 260 && spaceAbove > spaceBelow;
    const left = isMobile
      ? viewportPadding
      : Math.max(
          viewportPadding,
          Math.min(rect.right - panelWidth, viewportWidth - panelWidth - viewportPadding),
        );
    const availableHeight = shouldOpenUp ? spaceAbove : spaceBelow;
    const visibleHeight = Math.max(260, Math.min(maxHeight, availableHeight > 0 ? availableHeight : maxHeight));
    const rawTop = shouldOpenUp ? rect.top - triggerGap - visibleHeight : rect.bottom + triggerGap;
    const top = Math.max(
      viewportPadding,
      Math.min(rawTop, viewportHeight - visibleHeight - viewportPadding),
    );

    setLayout({
      left,
      maxHeight: visibleHeight,
      top,
      width: panelWidth,
    });
  }

  useLayoutEffect(() => {
    measurePopover();
    window.addEventListener("resize", measurePopover);
    window.addEventListener("scroll", measurePopover, true);
    return () => {
      window.removeEventListener("resize", measurePopover);
      window.removeEventListener("scroll", measurePopover, true);
    };
  }, []);

  if (!layout) {
    return null;
  }

  return (
    <div
      className="fixed z-[85] rounded-xl border border-bindex-sky/55 bg-white p-3 shadow-[0_18px_42px_rgba(7,33,70,0.16),0_0_0_1px_rgba(72,174,243,0.30),0_0_22px_rgba(72,174,243,0.18),inset_0_1px_0_rgba(255,255,255,0.96)] ring-1 ring-bindex-sky/20 before:pointer-events-none before:absolute before:inset-x-4 before:top-0 before:h-px before:bg-bindex-sky/70 before:content-['']"
      style={{
        left: layout.left,
        maxHeight: layout.maxHeight,
        overflowY: "auto",
        top: layout.top,
        width: layout.width,
      }}
    >
      <div className="grid gap-3 pr-1">
        <div className="flex items-center justify-between gap-3 px-1">
          <div className="flex min-w-0 items-center gap-2">
            <Glasses aria-hidden="true" className="h-4 w-4 shrink-0 text-bindex-action" strokeWidth={1.9} />
            <span className="truncate text-sm font-black text-bindex-navy">Output lens</span>
          </div>
          <span className="shrink-0 rounded-full border border-bindex-sky/40 bg-bindex-sky/10 px-2.5 py-1 text-[11px] font-black text-bindex-core">
            {activeDiscoveryMode.label}
          </span>
        </div>

        <div role="listbox" aria-label="Output lens" className="grid gap-2 rounded-lg border border-bindex-sky/20 bg-bindex-light/25 p-3 sm:grid-cols-2">
          {synthesisModeOptions.map((option) => (
            <DiscoveryModeChip
              key={option.id}
              option={option}
              isSelected={option.id === synthesisMode}
              onSelect={() => onSynthesisModeChange(option.id)}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

function DemoPromptPanel({
  demoPromptGroups,
  onDemoPromptSelect,
  showHeader = true,
}: {
  demoPromptGroups: { title: string; description: string; prompts: SuggestedPrompt[] }[];
  onDemoPromptSelect: (prompt: SuggestedPrompt) => void;
  showHeader?: boolean;
}) {
  const promptCount = demoPromptGroups.reduce((count, group) => count + group.prompts.length, 0);
  const onlyPromptGroup = demoPromptGroups.length === 1 ? demoPromptGroups[0] : undefined;
  const flatPrompts = onlyPromptGroup?.prompts ?? [];
  const shouldFlattenPrompts = Boolean(onlyPromptGroup);

  return (
    <section className={showHeader ? "border-t border-bindex-border/80 pt-3" : ""}>
      {showHeader ? (
        <div className="mb-2 flex min-w-0 items-center justify-between gap-2 px-1">
          <span className="flex min-w-0 items-center gap-2">
            <BindexIcon name="ai" className="h-3.5 w-3.5 shrink-0 text-bindex-action" />
            <span className="text-[11px] font-black uppercase tracking-wide text-bindex-grayText">
              Demo prompts
            </span>
          </span>
          <span className="shrink-0 text-[10.5px] font-black text-bindex-grayText">
            {promptCount} {promptCount === 1 ? "prompt" : "prompts"}
          </span>
        </div>
      ) : null}
      <div className="grid gap-2">
        {shouldFlattenPrompts
          ? flatPrompts.map((item) => (
              <PromptChip
                key={item.text}
                prompt={item}
                isFullWidth
                onSelect={() => onDemoPromptSelect(item)}
              />
            ))
          : demoPromptGroups.map((group) => (
              <DemoPromptSection
                key={group.title}
                group={group}
                onSelect={onDemoPromptSelect}
              />
            ))}
      </div>
    </section>
  );
}

function SearchModeDeck({
  onChange,
  value,
}: {
  onChange: (value: SearchModeLevel) => void;
  value: SearchModeLevel;
}) {
  return (
    <section className="rounded-lg border border-bindex-border/80 bg-bindex-light/35 p-1.5">
      <div className="grid grid-cols-3 gap-1.5">
        {searchModeOptions.map((option) => (
          <SearchModeRow
            key={option.id}
            option={option}
            isSelected={option.id === value}
            onSelect={() => onChange(option.id)}
          />
        ))}
      </div>
    </section>
  );
}

function SearchModeRow({
  isSelected,
  onSelect,
  option,
}: {
  isSelected: boolean;
  onSelect: () => void;
  option: (typeof searchModeOptions)[number];
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`min-h-[68px] rounded-md border px-2 py-2 text-center transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 sm:px-2.5 sm:text-left ${
        isSelected
          ? "border-bindex-sky bg-white text-bindex-core shadow-sm"
          : "border-transparent bg-transparent text-bindex-ink hover:bg-white"
      }`}
    >
      <span className="flex min-w-0 flex-col items-center justify-center gap-1 sm:flex-row sm:justify-start sm:gap-2">
        <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${
          isSelected ? "bg-bindex-sky/15 text-bindex-action" : "bg-white text-bindex-grayText"
        }`}>
          <DiscoveryModeIcon level={option.id} className="h-[18px] w-[18px]" />
        </span>
        <span className="min-w-0 max-w-full">
          <span className="block text-[11px] font-black leading-4 sm:text-xs">{option.label}</span>
          <span className="hidden truncate text-[10.5px] font-black text-bindex-grayText sm:block">
            {option.displayName}
          </span>
        </span>
      </span>
      <span className="mt-2 hidden text-[11px] font-semibold leading-4 text-bindex-grayText sm:block">
        {option.tooltip}
      </span>
    </button>
  );
}

const discoveryModeIcons = {
  level_1: IconRoute,
  level_2: IconTopologyComplex,
  level_3: IconSparkles,
} satisfies Record<SearchModeLevel, TablerIcon>;

function DiscoveryModeIcon({
  className,
  level,
}: {
  className?: string;
  level: SearchModeLevel;
}) {
  const Icon = discoveryModeIcons[level];
  return <Icon aria-hidden="true" className={className} stroke={2} />;
}

function DiscoveryModeChip({
  isSelected,
  onSelect,
  option,
}: {
  isSelected: boolean;
  onSelect: () => void;
  option: (typeof synthesisModeOptions)[number];
}) {
  return (
    <button
      type="button"
      role="option"
      aria-selected={isSelected}
      onClick={onSelect}
      className={`grid min-h-12 w-full grid-cols-[18px_minmax(0,1fr)_14px] items-start gap-2 rounded-md border px-2.5 py-2 text-left transition ${
        isSelected
          ? "border-bindex-sky bg-bindex-sky/10 text-bindex-core"
          : "border-transparent bg-bindex-light/70 text-bindex-ink hover:border-bindex-sky/50 hover:bg-white"
      }`}
    >
      <SynthesisModeIcon mode={option.id} className="mt-0.5 h-4 w-4 shrink-0 text-bindex-action" />
      <span className="min-w-0">
        <span className="block whitespace-normal break-words text-xs font-black leading-4">{option.label}</span>
        <span className="mt-1 block text-[11px] font-semibold leading-4 text-bindex-grayText">
          {option.description}
        </span>
      </span>
      <span
        aria-hidden="true"
        className={`mt-1.5 h-2 w-2 rounded-full ${isSelected ? "bg-bindex-core" : "bg-transparent"}`}
      />
    </button>
  );
}

const synthesisModeIcons = {
  po_discovery: IconBulb,
  sales_executive: IconBriefcase,
  finance_executive: IconChartPie,
  cybersecurity: IconShieldLock,
  architecture_technology: IconHierarchy,
  brief_discovery: IconTopologyComplex,
  document_recommender: IconBook2,
} satisfies Record<SynthesisMode, TablerIcon>;

function SynthesisModeIcon({
  className,
  mode,
}: {
  className?: string;
  mode: SynthesisMode;
}) {
  const Icon = synthesisModeIcons[mode];
  return <Icon aria-hidden="true" className={className} stroke={2} />;
}

function PromptChip({
  prompt,
  onSelect,
  isFullWidth = false,
}: {
  prompt: SuggestedPrompt;
  onSelect: () => void;
  isFullWidth?: boolean;
}) {
  const config = promptCategoryConfig[prompt.category];
  const isDemoPrompt = Boolean(prompt.badge);

  return (
    <button
      type="button"
      onClick={onSelect}
      title={prompt.text}
      className={`inline-flex max-w-full gap-2 rounded-md border px-3 text-left text-xs font-medium transition ${
        isFullWidth ? "min-h-[48px] w-full items-center py-2 leading-5" : "items-center py-1.5 leading-4"
      } ${
        isDemoPrompt ? config.demoClassName : promptClassName
      }`}
    >
      {isDemoPrompt ? <BindexIcon name={config.icon} className="h-3.5 w-3.5 shrink-0 text-bindex-action" /> : null}
      <span className="min-w-0 flex-1 whitespace-normal break-words">{prompt.text}</span>
      {prompt.badge ? (
        <span className="shrink-0 rounded-full border border-bindex-border bg-white px-1.5 py-0.5 text-[10px] font-bold text-bindex-grayText">
          {prompt.badge}
        </span>
      ) : null}
    </button>
  );
}

const promptClassName =
  "border-bindex-border bg-bindex-light text-bindex-grayText hover:border-bindex-sky hover:bg-bindex-sky/10 hover:text-bindex-core";

const composerModeChipClassName =
  "inline-flex h-8 items-center gap-2 rounded-full border border-bindex-border bg-white px-3 text-xs font-semibold text-bindex-ink shadow-sm transition hover:border-bindex-sky/60 hover:bg-bindex-sky/5 hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/30";

const promptCategoryConfig: Record<
  SuggestedPromptCategory,
  {
    label: string;
    icon: BindexIconName;
    demoClassName: string;
  }
> = {
  search: {
    label: "search",
    icon: "search",
    demoClassName: "border-bindex-border bg-white text-bindex-ink hover:border-bindex-sky/50 hover:bg-bindex-light",
  },
  filter: {
    label: "filter",
    icon: "filter",
    demoClassName: "border-bindex-border bg-white text-bindex-ink hover:border-bindex-sky/50 hover:bg-bindex-light",
  },
  analytics: {
    label: "analytics",
    icon: "graphics",
    demoClassName: "border-bindex-border bg-white text-bindex-ink hover:border-bindex-sky/50 hover:bg-bindex-light",
  },
  recommendation: {
    label: "recommend",
    icon: "list-view",
    demoClassName: "border-bindex-border bg-white text-bindex-ink hover:border-bindex-sky/50 hover:bg-bindex-light",
  },
  security: {
    label: "security",
    icon: "automatic-access",
    demoClassName: "border-bindex-border bg-white text-bindex-ink hover:border-bindex-sky/50 hover:bg-bindex-light",
  },
  guardrail: {
    label: "guardrail",
    icon: "warning",
    demoClassName: "border-bindex-border bg-white text-bindex-ink hover:border-amber-300 hover:bg-amber-50",
  },
  known_limit: {
    label: "known limit",
    icon: "lock",
    demoClassName: "border-bindex-border bg-white text-bindex-ink hover:border-bindex-sky/50 hover:bg-bindex-light",
  },
};
