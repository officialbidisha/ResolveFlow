import type { IssueRef } from "../issueUrl";
import { issueLabel } from "../issueUrl";
import type { Phase } from "../pipeline";
import type { ProposedAction } from "../types";

interface Props {
  action: ProposedAction;
  issue: IssueRef;
  login: string | null;
  phase: Phase;
  error: string | null;
  onDecide: (approved: boolean) => void;
}

export function ApprovalGate({ action, issue, login, phase, error, onDecide }: Props) {
  const deciding = phase !== "idle";
  return (
    <section className="card card-gate" aria-labelledby="approval-title">
      <h2 id="approval-title" tabIndex={-1}>Post this comment?</h2>
      <div className="gate-warning" id="approval-warning">
        <p>
          <strong>
            Approving posts a public comment on {issue.repo}, as {login ?? "your GitHub account"}.
          </strong>
        </p>
        <p>
          This is a real project, and its maintainers may be notified and have to read it. Approve only if the comment
          is useful to them. If you are only trying ResolveFlow out, choose Reject.
        </p>
      </div>
      <h3>Exact comment for {issueLabel(issue)}</h3>
      <pre className="proposed-comment" tabIndex={0} aria-label="Proposed comment">
        {action.comment}
      </pre>
      <p className="dim">
        {action.label && (
          <>
            It will also try to add the label <span className="mono">{action.label}</span>, which only works if you can
            triage this repository.{" "}
          </>
        )}
        A hidden marker is added to the comment so it cannot be posted twice.
      </p>
      {error && (
        <div className="notice notice-error" role="alert">
          <p>
            <strong>We could not confirm your decision.</strong> {error}
          </p>
          <p>If you approved, check the issue on GitHub first. Approving again will not post a second comment.</p>
        </div>
      )}
      <div className="gate-actions">
        <button type="button" className="btn btn-secondary" disabled={deciding} onClick={() => onDecide(false)}>
          {phase === "rejecting" ? "Rejecting" : "Reject, post nothing"}
        </button>
        <button
          type="button"
          className="btn btn-approve"
          disabled={deciding}
          aria-describedby="approval-warning"
          onClick={() => onDecide(true)}
        >
          {phase === "approving" && <span className="spinner" aria-hidden="true" />}
          {phase === "approving" ? "Posting to GitHub" : "Approve and post publicly"}
        </button>
      </div>
      <p className="sr-only" role="status">
        {phase === "approving" ? "Posting the comment." : phase === "rejecting" ? "Rejecting." : ""}
      </p>
    </section>
  );
}
