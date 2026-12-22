import type { ReviewOutcome, ReviewResult } from "../types";

const OUTCOMES: Record<ReviewOutcome, string> = {
  approve: "Passed",
  escalate_to_human: "Escalated to a human",
  reject_retrieve_more: "Needs more evidence",
};

// What each check really tests; see graph/nodes/independent_review.py.
const CHECKS = [
  { key: "groundedness_ok", name: "Grounded", detail: "Needs at least one cited source, all of them retrieved and relevant." },
  { key: "risk_ok", name: "Low enough risk", detail: "Needs low or medium severity. High always goes to a human." },
  { key: "permission_ok", name: "Permitted action", detail: "Must be a comment or a label, nothing else." },
] as const;

export function ReviewCard({ review }: { review: ReviewResult }) {
  return (
    <section className="card" aria-labelledby="review-title">
      <div className="card-head">
        <h2 id="review-title">Independent review</h2>
        <span className={`tag ${review.outcome === "approve" ? "tag-write" : "tag-gate"}`}>
          {OUTCOMES[review.outcome]}
        </span>
      </div>
      <ul className="checks">
        {CHECKS.map((check) => (
          <li key={check.key}>
            <span className={`check-verdict ${review[check.key] ? "check-ok" : "check-fail"}`}>
              {review[check.key] ? "Pass" : "Fail"}
            </span>
            <span>
              <strong>{check.name}</strong> <span className="dim">{check.detail}</span>
            </span>
          </li>
        ))}
      </ul>
      <h3>Reviewer's notes</h3>
      <p className="prose">{review.reasoning}</p>
    </section>
  );
}
