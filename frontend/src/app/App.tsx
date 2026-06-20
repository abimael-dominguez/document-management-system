import { useEffect, useMemo, useRef, useState } from "react";
import { IconId, IconSettings } from "@tabler/icons-react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  DEFAULT_SEARCH_LIMIT,
  MAX_SEARCH_LIMIT,
  getSearchIntentTopicIds,
  type SearchModeLevel,
} from "../domain/search";
import { AccessRequestDialog } from "../features/access/AccessRequestDialog";
import { DocumentInspector, type InspectorTab } from "../features/document-detail/DocumentInspector";
import { SearchCommand } from "../features/search/SearchCommand";
import { SearchResults } from "../features/search/SearchResults";
import { TutorialDropdown } from "../features/tutorials/TutorialDropdown";
import { TutorialOverlay } from "../features/tutorials/TutorialOverlay";
import { useTutorialController } from "../features/tutorials/useTutorialController";
import { DEFAULT_PERSON_ID } from "../shared/config/env";
import { ApiClientError } from "../shared/api/client";
import {
  getDocumentDetail,
  getHealth,
  getSearchContext,
  getSearchModels,
  runSearchLevel1,
  runSearchLevel2,
  runSearchLevel3Stream,
} from "../shared/api/bindexApi";
import type {
  AccessRequest,
  DocumentResult,
  ModelConfig,
  SearchAggregateRow,
  SearchFiltersPayload,
  SearchLevel3StreamStatus,
  SearchResponse,
  SynthesisMode,
} from "../shared/api/types";
import { BindexIcon, type BindexIconName } from "../shared/ui/BindexIcon";

const navItems = [
  { label: "Search", icon: "search" },
  { label: "Documents", icon: "document" },
  { label: "Domains", icon: "folder" },
  { label: "Topics", icon: "hashtag" },
  { label: "Access", icon: "automatic-access" },
  { label: "Audits", icon: "sign-and-review" },
] satisfies Array<{ label: string; icon: BindexIconName }>;

type PersonOption = {
  personId: string;
  name: string;
  role: string;
  shortLabel: string;
};

const demoPersonOptions = [
  {
    personId: "P_ABIMAEL_DATA",
    name: "Abimael",
    role: "Machine Learning Engineer",
    shortLabel: "AB",
  },
  {
    personId: "P_CARLOS_DATA",
    name: "Carlos Eduardo",
    role: "Machine Learning Engineer",
    shortLabel: "CE",
  },
  {
    personId: "P007",
    name: "Elena Analista",
    role: "Information Security Analyst",
    shortLabel: "EA",
  },
  {
    personId: "P_FRANCISCO_DATA",
    name: "Francisco",
    role: "Senior Architect",
    shortLabel: "FR",
  },
  {
    personId: "P_TDC_OWNER",
    name: "Javier Tarjetas",
    role: "Credit Cards Documentation Owner",
    shortLabel: "JT",
  },
  {
    personId: "P_JORGE_DATA",
    name: "Jorge Blaborne",
    role: "Machine Learning Engineer",
    shortLabel: "JB",
  },
  {
    personId: "P_MAGDA_DATA",
    name: "Magda Karina",
    role: "Machine Learning Engineer",
    shortLabel: "MK",
  },
  {
    personId: "P_AUTO_OWNER",
    name: "Mariana Financiamiento",
    role: "Auto Finance Documentation Owner",
    shortLabel: "MF",
  },
  {
    personId: "P_MIGUEL_DATA",
    name: "Miguel Israel",
    role: "Machine Learning Engineer",
    shortLabel: "MI",
  },
  {
    personId: "P_RESPONSABLE_TBD",
    name: "Responsable TBD",
    role: "Data Architecture Responsible",
    shortLabel: "RT",
  },
  {
    personId: "P_COMPLIANCE_ANALYST",
    name: "Sofia Cumplimiento",
    role: "Compliance Analyst",
    shortLabel: "SC",
  },
] satisfies PersonOption[];

type SearchMutationArgs = {
  prompt: string;
  filters?: SearchFiltersPayload;
  filterMode?: "merge" | "replace";
  limit?: number;
  contextDocIds?: string[];
  level?: SearchModeLevel;
  model?: string | null;
};

type AggregateDrilldownParent = {
  response: SearchResponse;
  prompt: string;
  filters: SearchFiltersPayload | null;
  filterMode: "merge" | "replace";
  label: string;
  rowTotal: number;
  drilldownLimit: number;
} | null;

