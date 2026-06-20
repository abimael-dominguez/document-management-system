import type { PropsWithChildren } from "react";

type Tone = "blue" | "aqua" | "green" | "amber" | "red" | "neutral" | "purple";

const toneClassName: Record<Tone, string> = {
  blue: "border-bindex-sky/40 bg-bindex-sky/10 text-bindex-core",
  aqua: "border-bindex-aqua/40 bg-bindex-aqua/10 text-bindex-core",
  green: "border-bindex-correct/30 bg-bindex-correct/10 text-bindex-correct",
  amber: "border-amber-200 bg-amber-50 text-amber-700",
  red: "border-bindex-incorrect/30 bg-bindex-incorrect/10 text-bindex-incorrect",
  neutral: "border-bindex-border bg-bindex-light text-bindex-grayText",
  purple: "border-bindex-core/30 bg-bindex-core/5 text-bindex-core",
};

type StatusPillProps = PropsWithChildren<{
  tone?: Tone;
  className?: string;
}>;

export function StatusPill({ children, tone = "neutral", className = "" }: StatusPillProps) {
  return (
    <span
      className={`inline-flex h-6 items-center gap-1 rounded-md border px-2 text-[11px] font-semibold ${toneClassName[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export function accessTone(decision?: string | null): Tone {
  if (!decision) {
    return "neutral";
  }
  if (decision.includes("DENIED") || decision.includes("BLOCKED")) {
    return "red";
  }
  if (decision.includes("OVERRIDE")) {
    return "purple";
  }
  if (decision.includes("DIRECT") || decision.includes("ALLOWED")) {
    return "green";
  }
  return "blue";
}
