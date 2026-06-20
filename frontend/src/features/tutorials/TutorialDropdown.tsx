import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { BookOpen, ChevronDown } from "lucide-react";

import { tutorialGroups } from "../../domain/tutorials";
import type { BindexTutorial, TutorialGroup } from "../../domain/tutorials";

type TutorialDropdownProps = {
  tutorials: BindexTutorial[];
  onStartTutorial: (tutorialId: string) => void;
};

export function TutorialDropdown({ tutorials, onStartTutorial }: TutorialDropdownProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [expandedGroup, setExpandedGroup] = useState<TutorialGroup | null>(null);
  const [panelLayout, setPanelLayout] = useState<{
    left: number;
    maxHeight: number;
    top: number;
    width: number;
  } | null>(null);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const groupedTutorials = useMemo(
    () =>
      tutorialGroups
        .map((group) => ({
          group,
          tutorials: tutorials.filter((tutorial) => tutorial.group === group),
        }))
        .filter((group) => group.tutorials.length > 0),
    [tutorials],
  );

  useLayoutEffect(() => {
    if (!isOpen) {
      return undefined;
    }

    function handlePointerDown(event: PointerEvent) {
      const target = event.target as Node | null;
      if (target && rootRef.current?.contains(target)) {
        return;
      }
      setIsOpen(false);
      setExpandedGroup(null);
    }

    document.addEventListener("pointerdown", handlePointerDown);
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) {
      return undefined;
    }

    function measurePanel() {
      const buttonRect = buttonRef.current?.getBoundingClientRect();
      const viewportWidth = window.innerWidth;
      const viewportHeight = window.innerHeight;
      const margin = 16;
      const gap = 8;
      const isMobile = viewportWidth < 640;
      const width = isMobile
        ? Math.max(280, viewportWidth - margin * 2)
        : Math.min(420, viewportWidth - margin * 2);
      const preferredLeft = buttonRect
        ? isMobile
          ? margin
          : buttonRect.right - width
        : margin;
      const left = Math.min(Math.max(margin, preferredLeft), Math.max(margin, viewportWidth - width - margin));
      const preferredTop = buttonRect ? buttonRect.bottom + gap : 80;
      const top = Math.min(Math.max(margin, preferredTop), Math.max(margin, viewportHeight - 280));
      const maxHeight = Math.max(260, viewportHeight - top - margin);

      setPanelLayout({ left, maxHeight, top, width });
    }

    measurePanel();
    window.addEventListener("resize", measurePanel);
    window.addEventListener("scroll", measurePanel, true);
    return () => {
      window.removeEventListener("resize", measurePanel);
      window.removeEventListener("scroll", measurePanel, true);
    };
  }, [isOpen]);

  return (
    <div ref={rootRef} className="relative" data-tour-id="tutorial-menu">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => {
          setIsOpen((current) => {
            setExpandedGroup(null);
            setPanelLayout(null);
            return !current;
          });
        }}
        className={`inline-flex h-10 items-center gap-2 rounded-lg border px-3 text-xs font-black shadow-sm transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 ${
          isOpen
            ? "border-bindex-sky bg-bindex-sky/10 text-bindex-core"
            : "border-bindex-border bg-white text-bindex-navy hover:border-bindex-sky hover:text-bindex-core"
        }`}
        aria-expanded={isOpen}
      >
        <BookOpen className="h-4 w-4" />
        Tutoriales
      </button>

      {isOpen && panelLayout ? (
        <div
          className="fixed z-50 overflow-y-auto rounded-xl border border-bindex-border bg-white p-3 shadow-panel"
          style={{
            left: panelLayout.left,
            maxHeight: panelLayout.maxHeight,
            top: panelLayout.top,
            width: panelLayout.width,
          }}
        >
          <div className="border-b border-bindex-border px-2 pb-3">
            <div className="text-sm font-black text-bindex-navy">Tutoriales</div>
            <p className="mt-1 text-xs font-semibold leading-5 text-bindex-grayText">
              Descubre conocimiento gobernado en pocos pasos.
            </p>
          </div>

          <div className="mt-3 grid gap-3 pr-1">
            {groupedTutorials.map((group) => (
              <section key={group.group} className="grid gap-2">
                <button
                  type="button"
                  aria-expanded={expandedGroup === group.group}
                  aria-controls={`tutorial-group-${group.group}`}
                  onClick={() =>
                    setExpandedGroup((current) => (current === group.group ? null : group.group))
                  }
                  className={`flex min-h-11 items-center justify-between gap-3 rounded-lg border px-3 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40 ${
                    expandedGroup === group.group
                      ? "border-bindex-sky/50 bg-bindex-sky/10 text-bindex-core"
                      : "border-bindex-border bg-white text-bindex-grayText hover:border-bindex-sky/50 hover:bg-bindex-light hover:text-bindex-core"
                  }`}
                >
                  <span className="min-w-0">
                    <span className="block truncate text-[11px] font-black uppercase tracking-normal">
                      {group.group}
                    </span>
                    <span className="mt-0.5 block text-[11px] font-semibold text-bindex-grayText">
                      {group.tutorials.length} tutorial{group.tutorials.length === 1 ? "" : "es"}
                    </span>
                  </span>
                  <ChevronDown
                    className={`h-4 w-4 shrink-0 transition-transform ${
                      expandedGroup === group.group ? "rotate-180 text-bindex-core" : "text-bindex-grayText"
                    }`}
                  />
                </button>

                {expandedGroup === group.group ? (
                  <div id={`tutorial-group-${group.group}`} className="grid gap-2">
                    {group.tutorials.map((tutorial) => (
                      <button
                        key={tutorial.id}
                        type="button"
                        onClick={() => {
                          setIsOpen(false);
                          setExpandedGroup(null);
                          onStartTutorial(tutorial.id);
                        }}
                        className="group grid grid-cols-[minmax(0,1fr)_44px] items-center gap-4 rounded-lg border border-transparent px-3 py-3 text-left transition hover:border-bindex-sky/50 hover:bg-bindex-sky/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bindex-sky/40"
                      >
                        <span className="min-w-0">
                          <span className="block text-sm font-black leading-5 text-bindex-ink">{tutorial.title}</span>
                          <span className="mt-1 block text-xs font-semibold leading-5 text-bindex-grayText">
                            {tutorial.description}
                          </span>
                          <span className="mt-2 inline-flex rounded-full border border-bindex-border bg-white px-2 py-0.5 text-[10px] font-black text-bindex-grayText">
                            {tutorialLevelLabel(tutorial.level)}
                          </span>
                        </span>
                        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-[14px] border border-bindex-sky/35 bg-white text-bindex-action shadow-[inset_0_0_0_1px_rgba(20,100,165,0.08)] transition group-hover:-translate-y-0.5 group-hover:border-bindex-sky group-hover:bg-bindex-sky/10 group-hover:text-bindex-core group-hover:shadow-sm">
                          <RoundedPlayMark className="h-6 w-6" />
                        </span>
                      </button>
                    ))}
                  </div>
                ) : null}
              </section>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function tutorialLevelLabel(level: BindexTutorial["level"]) {
  if (level === "level_1") {
    return "Instant";
  }
  if (level === "level_2") {
    return "Hybrid";
  }
  return "Generative";
}

function RoundedPlayMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true" focusable="false">
      <path
        d="M8.7 7.25c0-1.08 1.18-1.75 2.08-1.17l6.48 4.16c.82.53.82 1.72 0 2.25l-6.48 4.16c-.9.58-2.08-.09-2.08-1.17V7.25Z"
        fill="currentColor"
      />
      <path
        d="M10.2 8.45v6.02l4.7-3.01-4.7-3.01Z"
        fill="white"
        opacity="0.22"
      />
    </svg>
  );
}
