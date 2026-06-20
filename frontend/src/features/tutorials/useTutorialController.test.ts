import { describe, expect, it } from "vitest";

import { isTutorialCompletionMet } from "./useTutorialController";

const baseSnapshot = {
  answerType: null,
  hasResults: false,
  hasSelectedDocument: false,
  activeInspectorTab: "summary" as const,
  searchErrorDetail: null,
  searchErrorReason: null,
  targetExists: () => false,
};

describe("tutorial completion checks", () => {
  it("matches aggregate answer steps", () => {
    expect(
      isTutorialCompletionMet(
        { type: "answer_type", answerType: "aggregate" },
        { ...baseSnapshot, answerType: "aggregate" },
      ),
    ).toBe(true);
  });

  it("accepts blocked intent from guided answers or structured backend guardrails", () => {
    expect(
      isTutorialCompletionMet(
        { type: "blocked_intent" },
        { ...baseSnapshot, answerType: "guided_limit" },
      ),
    ).toBe(true);
    expect(
      isTutorialCompletionMet(
        { type: "blocked_intent" },
        {
          ...baseSnapshot,
          searchErrorDetail: "invalid_intent",
          searchErrorReason: "security_guardrail_triggered",
        },
      ),
    ).toBe(true);
    expect(
      isTutorialCompletionMet(
        { type: "blocked_intent" },
        { ...baseSnapshot, searchErrorDetail: "invalid_intent", searchErrorReason: "unsupported_intent" },
      ),
    ).toBe(false);
  });

  it("checks inspector tab and DOM target completion separately", () => {
    expect(
      isTutorialCompletionMet(
        { type: "inspector_tab", tab: "debug" },
        { ...baseSnapshot, activeInspectorTab: "debug" },
      ),
    ).toBe(true);
    expect(
      isTutorialCompletionMet(
        { type: "target_exists", targetId: "debug-tab" },
        { ...baseSnapshot, targetExists: (targetId) => targetId === "debug-tab" },
      ),
    ).toBe(true);
  });
});
