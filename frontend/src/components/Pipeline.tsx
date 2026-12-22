import { PIPELINE_STEPS, pipelineStatuses } from "../pipeline";
import type { Phase, StepStatus } from "../pipeline";
import type { GraphResult } from "../types";

const STATUS_TEXT: Record<StepStatus, string> = {
  pending: "Not started",
  underway: "Underway",
  active: "Current",
  done: "Done",
  skipped: "Skipped",
  stopped: "Unknown",
};

export function Pipeline({ result, phase, failed }: { result: GraphResult | null; phase: Phase; failed: boolean }) {
  const statuses = pipelineStatuses(result, phase, failed);
  return (
    <ol className="pipeline" aria-label="Steps in this run">
      {PIPELINE_STEPS.map((step, i) => (
        <li key={step} className={`step step-${statuses[i]}`} aria-current={statuses[i] === "active" ? "step" : undefined}>
          <span className="step-name">{step}</span>
          <span className="step-status">
            {step === "Approve" && statuses[i] === "active" ? "Your turn" : STATUS_TEXT[statuses[i]]}
          </span>
        </li>
      ))}
    </ol>
  );
}
