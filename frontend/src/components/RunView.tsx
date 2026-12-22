import { useEffect, useRef, useState } from "react";
import { CURATED_ISSUES } from "../issues";
import { issueLabel, issueUrl } from "../issueUrl";
import type { Run } from "../run";
import { ApprovalGate } from "./ApprovalGate";
import { DiagnosisCard } from "./DiagnosisCard";
import { ExternalLink } from "./ExternalLink";
import { IssueEvidence } from "./IssueEvidence";
import { Outcome } from "./Outcome";
import { Pipeline } from "./Pipeline";
import { ReviewCard } from "./ReviewCard";
import { RouteTag } from "./RouteTag";

const SLOW_AFTER_MS = 12_000;

function Working() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);
  return (
    <section className="outcome outcome-reason" aria-labelledby="run-status">
      <h2 id="run-status" tabIndex={-1}>
        <span className="spinner" aria-hidden="true" /> Analyzing the issue
      </h2>
      <p>The steps run on the server and report back together when they finish. Nothing is posted during analysis.</p>
      <p role="status">
        {slow ? "Still working. If the server was asleep, waking it can add up to a minute." : ""}
      </p>
    </section>
  );
}

interface Props {
  run: Run;
  login: string | null;
  onBack: () => void;
  onRetry: () => void;
  onDecide: (approved: boolean) => void;
}

export function RunView({ run, login, onBack, onRetry, onDecide }: Props) {
  const { issue, phase, result, error } = run;
  const rootRef = useRef<HTMLDivElement>(null);
  const failed = !result && error !== null;

  // Changes exactly when there is a new outcome to read, so focus moves then
  // and not while a decision is in flight.
  const moment = !result
    ? failed
      ? "failed"
      : "working"
    : `${result.thread_id}:${result.execution_result ? "posted" : result.rejected ? "rejected" : "result"}`;

  useEffect(() => {
    window.scrollTo({ top: 0 });
    rootRef.current?.querySelector<HTMLElement>("#run-status")?.focus({ preventScroll: true });
  }, [moment]);

  const curated = CURATED_ISSUES.find((i) => i.repo === issue.repo && i.number === issue.number);
  const title = result?.evidence?.title || curated?.title || "GitHub issue";

  return (
    <div className="run" ref={rootRef}>
      <button type="button" className="btn btn-quiet back" onClick={onBack}>
        <span aria-hidden="true">←</span> Back to issues
      </button>

      <div className="run-head">
        <p className="mono issue-ref">{issueLabel(issue)}</p>
        <h1>{title}</h1>
        <div className="issue-meta">
          {result?.classification && <RouteTag route={result.classification} prefix="Route:" />}
          <ExternalLink href={issueUrl(issue)}>View on GitHub</ExternalLink>
        </div>
      </div>

      <Pipeline result={result} phase={phase} failed={failed} />

      <div className={result?.evidence ? "run-body" : undefined}>
        <div className="run-main">
          {!result && !failed && <Working />}
          {failed && (
            <section className="outcome outcome-error" role="alert" aria-labelledby="run-status">
              <h2 id="run-status" tabIndex={-1}>
                The analysis did not finish
              </h2>
              <p className="prose">{error}</p>
              <p>Nothing was posted to GitHub.</p>
              <div className="outcome-actions">
                <button type="button" className="btn btn-primary" onClick={onRetry}>
                  Try again
                </button>
                <button type="button" className="btn btn-secondary" onClick={onBack}>
                  Choose another issue
                </button>
              </div>
            </section>
          )}
          {result && (
            <>
              <Outcome result={result} issue={issue} expectedRoute={curated?.route ?? null} decisionFailed={error !== null} />
              {result.diagnosis && <DiagnosisCard diagnosis={result.diagnosis} />}
              {result.review_result && <ReviewCard review={result.review_result} />}
              {result.pending_approval && (
                <ApprovalGate
                  action={result.pending_approval.proposed_action}
                  issue={issue}
                  login={login}
                  phase={phase}
                  error={error}
                  onDecide={onDecide}
                />
              )}
              {!result.pending_approval && (
                <button type="button" className="btn btn-secondary another" onClick={onBack}>
                  Analyze another issue
                </button>
              )}
            </>
          )}
        </div>
        {result?.evidence && <IssueEvidence evidence={result.evidence} />}
      </div>
    </div>
  );
}
