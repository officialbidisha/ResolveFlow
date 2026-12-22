import type { GraphResult } from "./types";

export type Phase = "analyzing" | "approving" | "rejecting" | "idle";
export type StepStatus = "pending" | "underway" | "active" | "done" | "skipped" | "stopped";

export const PIPELINE_STEPS = ["Fetch", "Classify", "Diagnose", "Review", "Approve", "Execute"] as const;

// Mirrors the graph in graph/build.py. Steps a route never reaches are
// "skipped" rather than left "pending" forever.
export function pipelineStatuses(result: GraphResult | null, phase: Phase, failed: boolean): StepStatus[] {
  if (!result) {
    // /api/analyze is one request with no progress events, so the first four
    // steps are shown as underway together instead of faking a position.
    const early: StepStatus = failed ? "stopped" : "underway";
    return [early, early, early, early, "pending", "pending"];
  }

  const usesModel = result.classification === "ai_investigation";
  const diagnose: StepStatus = !usesModel ? "skipped" : result.diagnosis ? "done" : "pending";
  const review: StepStatus = !usesModel ? "skipped" : result.review_result ? "done" : "pending";

  let approve: StepStatus = "skipped";
  let execute: StepStatus = "skipped";
  if (result.execution_result) {
    approve = execute = "done";
  } else if (result.rejected) {
    approve = "done";
  } else if (result.pending_approval) {
    approve = phase === "approving" ? "done" : "active";
    execute = phase === "approving" ? "active" : "pending";
  }

  return ["done", result.classification ? "done" : "pending", diagnose, review, approve, execute];
}
