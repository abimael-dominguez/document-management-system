import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  bindexTutorials,
  getTutorialById,
  getTutorialStep,
  type TutorialAction,
  type TutorialCompletion,
  type TutorialInspectorTab,
} from "../../domain/tutorials";
import type { SearchModeLevel } from "../../domain/search";
import type { ApiClientError } from "../../shared/api/client";
import type { DocumentResult, SearchResponse, SynthesisMode } from "../../shared/api/types";

export type TutorialRuntime = {
  searchModeLevel: SearchModeLevel;
  isSearching: boolean;
  searchResponse?: SearchResponse | null;
  searchError?: ApiClientError | null;
  selectedDocument?: DocumentResult | null;
  activeInspectorTab: TutorialInspectorTab;
  resetSearchState: () => void;
  setPrompt: (prompt: string) => void;
  setPersonId: (personId: string) => void;
  runSearch: (prompt: string) => void;
  setSearchModeLevel: (level: SearchModeLevel) => void;
  setSynthesisMode: (mode: SynthesisMode) => void;
  setInspectorTab: (tab: TutorialInspectorTab) => void;
  selectFirstResult: () => void;
};

export type TutorialController = ReturnType<typeof useTutorialController>;

export function useTutorialController(runtime: TutorialRuntime) {
  const [activeTutorialId, setActiveTutorialId] = useState<string | null>(null);
  const [activeStepIndex, setActiveStepIndex] = useState(0);
  const [targetPoll, setTargetPoll] = useState(0);
  const appliedStepRef = useRef<string | null>(null);

  const activeTutorial = useMemo(() => getTutorialById(activeTutorialId), [activeTutorialId]);
  const activeStep = useMemo(() => getTutorialStep(activeTutorialId, activeStepIndex), [activeTutorialId, activeStepIndex]);
  const totalSteps = activeTutorial?.steps.length ?? 0;

  const runAction = useCallback(
    (action: TutorialAction) => {
      switch (action.type) {
        case "set_search_mode":
          runtime.setSearchModeLevel(action.level);
          break;
        case "set_synthesis_mode":
          runtime.setSynthesisMode(action.mode);
          break;
        case "set_person_id":
          runtime.setPersonId(action.personId);
          break;
        case "set_prompt":
          runtime.setPrompt(action.prompt);
          break;
        case "run_search":
          runtime.runSearch(action.prompt);
          break;
        case "set_inspector_tab":
          runtime.setInspectorTab(action.tab);
          break;
        case "scroll_inspector_top": {
          const scrollInspectorTop = () => {
            const inspectorBody = document.querySelector<HTMLElement>('[data-tour-id="document-inspector-body"]');
            inspectorBody?.scrollTo({ top: 0, behavior: "auto" });
          };
          scrollInspectorTop();
          window.requestAnimationFrame(scrollInspectorTop);
          window.setTimeout(scrollInspectorTop, 80);
          window.setTimeout(scrollInspectorTop, 180);
          break;
        }
        case "select_first_result":
          runtime.selectFirstResult();
          break;
        case "click_target": {
          const target = document.querySelector<HTMLElement>(`[data-tour-id="${action.targetId}"]`);
          target?.click();
          break;
        }
      }
    },
    [runtime],
  );

  useEffect(() => {
    if (!activeTutorial || !activeStep) {
      return;
    }
    const stepKey = `${activeTutorial.id}:${activeStep.id}`;
    if (appliedStepRef.current === stepKey) {
      return;
    }
    appliedStepRef.current = stepKey;
    activeStep.enterActions?.forEach(runAction);
  }, [activeStep, activeTutorial, runAction]);

  useEffect(() => {
    if (!activeTutorialId) {
      return undefined;
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setActiveTutorialId(null);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [activeTutorialId]);

  useEffect(() => {
    if (!activeTutorialId) {
      return undefined;
    }
    const interval = window.setInterval(() => setTargetPoll((value) => value + 1), 350);
    return () => window.clearInterval(interval);
  }, [activeTutorialId]);

  const isStepComplete = useMemo(() => {
    if (!activeStep?.completion) {
      return true;
    }
    return isTutorialCompletionMet(activeStep.completion, {
      answerType: runtime.searchResponse?.answer_type ?? null,
      hasResults: (runtime.searchResponse?.results.length ?? 0) > 0,
      hasSelectedDocument: Boolean(runtime.selectedDocument),
      activeInspectorTab: runtime.activeInspectorTab,
      searchErrorDetail: runtime.searchError?.detail ?? null,
      searchErrorReason: getBackendErrorReason(runtime.searchError?.body),
      targetExists: (targetId) => Boolean(document.querySelector(`[data-tour-id="${targetId}"]`)),
    });
    // targetPoll intentionally keeps DOM-target completion fresh.
  }, [
    activeStep?.completion,
    runtime.activeInspectorTab,
    runtime.searchError?.detail,
    runtime.searchResponse?.answer_type,
    runtime.searchResponse?.results.length,
    runtime.selectedDocument,
    targetPoll,
  ]);

  const canGoBack = Boolean(activeTutorial && activeStepIndex > 0);
  const isLastStep = Boolean(activeTutorial && activeStepIndex === totalSteps - 1);

  function startTutorial(tutorialId: string) {
    const tutorial = getTutorialById(tutorialId);
    if (!tutorial) {
      return;
    }
    runtime.resetSearchState();
    appliedStepRef.current = null;
    setActiveTutorialId(tutorialId);
    setActiveStepIndex(0);
  }

  function closeTutorial() {
    setActiveTutorialId(null);
  }

  function goBack() {
    if (!canGoBack) {
      return;
    }
    appliedStepRef.current = null;
    setActiveStepIndex((current) => Math.max(0, current - 1));
  }

  function goNext() {
    if (!activeTutorial) {
      return;
    }
    if (activeStepIndex >= activeTutorial.steps.length - 1) {
      setActiveTutorialId(null);
      return;
    }
    appliedStepRef.current = null;
    setActiveStepIndex((current) => current + 1);
  }

  function runPrimaryAction() {
    if (!activeStep) {
      return;
    }
    if (isStepComplete || !activeStep.primaryAction) {
      goNext();
      return;
    }
    runAction(activeStep.primaryAction);
  }

  return {
    tutorials: bindexTutorials,
    activeTutorial,
    activeStep,
    activeStepIndex,
    totalSteps,
    isActive: Boolean(activeTutorial && activeStep),
    isLastStep,
    isStepComplete,
    isSearching: runtime.isSearching,
    canGoBack,
    startTutorial,
    closeTutorial,
    goBack,
    goNext,
    runPrimaryAction,
  };
}

type CompletionSnapshot = {
  answerType: string | null;
  hasResults: boolean;
  hasSelectedDocument: boolean;
  activeInspectorTab: TutorialInspectorTab;
  searchErrorDetail: string | null;
  searchErrorReason: string | null;
  targetExists: (targetId: string) => boolean;
};

export function isTutorialCompletionMet(completion: TutorialCompletion, snapshot: CompletionSnapshot) {
  switch (completion.type) {
    case "answer_type":
      return snapshot.answerType === completion.answerType;
    case "blocked_intent":
      return (
        snapshot.answerType === "guided_limit"
        || (snapshot.searchErrorDetail === "invalid_intent" && snapshot.searchErrorReason === "security_guardrail_triggered")
      );
    case "has_results":
      return snapshot.hasResults;
    case "has_selected_document":
      return snapshot.hasSelectedDocument;
    case "inspector_tab":
      return snapshot.activeInspectorTab === completion.tab;
    case "target_exists":
      return snapshot.targetExists(completion.targetId);
  }
}

function getBackendErrorReason(body: unknown) {
  if (typeof body !== "object" || body === null || !("detail" in body)) {
    return null;
  }
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail !== "object" || detail === null || !("reason" in detail)) {
    return null;
  }
  const reason = (detail as { reason?: unknown }).reason;
  return typeof reason === "string" ? reason : null;
}
