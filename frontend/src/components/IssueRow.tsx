import type { CuratedIssue } from "../issues";
import { issueLabel, issueUrl } from "../issueUrl";
import type { IssueRef } from "../issueUrl";
import { ExternalLink } from "./ExternalLink";
import { RouteTag } from "./RouteTag";

interface Props {
  issue: CuratedIssue;
  busy: boolean;
  onAnalyze: (issue: IssueRef) => void;
}

export function IssueRow({ issue, busy, onAnalyze }: Props) {
  const name = issueLabel(issue);
  return (
    <li className="issue-row">
      <div className="issue-text">
        <p className="issue-ref mono">{name}</p>
        <h3>{issue.title}</h3>
        <p className="issue-summary">{issue.summary}</p>
        <div className="issue-meta">
          <RouteTag route={issue.route} prefix="Expected:" />
          {issue.indexed && <span className="tag">Repo indexed</span>}
        </div>
      </div>
      <div className="issue-actions">
        <button
          type="button"
          className="btn btn-secondary"
          data-issue={name}
          aria-label={`Analyze ${name}`}
          disabled={busy}
          onClick={() => onAnalyze({ repo: issue.repo, number: issue.number })}
        >
          Analyze
        </button>
        <ExternalLink href={issueUrl(issue)}>
          View<span className="sr-only"> {name}</span> on GitHub
        </ExternalLink>
      </div>
    </li>
  );
}