export function App() {
  const [prompt, setPrompt] = useState("");
  const [personId, setPersonId] = useState(DEFAULT_PERSON_ID);
  const [selectedModel, setSelectedModel] = useState("");
  const [searchModeLevel, setSearchModeLevel] = useState<SearchModeLevel>("level_2");
  const [synthesisMode, setSynthesisMode] = useState<SynthesisMode>("po_discovery");
  const [searchResponse, setSearchResponse] = useState<SearchResponse | null>(null);
  const [selectedDocument, setSelectedDocument] = useState<DocumentResult | null>(null);
  const [accessRequestDocument, setAccessRequestDocument] = useState<DocumentResult | null>(null);
  const [activeInspectorTab, setActiveInspectorTab] = useState<InspectorTab>("summary");
  const [linkedReviewId, setLinkedReviewId] = useState<string | null>(null);
  const [lastSubmittedPrompt, setLastSubmittedPrompt] = useState("");
  const [manualFilters, setManualFilters] = useState<SearchFiltersPayload | null>(null);
  const [manualFilterMode, setManualFilterMode] = useState<"merge" | "replace">("merge");
  const [aggregateDrilldownParent, setAggregateDrilldownParent] = useState<AggregateDrilldownParent>(null);
  const searchAbortControllerRef = useRef<AbortController | null>(null);
  const inspectorRegionRef = useRef<HTMLDivElement | null>(null);

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    retry: false,
    refetchInterval: 20_000,
  });

  const contextQuery = useQuery({
    queryKey: ["search-context"],
    queryFn: getSearchContext,
  });

  const modelsQuery = useQuery({
    queryKey: ["search-models"],
    queryFn: getSearchModels,
  });

  useEffect(() => {
    if (!selectedModel && modelsQuery.data?.default_model) {
      setSelectedModel(modelsQuery.data.default_model);
    }
  }, [modelsQuery.data?.default_model, selectedModel]);

  useEffect(() => {
    const synthesisModel = preferredModelForSearchMode("level_3", modelsQuery.data);
    const defaultModel = modelsQuery.data?.default_model;
    const allowedModels = modelsQuery.data?.allowed_models ?? [];
    const shouldUseSynthesisDefault =
      searchModeLevel === "level_3"
      && synthesisModel
      && (
        !selectedModel
        || selectedModel === defaultModel
        || !allowedModels.includes(selectedModel)
      );
    if (shouldUseSynthesisDefault && selectedModel !== synthesisModel) {
      setSelectedModel(synthesisModel);
    }
  }, [modelsQuery.data, searchModeLevel, selectedModel]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const linkedDocId = params.get("doc");
    const reviewId = params.get("review");
    if (linkedDocId && !selectedDocument) {
      setSelectedDocument({
        doc_id: linkedDocId,
        title: linkedDocId,
        topics: [],
        rank_score: 0,
        access: {
          decision: "PENDING",
          reason: "Direct review link pending access validation.",
          access_level: null,
        },
      });
    }
    if (reviewId) {
      setLinkedReviewId(reviewId);
    }
  }, [selectedDocument]);

  const searchMutation = useMutation({
    mutationFn: ({ prompt: submittedPrompt, filters, filterMode, limit, contextDocIds, level, model }: SearchMutationArgs) => {
      const abortController = new AbortController();
      searchAbortControllerRef.current = abortController;
      const executionLevel = level ?? searchModeLevel;
      const requestLimit = limit ?? DEFAULT_SEARCH_LIMIT;
      const requestFilters = filters !== undefined
        ? compactSearchFilters(filters)
        : manualFilters !== null
          ? compactSearchFilters(manualFilters)
          : undefined;
      const requestContextDocIds = contextDocIds !== undefined
        ? contextDocIds
        : executionLevel === "level_3"
          ? []
          : searchResponse?.results
            .filter((result) => !isRedactedDocument(result))
            .map((result) => result.doc_id) ?? [];
      const baseRequest = {
        prompt: submittedPrompt,
        model: model ?? (selectedModel || null),
        debug: true,
        limit: requestLimit,
        context_doc_ids: requestContextDocIds,
        ...(requestFilters !== undefined
          ? {
              filters: requestFilters,
              filter_mode: filterMode ?? manualFilterMode,
            }
          : {}),
      };
      if (executionLevel === "level_3") {
        const synthesisRequest = {
          ...baseRequest,
          synthesis_mode: synthesisMode,
          include_reviews: true,
        };
        setSearchResponse(streamingSynthesisResponse({
          prompt: submittedPrompt,
          model: synthesisRequest.model,
          synthesisMode,
          status: {
            stage: "starting",
            message: "Preparando síntesis consultiva...",
          },
        }));
        return runSearchLevel3Stream(
          synthesisRequest,
          personId.trim(),
          {
            onStatus: (status) => {
              setSearchResponse((current) =>
                mergeStreamingSynthesisState({
                  current,
                  prompt: submittedPrompt,
                  model: synthesisRequest.model,
                  synthesisMode,
                  status,
                }),
              );
            },
            onDelta: (text) => {
              setSearchResponse((current) =>
                appendStreamingSynthesisDelta({
                  current,
                  prompt: submittedPrompt,
                  model: synthesisRequest.model,
                  synthesisMode,
                  text,
                }),
              );
            },
          },
          abortController.signal,
        );
      }
      const runSearch = executionLevel === "level_2" ? runSearchLevel2 : runSearchLevel1;
      return runSearch(
        baseRequest,
        personId.trim(),
        abortController.signal,
      );
    },
    onMutate: () => {
      setSearchResponse(null);
      setSelectedDocument(null);
      setAccessRequestDocument(null);
      setLinkedReviewId(null);
    },
    onSuccess: (data) => {
      setSearchResponse(data);
      if ((data.answer_type ?? "documents") === "synthesis") {
        setSelectedDocument(data.results[0] ?? null);
        return;
      }
      if ((data.answer_type ?? "documents") !== "documents") {
        setSelectedDocument(null);
        return;
      }
      setSelectedDocument((current) => {
        if (current && data.results.some((result) => result.doc_id === current.doc_id)) {
          return data.results.find((result) => result.doc_id === current.doc_id) ?? current;
        }
        return data.results[0] ?? null;
      });
    },
    onError: () => {
      setSearchResponse(null);
      setSelectedDocument(null);
    },
    onSettled: () => {
      searchAbortControllerRef.current = null;
    },
  });

  const selectedDocId = selectedDocument?.doc_id;
  const selectedDocumentIsRedacted = selectedDocument ? isRedactedDocument(selectedDocument) : false;
  const detailQuery = useQuery({
    queryKey: ["document-detail", selectedDocId, personId],
    queryFn: () => getDocumentDetail(selectedDocId as string, personId.trim()),
    enabled: Boolean(selectedDocId && !selectedDocumentIsRedacted),
    retry: false,
  });

  const currentDocument = selectedDocumentIsRedacted
    ? selectedDocument
    : mergeSearchRankWithDetail(selectedDocument, detailQuery.data);
  const searchError =
    searchMutation.error instanceof ApiClientError && searchMutation.error.detail !== "request_cancelled"
      ? searchMutation.error
      : null;
  const detailError =
    !selectedDocumentIsRedacted && detailQuery.error instanceof ApiClientError ? detailQuery.error : null;
  const backendStatus = healthQuery.isLoading
    ? "checking"
    : healthQuery.isError
      ? "offline"
      : "online";

  const visibleModel = selectedModel || modelsQuery.data?.default_model || "";
  const interpretationFilters = useMemo(() => {
    if (!searchResponse?.interpreted_intent?.filters || prompt.trim() !== lastSubmittedPrompt) {
      return {};
    }
    return compactSearchFilters(searchResponse.interpreted_intent.filters);
  }, [lastSubmittedPrompt, prompt, searchResponse?.interpreted_intent?.filters]);
  const visibleFilters = manualFilters ?? {};
  const filterSource = manualFilters !== null && hasAnySearchFilters(manualFilters) ? "manual" : "none";
  const headerStats = useMemo(
    () => [
      { label: "Docs", value: String(visibleDocumentCount(searchResponse)), icon: "document" },
      { label: "Blocked", value: String(blockedPolicyCount(searchResponse)), icon: "lock" },
      { label: "Topics", value: String(contextQuery.data?.topics.length ?? 0), icon: "hashtag" },
    ],
    [contextQuery.data?.topics.length, searchResponse],
  );
  const activeSearchLimit = aggregateDrilldownParent?.drilldownLimit ?? DEFAULT_SEARCH_LIMIT;

  function cancelActiveSearch() {
    searchAbortControllerRef.current?.abort();
    setSearchResponse(null);
    setSelectedDocument(null);
    setAccessRequestDocument(null);
    setAggregateDrilldownParent(null);
  }

  function handleSearchModeLevelChange(nextLevel: SearchModeLevel) {
    setSearchModeLevel(nextLevel);
    const preferredModel = preferredModelForSearchMode(nextLevel, modelsQuery.data);
    if (preferredModel) {
      setSelectedModel(preferredModel);
    }
  }

  function resetTutorialSearchState() {
    searchAbortControllerRef.current?.abort();
    searchMutation.reset();
    setPrompt("");
    setLastSubmittedPrompt("");
    setPersonId(DEFAULT_PERSON_ID);
    setSearchResponse(null);
    setSelectedDocument(null);
    setAccessRequestDocument(null);
    setLinkedReviewId(null);
    setActiveInspectorTab("summary");
    setManualFilters(null);
    setManualFilterMode("merge");
    setAggregateDrilldownParent(null);
  }

  function handlePersonIdChange(nextPersonId: string) {
    if (nextPersonId.trim() === personId.trim()) {
      return;
    }
    searchAbortControllerRef.current?.abort();
    searchMutation.reset();
    setPersonId(nextPersonId.trim());
    setSearchResponse(null);
    setSelectedDocument(null);
    setAccessRequestDocument(null);
    setLinkedReviewId(null);
    setManualFilters(null);
    setManualFilterMode("merge");
    setAggregateDrilldownParent(null);
  }

  function runLevel1Search(promptOverride?: string) {
    const submittedPrompt = (promptOverride ?? prompt).trim();
    if (!submittedPrompt) {
      return;
    }
    if (promptOverride !== undefined && prompt !== promptOverride) {
      setPrompt(promptOverride);
      setManualFilters(null);
      setManualFilterMode("merge");
    }
    setAggregateDrilldownParent(null);
    setLastSubmittedPrompt(submittedPrompt);
    searchMutation.mutate({ prompt: submittedPrompt });
  }

  function handleGenerateSynthesisFromResults() {
    if (!searchResponse || searchResponse.results.length === 0) {
      return;
    }
    const submittedPrompt = (lastSubmittedPrompt || prompt).trim();
    if (!submittedPrompt) {
      return;
    }
    const contextDocIds = searchResponse.results.map((result) => result.doc_id);
    const synthesisModel = preferredModelForSearchMode("level_3", modelsQuery.data);
    setSearchModeLevel("level_3");
    if (synthesisModel) {
      setSelectedModel(synthesisModel);
    }
    setAggregateDrilldownParent(null);
    setLastSubmittedPrompt(submittedPrompt);
    searchMutation.mutate({
      prompt: submittedPrompt,
      contextDocIds,
      level: "level_3",
      model: synthesisModel,
    });
  }

  function handleFiltersChange(nextFilters: SearchFiltersPayload, mode: "merge" | "replace") {
    const compactFilters = compactSearchFilters(nextFilters);
    setManualFilters(hasAnySearchFilters(compactFilters) ? compactFilters : null);
    setManualFilterMode(mode);
  }

  function handleResetFilters() {
    setManualFilters(null);
    setManualFilterMode("merge");
    setAggregateDrilldownParent(null);
  }

  function selectFirstVisibleResult() {
    const firstResult = searchResponse?.results[0];
    if (firstResult) {
      setSelectedDocument(firstResult);
    }
  }

  function handleSelectDocument(document: DocumentResult) {
    setSelectedDocument(document);
    if (window.matchMedia("(max-width: 1279px)").matches) {
      window.setTimeout(() => {
        inspectorRegionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 0);
    }
  }

  function handleRequestAccess(document: DocumentResult) {
    setSelectedDocument(document);
    setActiveInspectorTab("summary");
    setAccessRequestDocument(document);
    if (window.matchMedia("(max-width: 1279px)").matches) {
      window.setTimeout(() => {
        inspectorRegionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 0);
    }
  }

  function handleAggregateRowSelect(row: SearchAggregateRow, groupBy?: string | null) {
    const filters = filtersForAggregateRow(row, groupBy);
    if (!filters) {
      return;
    }
    const submittedPrompt = aggregateDrilldownPrompt(row, groupBy);
    const rowTotal = aggregateRowTotal(row);
    const drilldownLimit = Math.min(Math.max(rowTotal, DEFAULT_SEARCH_LIMIT), MAX_SEARCH_LIMIT);
    if (searchResponse?.aggregate && (searchResponse.answer_type ?? "documents") === "aggregate") {
      setAggregateDrilldownParent({
        response: searchResponse,
        prompt: lastSubmittedPrompt || prompt,
        filters: manualFilters,
        filterMode: manualFilterMode,
        label: row.label || row.key || "selección",
        rowTotal,
        drilldownLimit,
      });
    }
    searchAbortControllerRef.current?.abort();
    searchMutation.reset();
    setPrompt(submittedPrompt);
    setManualFilters(filters);
    setManualFilterMode("replace");
    setLastSubmittedPrompt(submittedPrompt);
    setSearchResponse(null);
    setSelectedDocument(null);
    setAccessRequestDocument(null);
    setLinkedReviewId(null);
    searchMutation.mutate({
      prompt: submittedPrompt,
      filters,
      filterMode: "replace",
      limit: drilldownLimit,
    });
  }

  function handleReturnToAggregate() {
    if (!aggregateDrilldownParent) {
      return;
    }
    searchAbortControllerRef.current?.abort();
    searchMutation.reset();
    setPrompt(aggregateDrilldownParent.prompt);
    setLastSubmittedPrompt(aggregateDrilldownParent.prompt);
    setManualFilters(aggregateDrilldownParent.filters);
    setManualFilterMode(aggregateDrilldownParent.filterMode);
    setSearchResponse(aggregateDrilldownParent.response);
    setSelectedDocument(null);
    setAccessRequestDocument(null);
    setLinkedReviewId(null);
    setAggregateDrilldownParent(null);
  }

  function handleAccessRequestApproved(request: AccessRequest) {
    const access = {
      decision: "ALLOWED_BY_OVERRIDE",
      reason: `Temporary access approved until ${request.valid_until ?? "the configured expiration"}.`,
      access_level: request.requested_access_level,
      override_id: request.override_id,
      override_type: request.override_type,
      request_id: request.request_id,
      request_status: request.status,
      valid_from: request.valid_from,
      valid_until: request.valid_until,
      approved_by: request.approved_by,
      audit_id: request.audit_id,
      approval_mode: request.approval_mode,
    };
    const markGranted = (document: DocumentResult): DocumentResult =>
      document.doc_id === request.doc_id
        ? {
            ...document,
            access,
            is_redacted: false,
          }
        : document;
    setSearchResponse((current) =>
      current
        ? (() => {
            const wasBlocked = current.results.some(
              (document) => document.doc_id === request.doc_id && isRedactedDocument(document),
            );
            return {
              ...current,
              results: current.results.map(markGranted),
              blocked_by_policy_count: wasBlocked
                ? Math.max(0, current.blocked_by_policy_count - 1)
                : current.blocked_by_policy_count,
            };
          })()
        : current,
    );
    setSelectedDocument((current) => (current ? markGranted(current) : current));
    setActiveInspectorTab("summary");
    setAccessRequestDocument(null);
  }

  const tutorialController = useTutorialController({
    searchModeLevel,
    isSearching: searchMutation.isPending,
    searchResponse,
    searchError,
    selectedDocument: currentDocument,
    activeInspectorTab,
    resetSearchState: resetTutorialSearchState,
    setPrompt,
    setPersonId: handlePersonIdChange,
    runSearch: runLevel1Search,
    setSearchModeLevel: handleSearchModeLevelChange,
    setSynthesisMode,
    setInspectorTab: setActiveInspectorTab,
    selectFirstResult: selectFirstVisibleResult,
  });
  const usesLongFormScroll = searchModeLevel === "level_3" || searchResponse?.answer_type === "synthesis";
  const isSynthesisWorkspace = searchModeLevel === "level_3" || searchResponse?.answer_type === "synthesis";

  return (
    <div
      className={`min-h-screen bg-bindex-surface text-bindex-ink ${
        usesLongFormScroll ? "" : "xl:h-screen xl:overflow-hidden"
      }`}
    >
      <TutorialOverlay controller={tutorialController} />
      <div
        className={`grid min-h-screen grid-cols-[72px_minmax(0,1fr)_420px] gap-0 max-xl:grid-cols-[72px_minmax(0,1fr)] max-lg:grid-cols-1 ${
          usesLongFormScroll ? "" : "xl:h-screen xl:min-h-0 xl:overflow-hidden"
        }`}
      >
        <Sidebar />

        <main
          className={`min-w-0 px-6 py-5 max-lg:px-4 ${
            usesLongFormScroll ? "" : "xl:flex xl:h-screen xl:min-h-0 xl:flex-col xl:overflow-hidden"
          }`}
        >
          <header className="mb-5 flex flex-wrap items-center justify-between gap-4 xl:shrink-0">
            <div className="flex items-center gap-2.5" data-tour-id="bindex-header">
              <span
                aria-hidden="true"
                className="flex h-9 w-9 items-center justify-center rounded-lg bg-bindex-navy text-white shadow-sm"
              >
                <BindexIcon name="search" className="h-5 w-5" />
              </span>
              <div className="h-7 w-px bg-bindex-border/80" aria-hidden="true" />
              <div className="flex flex-col justify-center">
                <div className="flex items-center gap-2">
                  <h1 className="text-[20px] font-black leading-[22px] tracking-normal text-bindex-navy">Bindex</h1>
                </div>
                <p className="text-[12px] font-semibold leading-[14px] text-bindex-grayText">Knowledge Discovery at Scale</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3" data-tour-id="header-stats">
              {headerStats.map((stat) => {
                return (
                  <div
                    key={stat.label}
                    className="flex h-10 items-center gap-2 rounded-lg border border-bindex-border bg-white px-3 shadow-sm"
                  >
                    <BindexIcon name={stat.icon as BindexIconName} className="h-4 w-4 text-bindex-action" />
                    <span className="text-sm font-black text-bindex-navy">{stat.value}</span>
                    <span className="text-xs font-bold text-bindex-grayText">{stat.label}</span>
                  </div>
                );
              })}
              <TutorialDropdown
                tutorials={tutorialController.tutorials}
                onStartTutorial={tutorialController.startTutorial}
              />
              <PersonAccountMenu
                backendStatus={backendStatus}
                personId={personId}
                models={modelsQuery.data}
                modelValue={visibleModel}
                isModelLoading={modelsQuery.isLoading}
                onModelChange={setSelectedModel}
                onPersonIdChange={handlePersonIdChange}
              />
            </div>
          </header>

          <div
            className={`bindex-workspace-scroll grid xl:pr-1 ${isSynthesisWorkspace ? "gap-3" : "gap-5"} ${
              usesLongFormScroll ? "" : "xl:min-h-0 xl:flex-1 xl:overflow-y-auto"
            }`}
          >
            <SearchCommand
              prompt={prompt}
              onPromptChange={setPrompt}
              onCancelSearch={cancelActiveSearch}
              onSubmit={() => {
                runLevel1Search();
              }}
              personId={personId}
              searchModeLevel={searchModeLevel}
              onSearchModeLevelChange={handleSearchModeLevelChange}
              synthesisMode={synthesisMode}
              onSynthesisModeChange={setSynthesisMode}
              isSearching={searchMutation.isPending}
              context={contextQuery.data}
              backendStatus={backendStatus}
              hasSearched={Boolean(searchResponse)}
              hasSynthesisResponse={
                searchResponse?.answer_type === "synthesis" && Boolean(searchResponse.answer_markdown?.trim())
              }
              filters={visibleFilters}
              interpretationFilters={interpretationFilters}
              filterSource={filterSource}
              onFiltersChange={handleFiltersChange}
              onResetFilters={handleResetFilters}
            />

            <SearchResults
              response={searchResponse}
              selectedDocId={selectedDocument?.doc_id}
              onSelect={handleSelectDocument}
              onRequestAccess={handleRequestAccess}
              onAggregateRowSelect={handleAggregateRowSelect}
              drilldownReturn={
                aggregateDrilldownParent
                  ? {
                      title: aggregateDrilldownParent.response.aggregate?.title ?? "desglose anterior",
                      label: aggregateDrilldownParent.label,
                      resultLimit: aggregateDrilldownParent.drilldownLimit,
                      totalCount: aggregateDrilldownParent.rowTotal,
                    }
                  : null
              }
              onReturnToAggregate={aggregateDrilldownParent ? handleReturnToAggregate : undefined}
              isSearching={searchMutation.isPending}
              error={searchError}
              submittedPrompt={lastSubmittedPrompt}
              intentTopicIds={getSearchIntentTopicIds(searchResponse?.interpreted_intent)}
              resultLimit={!isSynthesisWorkspace ? activeSearchLimit : undefined}
              searchModeLevel={searchModeLevel}
              synthesisMode={synthesisMode}
              onSynthesisModeChange={setSynthesisMode}
              onGenerateSynthesis={handleGenerateSynthesisFromResults}
            />
          </div>
        </main>

        <div
          ref={inspectorRegionRef}
          className={`scroll-mt-4 border-l border-bindex-border bg-bindex-light px-4 py-5 max-xl:col-span-2 max-xl:border-l-0 max-xl:border-t max-lg:col-span-1 ${
            usesLongFormScroll ? "xl:sticky xl:top-0 xl:h-screen xl:min-h-0" : "xl:h-screen xl:min-h-0"
          }`}
        >
          <DocumentInspector
            document={currentDocument}
            response={searchResponse}
            personId={personId}
            isRefreshing={detailQuery.isFetching}
            detailError={detailError}
            onRefresh={() => {
              if (!selectedDocumentIsRedacted) {
                detailQuery.refetch();
              }
            }}
            onSelectDocument={handleSelectDocument}
            onRequestAccess={handleRequestAccess}
            searchModeLevel={searchModeLevel}
            activeTab={activeInspectorTab}
            onActiveTabChange={setActiveInspectorTab}
            initialReviewId={linkedReviewId}
          />
        </div>
      </div>
      {accessRequestDocument ? (
        <AccessRequestDialog
          document={accessRequestDocument}
          personId={personId}
          onClose={() => setAccessRequestDocument(null)}
          onApproved={handleAccessRequestApproved}
        />
      ) : null}
    </div>
  );
}

function mergeSearchRankWithDetail(
  searchDocument?: DocumentResult | null,
  detailDocument?: DocumentResult | null,
) {
  if (!detailDocument) {
    return searchDocument ?? null;
  }
  if (!searchDocument) {
    return detailDocument;
  }
  return {
    ...detailDocument,
    rank_score: searchDocument.rank_score,
    query_match_score: searchDocument.query_match_score ?? detailDocument.query_match_score,
    semantic_score: searchDocument.semantic_score ?? detailDocument.semantic_score,
    hybrid_score: searchDocument.hybrid_score ?? detailDocument.hybrid_score,
    retrieval_sources: (searchDocument.retrieval_sources ?? []).length > 0
      ? searchDocument.retrieval_sources
      : detailDocument.retrieval_sources,
    title_content_match_score: searchDocument.title_content_match_score ?? detailDocument.title_content_match_score,
  };
}

function isRedactedDocument(document: DocumentResult) {
  return document.is_redacted === true || document.access.decision === "BLOCKED";
}

function visibleDocumentCount(response?: SearchResponse | null) {
  if (!response) {
    return 0;
  }
  if ((response.answer_type ?? "documents") === "aggregate" && response.aggregate) {
    return response.aggregate.total_visible;
  }
  return response.results.length;
}

function blockedPolicyCount(response?: SearchResponse | null) {
  if (!response) {
    return 0;
  }
  if ((response.answer_type ?? "documents") === "aggregate" && response.aggregate) {
    const visibleRowsBlockedCount = response.aggregate.rows.reduce(
      (total, row) => total + (row.blocked_by_policy_count ?? 0),
      0,
    );
    return Math.max(response.blocked_by_policy_count, visibleRowsBlockedCount);
  }
  return response.blocked_by_policy_count;
}

function aggregateRowTotal(row: SearchAggregateRow) {
  return row.value + (row.blocked_by_policy_count ?? 0);
}

function compactSearchFilters(filters?: SearchFiltersPayload | null): SearchFiltersPayload {
  if (!filters) {
    return {};
  }
  const topics = dedupeStrings(filters.topics ?? []);
  const tags = dedupeStrings(filters.tags ?? []);
  const domains = dedupeStrings([filters.domain ?? "", ...(filters.domains ?? [])]);
  const collections = dedupeStrings([filters.collection ?? "", ...(filters.collections ?? [])]);
  const sensitivityLevels = dedupeStrings([filters.sensitivity_level ?? "", ...(filters.sensitivity_levels ?? [])]);
  const fileTypes = dedupeStrings([filters.file_type ?? "", ...(filters.file_types ?? [])]);
  const compliancePolicies = dedupeStrings([filters.compliance_policy ?? "", ...(filters.compliance_policies ?? [])]);
  const lifecycleStatuses = dedupeStrings([filters.lifecycle_status ?? "", ...(filters.lifecycle_statuses ?? [])]);
  const sourceSystems = dedupeStrings([filters.source_system ?? "", ...(filters.source_systems ?? [])]);
  const encryptionMethods = dedupeStrings([filters.encryption_method ?? "", ...(filters.encryption_methods ?? [])]);
  const compact: SearchFiltersPayload = {};
  if (topics.length > 0) {
    compact.topics = topics;
  }
  if (tags.length > 0) {
    compact.tags = tags;
  }
  if (domains.length > 0) {
    compact.domain = domains[0];
    compact.domains = domains;
  }
  if (collections.length > 0) {
    compact.collection = collections[0];
    compact.collections = collections;
  }
  if (sensitivityLevels.length > 0) {
    compact.sensitivity_level = sensitivityLevels[0];
    compact.sensitivity_levels = sensitivityLevels;
  }
  if (fileTypes.length > 0) {
    compact.file_type = fileTypes[0];
    compact.file_types = fileTypes;
  }
  if (compliancePolicies.length > 0) {
    compact.compliance_policy = compliancePolicies[0];
    compact.compliance_policies = compliancePolicies;
  }
  if (lifecycleStatuses.length > 0) {
    compact.lifecycle_status = lifecycleStatuses[0];
    compact.lifecycle_statuses = lifecycleStatuses;
  }
  if (sourceSystems.length > 0) {
    compact.source_system = sourceSystems[0];
    compact.source_systems = sourceSystems;
  }
  if (encryptionMethods.length > 0) {
    compact.encryption_method = encryptionMethods[0];
    compact.encryption_methods = encryptionMethods;
  }
  if (typeof filters.legal_hold === "boolean") {
    compact.legal_hold = filters.legal_hold;
  }
  if (typeof filters.is_externally_visible === "boolean") {
    compact.is_externally_visible = filters.is_externally_visible;
  }
  if (typeof filters.review_required === "boolean") {
    compact.review_required = filters.review_required;
  }
  if (filters.free_text?.trim()) {
    compact.free_text = filters.free_text.trim();
  }
  return compact;
}

function filtersForAggregateRow(row: SearchAggregateRow, groupBy?: string | null): SearchFiltersPayload | null {
  const key = row.key?.trim();
  if (!key || key === "unknown" || !groupBy) {
    return null;
  }
  switch (groupBy) {
    case "domain":
      return { domain: key, domains: [key] };
    case "collection":
      return { collection: key, collections: [key] };
    case "sensitivity":
      return { sensitivity_level: key, sensitivity_levels: [key] };
    case "file_type":
      return { file_type: key, file_types: [key] };
    case "compliance_policy":
      return { compliance_policy: key, compliance_policies: [key] };
    case "lifecycle_status":
      return { lifecycle_status: key, lifecycle_statuses: [key] };
    case "source_system":
      return { source_system: key, source_systems: [key] };
    case "encryption_method":
      return { encryption_method: key, encryption_methods: [key] };
    case "topic":
      return { topics: [key] };
    case "tag":
      return { tags: [key] };
    default:
      return null;
  }
}

function aggregateDrilldownPrompt(row: SearchAggregateRow, groupBy?: string | null) {
  const label = row.label || row.key || "seleccionados";
  const groupLabel = aggregateGroupLabel(groupBy);
  return `Muéstrame documentos de ${groupLabel} ${label}.`;
}

function aggregateGroupLabel(groupBy?: string | null) {
  const labels: Record<string, string> = {
    domain: "dominio",
    collection: "colección",
    sensitivity: "sensibilidad",
    file_type: "extensión",
    compliance_policy: "compliance",
    lifecycle_status: "ciclo de vida",
    source_system: "origen",
    encryption_method: "protección",
    topic: "topic",
    tag: "tag",
  };
  return groupBy ? labels[groupBy] ?? "filtro" : "filtro";
}

function hasAnySearchFilters(filters?: SearchFiltersPayload | null) {
  return Object.keys(compactSearchFilters(filters)).length > 0;
}

function dedupeStrings(values: string[]) {
  const deduped: string[] = [];
  for (const value of values) {
    const normalized = value.trim();
    if (normalized && !deduped.includes(normalized)) {
      deduped.push(normalized);
    }
  }
  return deduped;
}

function Sidebar() {
  return (
    <aside className="flex flex-col items-center border-r border-bindex-border bg-white px-0 py-5 max-lg:hidden">
      <BindexRailMark />
      <nav className="space-y-2">
        {navItems.map((item, index) => {
          const isActive = index === 0;
          return (
            <button
              key={item.label}
              type="button"
              title={item.label}
              className={`flex h-11 w-11 items-center justify-center rounded-lg border transition ${
                isActive
                  ? "border-bindex-sky/40 bg-bindex-sky/10 text-bindex-core"
                  : "border-transparent text-bindex-grayText hover:border-bindex-border hover:bg-bindex-light hover:text-bindex-core"
              }`}
            >
              <BindexIcon name={item.icon} className="h-5 w-5" />
            </button>
          );
        })}
      </nav>
      <div className="mt-auto pt-8">
        <button
          type="button"
          title="Persona"
          className="flex h-11 w-11 items-center justify-center rounded-lg border border-bindex-border text-bindex-grayText"
        >
          <BindexIcon name="my-profile" className="h-5 w-5" />
        </button>
      </div>
    </aside>
  );
}

function BindexRailMark() {
  return (
    <div
      className="mb-7 flex h-11 w-11 items-center justify-center"
      aria-label="Bindex"
      title="Bindex"
    >
      <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-bindex-core text-[15px] font-black leading-none text-white">
        Bi
      </span>
    </div>
  );
}

function PersonAccountMenu({
  backendStatus,
  isModelLoading = false,
  modelValue,
  models,
  onModelChange,
  personId,
  onPersonIdChange,
}: {
  backendStatus: "online" | "offline" | "checking";
  isModelLoading?: boolean;
  modelValue: string;
  models?: ModelConfig;
  onModelChange: (model: string) => void;
  personId: string;
  onPersonIdChange: (personId: string) => void;
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [isPersonMenuOpen, setIsPersonMenuOpen] = useState(false);
  const [isModelMenuOpen, setIsModelMenuOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const modelOptions = models?.allowed_models ?? (modelValue ? [modelValue] : []);
  const activePerson = findPersonOption(personId);
  const initials = activePerson?.shortLabel ?? initialsFromPersonId(personId);
  const activeName = activePerson?.name ?? personId;
  const activeRole = activePerson?.role ?? "Contexto ABAC manual";
  const selectablePersonOptions = activePerson
    ? demoPersonOptions
    : [
        {
          name: activeName,
          personId,
          role: activeRole,
          shortLabel: initials,
        },
        ...demoPersonOptions,
      ];
  useEffect(() => {
    if (!isOpen) {
      return undefined;
    }

    function handlePointerDown(event: PointerEvent) {
      const target = event.target as Node | null;
      if (target && rootRef.current?.contains(target)) {
        return;
      }
      setIsOpen(false);
      setIsPersonMenuOpen(false);
      setIsModelMenuOpen(false);
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setIsOpen(false);
        setIsPersonMenuOpen(false);
        setIsModelMenuOpen(false);
      }
    }

    document.addEventListener("pointerdown", handlePointerDown);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  function applyPerson(nextPersonInput: string) {
    const normalized = nextPersonInput.trim();
    if (!normalized) {
      return;
    }
    const resolvedPerson = resolvePersonInput(normalized);
    onPersonIdChange(resolvedPerson?.personId ?? normalized);
    setIsOpen(false);
    setIsPersonMenuOpen(false);
    setIsModelMenuOpen(false);
  }

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        data-tour-id="person-control"
        onClick={() =>
          setIsOpen((current) => {
            if (current) {
              setIsPersonMenuOpen(false);
              setIsModelMenuOpen(false);
            }
            return !current;
          })
        }
        className={`group inline-flex h-11 min-w-0 items-center gap-2 rounded-full border bg-white pl-1.5 pr-3 shadow-sm transition hover:border-bindex-sky/70 hover:bg-bindex-sky/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/30 sm:w-[248px] ${
          isOpen ? "border-bindex-sky bg-bindex-sky/10" : "border-bindex-border"
        }`}
        aria-expanded={isOpen}
        aria-haspopup="dialog"
        aria-label={`Cambiar persona ${activeName}`}
        title={activeName}
      >
        <span className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-bindex-core text-[10px] font-black text-white shadow-sm">
          {initials}
          {backendStatus === "online" ? (
            <span
              aria-label="API online"
              className="bindex-api-live-dot absolute right-0.5 top-1 h-1.5 w-1.5 rounded-full bg-[#2D8650] shadow-[0_0_0_1px_rgba(7,33,70,0.08)] ring-2 ring-white"
              role="status"
              title="API online"
            />
          ) : null}
        </span>
        <span className="hidden min-w-0 flex-1 flex-col items-start leading-tight sm:flex">
          <span className="block w-full truncate text-xs font-black text-bindex-navy">{activeName}</span>
          <span className="block w-full truncate text-[10px] font-bold text-bindex-grayText">
            {activeRole}
          </span>
        </span>
        <BindexIcon
          name="up-arrow"
          className={`h-3 w-3 shrink-0 text-bindex-grayText transition ${isOpen ? "" : "rotate-180"}`}
        />
      </button>

      {isOpen ? (
        <div
          role="dialog"
          aria-label="Cambiar persona"
          className="absolute right-0 top-[calc(100%+8px)] z-50 max-h-[calc(100vh-88px)] w-[min(340px,calc(100vw-32px))] overflow-y-auto rounded-xl border border-bindex-border bg-white shadow-[0_18px_48px_rgba(7,33,70,0.16)] max-sm:fixed max-sm:left-4 max-sm:right-4 max-sm:top-20 max-sm:w-auto max-sm:max-h-[calc(100dvh-6rem)]"
        >
          <div className="flex items-start gap-3 border-b border-bindex-border bg-white p-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-bindex-core text-sm font-black text-white">
              {initials}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-base font-black text-bindex-ink">{activeName}</div>
              <div className="mt-0.5 line-clamp-2 text-xs font-semibold leading-4 text-bindex-grayText">
                {activeRole}
              </div>
              <div className="mt-2 inline-flex max-w-full items-center gap-1.5 rounded-md bg-bindex-light px-2 py-1 text-[11px] font-semibold text-bindex-grayText">
                <IconId aria-hidden="true" className="h-3.5 w-3.5 shrink-0 text-bindex-action" stroke={2} />
                <span className="truncate">Persona ID · {personId}</span>
              </div>
            </div>
          </div>

          <div className="grid gap-3 p-3">
            <div className="grid gap-2">
              <button
                type="button"
                data-tour-id="person-input"
                onClick={() => {
                  setIsModelMenuOpen(false);
                  setIsPersonMenuOpen((current) => !current);
                }}
                className={`flex min-h-11 w-full items-center gap-2 rounded-lg border bg-white px-3 py-2.5 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 ${
                  isPersonMenuOpen
                    ? "border-bindex-sky/60 bg-bindex-sky/10 text-bindex-core"
                    : "border-bindex-border text-bindex-ink hover:border-bindex-sky/50 hover:bg-bindex-light hover:text-bindex-core"
                }`}
                aria-expanded={isPersonMenuOpen}
                aria-haspopup="listbox"
                aria-label="Seleccionar persona"
              >
                <BindexIcon name="my-profile" className="h-4 w-4 shrink-0 text-bindex-action" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-black">{activeName}</span>
                </span>
                <BindexIcon
                  name="up-arrow"
                  className={`h-3 w-3 shrink-0 text-bindex-grayText transition ${isPersonMenuOpen ? "" : "rotate-180"}`}
                />
              </button>

              {isPersonMenuOpen ? (
                <div
                  role="listbox"
                  aria-label="Personas demo"
                  className="grid max-h-72 gap-1 overflow-y-auto rounded-xl border border-bindex-border bg-white p-1.5 shadow-[0_14px_32px_rgba(7,33,70,0.12)] max-sm:max-h-[38dvh]"
                >
                  {selectablePersonOptions.map((person) => {
                    const isActive = person.personId === personId;
                    return (
                      <button
                        key={person.personId}
                        type="button"
                        role="option"
                        aria-selected={isActive}
                        onClick={() => applyPerson(person.personId)}
                        className={`grid min-h-10 grid-cols-[28px_minmax(0,1fr)] items-center gap-2 rounded-lg px-2.5 py-2 text-left transition ${
                          isActive
                            ? "bg-bindex-sky/10 text-bindex-core"
                            : "text-bindex-ink hover:bg-bindex-light hover:text-bindex-core"
                        }`}
                      >
                        <span
                          className={`flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-black ${
                            isActive ? "bg-bindex-core text-white" : "bg-bindex-light text-bindex-core"
                          }`}
                        >
                          {isActive ? "✓" : person.shortLabel}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-black">{person.name}</span>
                          <span className="block truncate text-[11px] font-semibold text-bindex-grayText">{person.role}</span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              ) : null}
            </div>

            <div className="grid gap-2 rounded-lg border border-bindex-border bg-white p-2">
              <div className="flex items-center gap-1.5 px-1 text-[11px] font-black uppercase tracking-wide text-bindex-grayText">
                <IconSettings aria-hidden="true" className="h-3.5 w-3.5 text-bindex-action" stroke={2} />
                Configuración
              </div>
              {isModelLoading ? (
                <div className="rounded-md bg-bindex-light px-2.5 py-2 text-xs font-bold text-bindex-grayText">
                  Cargando modelos...
                </div>
              ) : modelOptions.length > 0 ? (
                <div className="grid gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setIsPersonMenuOpen(false);
                      setIsModelMenuOpen((current) => !current);
                    }}
                    className={`flex min-h-11 w-full items-center justify-between gap-3 rounded-lg border px-3 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 ${
                      isModelMenuOpen
                        ? "border-bindex-sky/50 bg-bindex-sky/10 text-bindex-core"
                        : "border-bindex-border bg-white text-bindex-ink hover:border-bindex-sky/50 hover:bg-bindex-light hover:text-bindex-core"
                    }`}
                    aria-expanded={isModelMenuOpen}
                    aria-haspopup="listbox"
                  >
                    <span className="min-w-0">
                      <span className="block text-[11px] font-black uppercase tracking-normal text-bindex-grayText">
                        Modelo activo
                      </span>
                      <span className="mt-0.5 block truncate text-sm font-black">{modelValue}</span>
                    </span>
                    <BindexIcon
                      name="up-arrow"
                      className={`h-3 w-3 shrink-0 text-bindex-grayText transition ${isModelMenuOpen ? "" : "rotate-180"}`}
                    />
                  </button>

                  {isModelMenuOpen ? (
                    <div
                      role="listbox"
                      aria-label="Modelo activo"
                      className="grid max-h-56 gap-1 overflow-y-auto rounded-xl border border-bindex-border bg-white p-1.5 shadow-[0_14px_32px_rgba(7,33,70,0.12)] max-sm:max-h-[30dvh]"
                    >
                      {modelOptions.map((model) => {
                        const isActive = model === modelValue;
                        return (
                          <button
                            key={model}
                            type="button"
                            role="option"
                            aria-selected={isActive}
                            onClick={() => {
                              onModelChange(model);
                              setIsModelMenuOpen(false);
                            }}
                            className={`grid min-h-10 grid-cols-[28px_minmax(0,1fr)] items-center gap-2 rounded-lg px-2.5 py-2 text-left transition ${
                              isActive
                                ? "bg-bindex-sky/10 text-bindex-core"
                                : "text-bindex-ink hover:bg-bindex-light hover:text-bindex-core"
                            }`}
                          >
                            <span
                              className={`flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-black ${
                                isActive ? "bg-bindex-core text-white" : "bg-bindex-light text-transparent"
                              }`}
                              aria-hidden="true"
                            >
                              ✓
                            </span>
                            <span className="truncate text-sm font-black">{model}</span>
                          </button>
                        );
                      })}
                    </div>
                  ) : null}
                </div>
              ) : (
                <div className="rounded-md bg-bindex-light px-2.5 py-2 text-xs font-bold text-bindex-grayText">
                  Sin modelos disponibles
                </div>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function findPersonOption(personId: string) {
  return demoPersonOptions.find((person) => person.personId === personId.trim());
}

function resolvePersonInput(input: string) {
  const normalized = normalizePersonSearch(input);
  if (!normalized) {
    return null;
  }
  return (
    demoPersonOptions.find((person) => normalizePersonSearch(person.personId) === normalized) ??
    demoPersonOptions.find((person) => normalizePersonSearch(person.name) === normalized) ??
    demoPersonOptions.find((person) => normalizePersonSearch(person.name).includes(normalized)) ??
    null
  );
}

function normalizePersonSearch(value: string) {
  return value.trim().toLowerCase();
}

function initialsFromPersonId(personId: string) {
  const clean = personId.replace(/^P_?/, "").replace(/[^A-Z0-9]/gi, "");
  return (clean.slice(0, 2) || "P").toUpperCase();
}

function preferredModelForSearchMode(level: SearchModeLevel, models?: { default_model: string; synthesis_default_model?: string | null; allowed_models: string[] }) {
  if (!models) {
    return "";
  }
  if (
    level === "level_3"
    && models.synthesis_default_model
    && models.allowed_models.includes(models.synthesis_default_model)
  ) {
    return models.synthesis_default_model;
  }
  return models.default_model;
}

function streamingSynthesisResponse({
  prompt,
  model,
  synthesisMode,
  status,
}: {
  prompt: string;
  model?: string | null;
  synthesisMode: SynthesisMode;
  status: SearchLevel3StreamStatus;
}): SearchResponse {
  return {
    thread_id: null,
    answer_type: "synthesis",
    results: [],
    applied_filters: {},
    blocked_by_policy_count: 0,
    model_used: model ?? null,
    answer_markdown: "",
    citations: [],
    review_insights: [],
    evidence_documents: [],
    blocked_evidence_count: 0,
    synthesis_mode: synthesisMode,
    template_version: null,
    stream_status: status,
    debug: {
      prompt,
      attempted_queries: [],
    },
  };
}

function mergeStreamingSynthesisState({
  current,
  prompt,
  model,
  synthesisMode,
  status,
}: {
  current: SearchResponse | null;
  prompt: string;
  model?: string | null;
  synthesisMode: SynthesisMode;
  status: SearchLevel3StreamStatus;
}) {
  const base = current ?? streamingSynthesisResponse({ prompt, model, synthesisMode, status });
  const streamStatus = mergeSearchLevel3StreamStatus(base.stream_status, status);
  return {
    ...base,
    answer_type: "synthesis",
    model_used: base.model_used ?? model ?? null,
    synthesis_mode: base.synthesis_mode ?? synthesisMode,
    stream_status: streamStatus,
    blocked_evidence_count: streamStatus.blocked_evidence_count ?? base.blocked_evidence_count,
  };
}

function appendStreamingSynthesisDelta({
  current,
  prompt,
  model,
  synthesisMode,
  text,
}: {
  current: SearchResponse | null;
  prompt: string;
  model?: string | null;
  synthesisMode: SynthesisMode;
  text: string;
}) {
  const base =
    current ??
    streamingSynthesisResponse({
      prompt,
      model,
      synthesisMode,
      status: {
        stage: "synthesizing",
        message: "Redactando síntesis con evidencia autorizada...",
      },
    });
  return {
    ...base,
    answer_type: "synthesis",
    answer_markdown: `${base.answer_markdown ?? ""}${text}`,
    stream_status: {
      ...base.stream_status,
      stage: "synthesizing",
      message: "Redactando síntesis con evidencia autorizada...",
    },
  };
}

function mergeSearchLevel3StreamStatus(
  previous: SearchLevel3StreamStatus | null | undefined,
  next: SearchLevel3StreamStatus,
): SearchLevel3StreamStatus {
  return {
    ...next,
    visible_evidence_count: next.visible_evidence_count ?? previous?.visible_evidence_count,
    blocked_evidence_count: next.blocked_evidence_count ?? previous?.blocked_evidence_count,
    review_insight_count: next.review_insight_count ?? previous?.review_insight_count,
  };
}
