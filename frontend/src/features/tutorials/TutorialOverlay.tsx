import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";
import { CheckCircle2, ChevronLeft, ChevronRight, Hourglass, Send, X } from "lucide-react";

import type { TutorialController } from "./useTutorialController";

type SpotlightRect = {
  top: number;
  left: number;
  width: number;
  height: number;
};

type TutorialOverlayProps = {
  controller: TutorialController;
};

export function TutorialOverlay({ controller }: TutorialOverlayProps) {
  const step = controller.activeStep;
  const [rect, setRect] = useState<SpotlightRect | null>(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  useEffect(() => {
    if (!controller.isActive || !controller.activeTutorial?.targetDurationSeconds) {
      setElapsedSeconds(0);
      return undefined;
    }

    const startedAt = Date.now();
    setElapsedSeconds(0);
    const interval = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - startedAt) / 1000));
    }, 500);

    return () => window.clearInterval(interval);
  }, [controller.isActive, controller.activeTutorial?.id, controller.activeTutorial?.targetDurationSeconds]);

  useEffect(() => {
    if (!controller.isActive || !step?.targetId) {
      setRect(null);
      return undefined;
    }

    let frame = 0;
    let retryTimeout = 0;
    const measureTarget = () => {
      const target = document.querySelector<HTMLElement>(`[data-tour-id="${step.targetId}"]`);
      if (!target) {
        setRect(null);
        return;
      }
      const nextRect = target.getBoundingClientRect();
      const padding = 8;
      setRect({
        top: Math.max(8, nextRect.top - padding),
        left: Math.max(8, nextRect.left - padding),
        width: nextRect.width + padding * 2,
        height: nextRect.height + padding * 2,
      });
    };
    const scrollToTarget = (attempt = 0) => {
      const target = document.querySelector<HTMLElement>(`[data-tour-id="${step.targetId}"]`);
      if (!target) {
        if (attempt < 10) {
          retryTimeout = window.setTimeout(() => scrollToTarget(attempt + 1), 80);
        } else {
          setRect(null);
        }
        return;
      }
      target.scrollIntoView({ block: "center", inline: "center", behavior: "smooth" });
      window.setTimeout(measureTarget, 220);
    };

    frame = window.requestAnimationFrame(scrollToTarget);
    window.addEventListener("resize", measureTarget);
    window.addEventListener("scroll", measureTarget, true);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(retryTimeout);
      window.removeEventListener("resize", measureTarget);
      window.removeEventListener("scroll", measureTarget, true);
    };
  }, [controller.isActive, controller.activeStepIndex, step?.targetId]);

  const bubbleStyle = useMemo(() => getBubbleStyle(rect), [rect]);

  if (!controller.isActive || !controller.activeTutorial || !step) {
    return null;
  }

  const primaryLabel = getPrimaryLabel(controller);
  const targetDurationSeconds = controller.activeTutorial.targetDurationSeconds;
  const timerProgress = targetDurationSeconds
    ? Math.min(100, Math.round((elapsedSeconds / targetDurationSeconds) * 100))
    : 0;
  const isOverTarget = Boolean(targetDurationSeconds && elapsedSeconds > targetDurationSeconds);

  return (
    <div className="pointer-events-none fixed inset-0 z-[80]" aria-live="polite">
      {rect ? (
        <div
          className="absolute rounded-xl border border-bindex-sky bg-white/5 shadow-[0_0_0_9999px_rgba(7,33,70,0.38),0_18px_46px_rgba(7,33,70,0.24),0_0_0_4px_rgba(72,174,243,0.14),inset_0_1px_0_rgba(255,255,255,0.65)] transition-all duration-200"
          style={{
            top: rect.top,
            left: rect.left,
            width: rect.width,
            height: rect.height,
          }}
        />
      ) : (
        <div className="absolute inset-0 bg-bindex-navy/38" />
      )}

      <section
        className="pointer-events-auto absolute max-h-[calc(100vh-2rem)] w-[380px] max-w-[calc(100vw-2rem)] overflow-y-auto rounded-2xl border border-bindex-sky/25 bg-white p-5 shadow-[0_30px_80px_rgba(7,33,70,0.28),0_0_0_1px_rgba(72,174,243,0.22),inset_0_1px_0_rgba(255,255,255,0.96)] before:pointer-events-none before:absolute before:inset-x-6 before:top-0 before:h-0.5 before:rounded-full before:bg-bindex-sky before:content-['']"
        style={bubbleStyle}
        role="dialog"
        aria-label={step.title}
      >
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="text-[10.5px] font-black uppercase tracking-[0.04em] text-bindex-grayText">
              {controller.activeTutorial.group} · {controller.activeStepIndex + 1} de {controller.totalSteps}
            </div>
            <h2 className="mt-1 text-[17px] font-black leading-6 text-bindex-navy">{step.title}</h2>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {targetDurationSeconds ? (
              <span
                className={`inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[11px] font-black tabular-nums shadow-[inset_0_1px_0_rgba(255,255,255,0.8)] ${
                  isOverTarget
                    ? "border-amber-200 bg-amber-50 text-amber-700"
                    : "border-bindex-sky/25 bg-bindex-sky/5 text-bindex-grayText"
                }`}
                title={`Objetivo: ${formatTutorialTime(targetDurationSeconds)}`}
              >
                <TutorialHourglass progress={timerProgress} isOverTarget={isOverTarget} />
                <span>{formatTutorialTime(elapsedSeconds)} / {formatTutorialTime(targetDurationSeconds)}</span>
              </span>
            ) : null}
            <button
              type="button"
              onClick={controller.closeTutorial}
              className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-bindex-border/70 bg-white/80 text-bindex-grayText shadow-sm transition hover:border-bindex-sky hover:bg-bindex-sky/10 hover:text-bindex-core focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
              aria-label="Cerrar tutorial"
              title="Cerrar"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <p className="mt-4 text-sm font-semibold leading-6 text-bindex-grayText">{step.body}</p>

        {step.closingLine ? (
          <div className="mt-4 rounded-lg border-l-2 border-bindex-sky bg-bindex-sky/5 px-3 py-2.5 text-sm font-black leading-5 text-bindex-core">
            {step.closingLine}
          </div>
        ) : null}

        <div className="mt-5 flex items-center gap-2">
          {Array.from({ length: controller.totalSteps }).map((_, index) => (
            <span
              key={index}
              className={`h-1 flex-1 rounded-full transition-colors ${
                index <= controller.activeStepIndex ? "bg-bindex-sky" : "bg-bindex-light/80"
              }`}
            />
          ))}
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <div className="min-h-5">
            {controller.isStepComplete && step.completion ? (
              <span className="inline-flex items-center gap-1.5 text-[11px] font-black text-bindex-correct">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {step.completedLabel ?? "Paso listo"}
              </span>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            {step.completionCtaLabel && controller.isStepComplete ? (
              <button
                type="button"
                onClick={(event) => event.preventDefault()}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-bindex-correct/30 bg-bindex-correct/10 px-3 text-xs font-black text-bindex-correct shadow-[0_8px_18px_rgba(45,134,80,0.08)] transition hover:border-bindex-correct/45 hover:bg-bindex-correct/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-correct/25"
                aria-label={step.completionCtaLabel}
                title="Botón de cierre visual del pitch"
              >
                <Send className="h-3.5 w-3.5" />
                {step.completionCtaLabel}
              </button>
            ) : null}
            <button
              type="button"
              onClick={controller.goBack}
              disabled={!controller.canGoBack}
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-bindex-border/80 bg-white px-3.5 text-xs font-black text-bindex-grayText shadow-sm transition hover:border-bindex-sky hover:text-bindex-core disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Atrás
            </button>
            <button
              type="button"
              onClick={controller.runPrimaryAction}
              disabled={controller.isSearching}
              className="inline-flex h-9 items-center gap-1.5 rounded-full bg-bindex-core px-4 text-xs font-black text-white shadow-[0_10px_24px_rgba(7,33,70,0.18)] transition hover:bg-bindex-navy hover:shadow-[0_12px_28px_rgba(7,33,70,0.22)] disabled:cursor-wait disabled:bg-bindex-light disabled:text-bindex-grayText disabled:shadow-none"
            >
              {controller.isSearching ? "Consultando..." : primaryLabel}
              {!controller.isSearching ? <ChevronRight className="h-3.5 w-3.5" /> : null}
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}

function formatTutorialTime(totalSeconds: number) {
  const safeSeconds = Math.max(0, Math.floor(totalSeconds));
  const minutes = Math.floor(safeSeconds / 60);
  const seconds = safeSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

function TutorialHourglass({
  isOverTarget,
  progress,
}: {
  isOverTarget: boolean;
  progress: number;
}) {
  const safeProgress = Math.max(0, Math.min(100, progress));

  return (
    <span
      aria-hidden="true"
      className={`relative h-4 w-3.5 shrink-0 overflow-hidden ${
        isOverTarget ? "text-amber-700" : "text-bindex-core/70"
      }`}
    >
      <span
        className={`absolute inset-0 transition-transform duration-500 ease-out ${
          isOverTarget ? "bg-amber-300" : "bg-bindex-sky/75"
        }`}
        style={{
          clipPath: "polygon(14% 0, 86% 0, 56% 50%, 86% 100%, 14% 100%, 44% 50%)",
          transform: `translateY(${100 - safeProgress}%)`,
        }}
      />
      <Hourglass className="absolute inset-0 h-4 w-3.5" strokeWidth={2.1} />
    </span>
  );
}

function getPrimaryLabel(controller: TutorialController) {
  const step = controller.activeStep;
  if (!step) {
    return "Continuar";
  }
  if (controller.isStepComplete || !step.primaryAction) {
    return controller.isLastStep ? "Finalizar" : "Continuar";
  }
  return step.primaryLabel ?? "Continuar";
}

function getBubbleStyle(rect: SpotlightRect | null): CSSProperties {
  const viewportWidth = window.innerWidth;
  const viewportHeight = window.innerHeight;
  const bubbleWidth = Math.min(380, viewportWidth - 32);
  const bubbleHeight = 290;
  const margin = 16;

  if (viewportWidth < 640) {
    return {
      bottom: margin,
      left: Math.max(margin, (viewportWidth - bubbleWidth) / 2),
    };
  }

  if (!rect) {
    return {
      top: Math.max(margin, (viewportHeight - bubbleHeight) / 2),
      left: Math.max(margin, (viewportWidth - bubbleWidth) / 2),
    };
  }

  const canPlaceRight = rect.left + rect.width + bubbleWidth + margin < viewportWidth;
  const canPlaceLeft = rect.left - bubbleWidth - margin > margin;
  const canPlaceBelow = rect.top + rect.height + bubbleHeight + margin < viewportHeight;

  const top = Math.min(Math.max(margin, rect.top), viewportHeight - bubbleHeight - margin);
  if (canPlaceRight) {
    return { top, left: rect.left + rect.width + margin };
  }
  if (canPlaceLeft) {
    return { top, left: rect.left - bubbleWidth - margin };
  }
  if (canPlaceBelow) {
    return { top: rect.top + rect.height + margin, left: Math.min(Math.max(margin, rect.left), viewportWidth - bubbleWidth - margin) };
  }
  return {
    top: Math.max(margin, rect.top - bubbleHeight - margin),
    left: Math.min(Math.max(margin, rect.left), viewportWidth - bubbleWidth - margin),
  };
}
