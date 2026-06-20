import { describe, expect, it } from "vitest";

import { demoPromptGroupsByLevel, demoPromptGroupsForMode, synthesisModeOptions } from "./search";

describe("Search discovery prompt catalog", () => {
  it("binds every Level 3 demo prompt to an explicit synthesis mode", () => {
    const level3Prompts = demoPromptGroupsByLevel.level_3.flatMap((group) => group.prompts);

    expect(level3Prompts.length).toBeGreaterThan(0);
    for (const prompt of level3Prompts) {
      expect(prompt.synthesisMode).toBeTruthy();
    }
  });

  it("covers every synthesis mode with at least one Level 3 demo prompt", () => {
    const promptModes = new Set(
      demoPromptGroupsByLevel.level_3
        .flatMap((group) => group.prompts)
        .map((prompt) => prompt.synthesisMode),
    );

    for (const option of synthesisModeOptions) {
      expect(promptModes.has(option.id)).toBe(true);
    }
  });

  it("shows only prompts for the active output lens in Level 3", () => {
    const groups = demoPromptGroupsForMode("level_3", "document_recommender");
    const prompts = groups.flatMap((group) => group.prompts);

    expect(groups.map((group) => group.title)).toEqual(["Document Recommender"]);
    expect(prompts.length).toBeGreaterThan(0);
    expect(prompts.every((prompt) => prompt.synthesisMode === "document_recommender")).toBe(true);
  });

  it("keeps Level 1 demo prompts independent from output lens", () => {
    const groups = demoPromptGroupsForMode("level_1", "document_recommender");

    expect(groups).toEqual(demoPromptGroupsByLevel.level_1);
  });
});
