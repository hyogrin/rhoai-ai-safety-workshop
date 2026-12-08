import type { components } from "@/lib/generated-types/workshop";

export type Action = components["schemas"]["Action"];
export type ActionRequest = components["schemas"]["ActionRequest"];
export type ActionResult = components["schemas"]["ActionResult"];
export type Check = components["schemas"]["Check"];
export type RunView = components["schemas"]["RunView"];

const PREFIX = "/api/v1/workshop";

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`Workshop API returned HTTP ${status}`);
  }
}

async function fetchRun(path: string, options?: RequestInit): Promise<RunView> {
  const response = await fetch(`${PREFIX}${path}`, {
    ...options,
    cache: "no-store",
  });
  if (!response.ok) throw new ApiError(response.status);
  const run: RunView | Omit<RunView, "llm_configured"> = await response.json();
  return "llm_configured" in run
    ? run
    : { ...run, llm_configured: run.gemma_configured };
}

export function getRun(signal?: AbortSignal) {
  return fetchRun("/run", { signal });
}

export async function getIdentity(
  signal: AbortSignal,
): Promise<components["schemas"]["OpenShiftIdentity"]> {
  const response = await fetch(`${PREFIX}/identity`, {
    cache: "no-store",
    signal,
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.json();
}

export function submitAction(request: ActionRequest) {
  return fetchRun("/actions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
}

export function resetRun() {
  return fetchRun("/run", { method: "DELETE" });
}
