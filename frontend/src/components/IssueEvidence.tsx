import type { Evidence } from "../types";

export function IssueEvidence({ evidence }: { evidence: Evidence }) {
  return (
    <aside className="evidence" aria-labelledby="evidence-title">
      <h2 id="evidence-title">What was read</h2>
      <h3>Labels</h3>
      {evidence.labels.length > 0 ? (
        <ul className="labels">
          {evidence.labels.map((label) => (
            <li key={label} className="tag">
              {label}
            </li>
          ))}
        </ul>
      ) : (
        <p className="dim">None</p>
      )}
      {evidence.body ? (
        <details>
          <summary>Issue description</summary>
          <p className="prose">{evidence.body}</p>
        </details>
      ) : (
        <p className="dim">The issue has no description.</p>
      )}
      {evidence.comments.length > 0 && (
        <details>
          <summary>Comments ({evidence.comments.length})</summary>
          <ul className="comments">
            {evidence.comments.map((comment, i) => (
              <li key={i} className="prose">
                {comment}
              </li>
            ))}
          </ul>
        </details>
      )}
    </aside>
  );
}
