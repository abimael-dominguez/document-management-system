import { describe, expect, it } from "vitest";

import { bindexTutorials, tutorialGroups } from "./tutorials";

describe("Bindex tutorial catalog", () => {
  it("keeps unique tutorial and step identifiers", () => {
    const tutorialIds = new Set<string>();

    for (const tutorial of bindexTutorials) {
      expect(tutorialIds.has(tutorial.id)).toBe(false);
      tutorialIds.add(tutorial.id);

      const stepIds = new Set<string>();
      for (const step of tutorial.steps) {
        expect(stepIds.has(step.id)).toBe(false);
        stepIds.add(step.id);
      }
    }
  });

  it("keeps the pitch path across L1, L2, and L3", () => {
    const pitchTutorials = bindexTutorials.filter((tutorial) => tutorial.group === "Pitch");
    const pitchLevels = pitchTutorials.map((tutorial) => tutorial.level);

    expect(pitchLevels).toEqual(["level_1", "level_2", "level_3"]);
    expect(pitchTutorials.map((tutorial) => tutorial.title)).toEqual([
      "Pitch (L1): permisos y guardrail",
      "Pitch (L2): plataforma en 30 segundos",
      "Pitch (L3): decisión con evidencia",
    ]);
  });

  it("keeps pitch tutorial proof points visible", () => {
    const pitchL2 = bindexTutorials.find((tutorial) => tutorial.id === "pitch-sl2-plataforma-30s");
    const pitchL3 = bindexTutorials.find((tutorial) => tutorial.id === "pitch-sl3-evidencia-90s");

    expect(pitchL2?.steps[pitchL2.steps.length - 1]?.targetId).toBe("reviews-panel");
    expect(pitchL3?.steps[pitchL3.steps.length - 1]?.completionCtaLabel).toBe("Enviar Reporte");
  });

  it("covers the expected executive demo groups", () => {
    const groups = new Set(bindexTutorials.map((tutorial) => tutorial.group));

    for (const group of tutorialGroups) {
      expect(groups.has(group)).toBe(true);
    }
  });

  it("keeps Pitch first, then the executive demo groups", () => {
    expect(tutorialGroups).toEqual([
      "Pitch",
      "Calidad",
      "Cumplimiento",
      "Gobierno",
      "Integración",
      "Productividad",
      "Recomendaciones",
      "Seguridad",
    ]);
  });

  it("uses concrete prompts for every search action", () => {
    for (const tutorial of bindexTutorials) {
      for (const step of tutorial.steps) {
        if (step.primaryAction?.type === "run_search") {
          expect(step.primaryAction.prompt.trim().length).toBeGreaterThan(10);
        }
      }
    }
  });
});
