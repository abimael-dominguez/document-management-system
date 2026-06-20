export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "";

export const DEFAULT_PERSON_ID = import.meta.env.VITE_DEFAULT_PERSON_ID ?? "P007";
