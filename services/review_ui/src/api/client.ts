import type { components } from "./schema";

export type ClaimView = components["schemas"]["ClaimView"];
export type QueueItem = components["schemas"]["QueueItem"];
export type DecisionInput = components["schemas"]["DecisionInput"];
export type Route = components["schemas"]["Route"];
export type CoveragePosition = components["schemas"]["CoveragePosition"];

export const ROUTES: Route[] = ["FAST_TRACK", "DESK", "FIELD", "SIU"];
export const COVERAGES: CoveragePosition[] = ["COVERED", "PARTIAL", "NOT_COVERED", "NEEDS_INFO"];

const BASE = import.meta.env.VITE_GATEWAY_URL ?? "http://localhost:8000";
// Dev-only static token; real sign-in arrives with the GCP identity work in Phase 4.
const TOKEN = import.meta.env.VITE_REVIEWER_TOKEN ?? "dev-reviewer-token";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${TOKEN}`,
      ...init?.headers,
    },
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return (await res.json()) as T;
}

export const api = {
  queue: () => request<QueueItem[]>("/api/review/queue"),
  claim: (id: string) => request<ClaimView>(`/api/claims/${encodeURIComponent(id)}`),
  decide: (id: string, body: DecisionInput) =>
    request<{ claim_id: string; status: string }>(
      `/api/claims/${encodeURIComponent(id)}/decision`,
      { method: "POST", body: JSON.stringify(body) },
    ),
};
