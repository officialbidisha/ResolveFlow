import { issueLabel } from "../issueUrl";
import type { Run } from "../run";

function summary({ phase, result, error }: Run): string {
  if (phase === "analyzing") return "Analyzing";
  if (phase !== "idle") return "Sending your decision for";
  if (!result) return error ? "Did not finish:" : "";
  if (result.pending_approval) return "Waiting for your decision:";
  return "Latest result:";
}

/** Shown on the list so a run is never lost by going back to it. */
export function RunBar({ run, onOpen }: { run: Run; onOpen: () => void }) {
  return (
    <div className="notice run-bar">
      <p role="status">
        {run.phase !== "idle" && <span className="spinner" aria-hidden="true" />} {summary(run)}{" "}
        <span className="mono">{issueLabel(run.issue)}</span>
      </p>
      <button type="button" className="btn btn-secondary" onClick={onOpen}>
        Open run
      </button>
    </div>
  );
}
