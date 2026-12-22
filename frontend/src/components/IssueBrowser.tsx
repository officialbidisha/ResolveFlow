import { useMemo, useState } from "react";
import type { CuratedIssue } from "../issues";
import { issueLabel } from "../issueUrl";
import type { IssueRef } from "../issueUrl";
import { ROUTES, ROUTE_KEYS } from "../routes";
import type { Classification } from "../types";
import { IssueRow } from "./IssueRow";

interface Props {
  issues: CuratedIssue[];
  busy: boolean;
  onAnalyze: (issue: IssueRef) => void;
}

type RouteFilter = Classification | "all";

export function IssueBrowser({ issues, busy, onAnalyze }: Props) {
  const [query, setQuery] = useState("");
  const [repo, setRepo] = useState("all");
  const [route, setRoute] = useState<RouteFilter>("all");

  const repos = useMemo(() => [...new Set(issues.map((i) => i.repo))].sort(), [issues]);

  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const matchesOther = issues.filter((issue) => {
    const text = `${issueLabel(issue)} ${issue.title} ${issue.summary}`.toLowerCase();
    return (repo === "all" || issue.repo === repo) && words.every((w) => text.includes(w));
  });
  const visible = matchesOther.filter((i) => route === "all" || i.route === route);
  const filtered = words.length > 0 || repo !== "all" || route !== "all";

  function clear() {
    setQuery("");
    setRepo("all");
    setRoute("all");
  }

  const routeOptions: { value: RouteFilter; name: string; explanation?: string; count: number }[] = [
    { value: "all", name: "Any route", count: matchesOther.length },
    ...ROUTE_KEYS.map((key) => ({
      value: key,
      ...ROUTES[key],
      count: matchesOther.filter((i) => i.route === key).length,
    })),
  ];

  return (
    <section className="browser" aria-labelledby="browser-title">
      <div className="browser-head">
        <h2 id="browser-title" tabIndex={-1}>
          Or pick an open-source issue
        </h2>
        <p>
          These are real issues in projects other people maintain. The route shown is the one we expected when the list
          was made; the run decides from the issue as it is now.
        </p>
        {issues.some((i) => i.indexed) && (
          <p>
            "Repo indexed" means past issues from that project are searchable, so a diagnosis has related material to
            cite. Without it, a diagnosis is more likely to be escalated to a human.
          </p>
        )}
      </div>

      <div className="filters" role="search" aria-label="Filter issues">
        <div className="filter">
          <label htmlFor="issue-search">Search</label>
          <input
            id="issue-search"
            className="field"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Title, summary or number"
          />
        </div>
        <div className="filter">
          <label htmlFor="issue-repo">Repository</label>
          <select id="issue-repo" className="field" value={repo} onChange={(e) => setRepo(e.target.value)}>
            <option value="all">All repositories</option>
            {repos.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>
        <fieldset className="filter route-filter">
          <legend>Expected route</legend>
          {routeOptions.map((option) => (
            <label key={option.value} className="route-option">
              <input
                type="radio"
                name="route"
                value={option.value}
                checked={route === option.value}
                onChange={() => setRoute(option.value)}
              />
              <span className="route-name">{option.name}</span>
              <span className="route-count">
                {option.count}
                <span className="sr-only"> matching</span>
              </span>
              {option.explanation && <span className="route-explanation">{option.explanation}</span>}
            </label>
          ))}
        </fieldset>
      </div>

      <div className="issue-results">
        <div className="results-bar">
          <p role="status">
            {visible.length === issues.length
              ? `${issues.length} issues`
              : `${visible.length} of ${issues.length} issues`}
          </p>
          {filtered && (
            <button type="button" className="btn btn-quiet" onClick={clear}>
              Clear filters
            </button>
          )}
        </div>
        {visible.length > 0 ? (
          <ul className="issue-list">
            {visible.map((issue) => (
              <IssueRow key={issueLabel(issue)} issue={issue} busy={busy} onAnalyze={onAnalyze} />
            ))}
          </ul>
        ) : (
          <div className="empty">
            <p>
              <strong>{filtered ? "No issues match these filters." : "The list is empty right now."}</strong>
            </p>
            <p>
              {filtered
                ? "Clear the filters to see the full list, or paste any public issue URL above."
                : "Paste any public issue URL above."}
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
