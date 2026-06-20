import type { AccessDecision } from "../shared/api/types";

export type { AccessDecision };

export function isAccessDeniedDecision(access?: AccessDecision | null) {
  return access?.decision?.toLowerCase().includes("denied") ?? false;
}

export function isOverrideDecision(access?: AccessDecision | null) {
  return access?.decision === "ALLOWED_BY_OVERRIDE";
}

export function formatAccessDecision(decision?: string | null) {
  if (!decision) {
    return "Access pending";
  }

  const knownDecisions: Record<string, string> = {
    ALLOWED_BY_DIRECT_ACCESS: "Allowed by direct access",
    ALLOWED_BY_OVERRIDE: "Allowed by override",
    ALLOWED_BY_ORG_POLICY: "Allowed by org policy",
    BLOCKED: "Blocked",
    DENIED_BY_ORG_POLICY: "Denied by org policy",
    BLOCKED_BY_ORG_POLICY: "Blocked by org policy",
    NO_ACCESS: "No access",
    ACCESS_DENIED: "Access denied",
  };

  if (knownDecisions[decision]) {
    return knownDecisions[decision];
  }

  const normalized = decision.toLowerCase().replaceAll("_", " ");
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}
