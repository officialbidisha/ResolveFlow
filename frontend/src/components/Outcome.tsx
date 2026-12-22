import type { ReactNode } from "react";
import { issueLabel, issueUrl } from "../issueUrl";
import type { IssueRef } from "../issueUrl";
import { ROUTES } from "../routes";
import type { GraphResult } from "../types";
import { ExternalLink } from "./ExternalLink";

// A button, not an #approval link: a hash change would add a history entry
// and break the Back handling in App.
function goToApproval() {
  const heading = document.getElementById("approval-title");
  heading?.focus({ preventScroll: true });
  heading?.scrollIntoView({ block: "start" });
}

type Tone = "gate" | "write" | "neutral";

function describe(
  result: GraphResult,
  issue: IssueRef,
  decisionFailed: boolean,
): { tone: Tone; title: string; body: ReactNode } {
  const { execution_result: execution, review_result: review } = result;

  if (execution) {
    const comment = execution.comment;
    if (comment?.status === "in_progress") {
      return {
        tone: "gate",
        title: "Your comment is still being posted",
        body: (
          <p>
            An earlier request for this run is already posting it, and its result is not known yet.{" "}
            <ExternalLink href={issueUrl(issue)}>Check the issue on GitHub</ExternalLink> before doing anything else.
          </p>
        ),
      };
    }
    const link =
      comment?.html_url ?? (comment?.id != null ? `${issueUrl(issue)}#issuecomment-${comment.id}` : issueUrl(issue));
    return {
      tone: "write",
      title: "Comment posted to GitHub",
      body: (
        <>
          <p>
            It is now public on {issueLabel(issue)}.{" "}
            <ExternalLink href={link}>
              View {comment?.id != null ? `comment #${comment.id}` : "the issue"}
            </ExternalLink>
          </p>
          {execution.label_error && (
            <p>
              The label could not be added. Anyone signed in can comment, but labels need triage or write access to the
              repository, which you probably do not have here.
            </p>
          )}
        </>
      ),
    };
  }

  if (result.rejected) {
    return { tone: "neutral", title: "Rejected", body: <p>Nothing was posted to GitHub. This run is finished.</p> };
  }

  if (result.pending_approval) {
    return {
      tone: "gate",
      title: "A comment is ready for your decision",
      body: (
        <p>
          {result.classification === "deterministic"
            ? "A linked pull request has a failing check, so this is a fixed triage note. No model was used."
            : "The diagnosis passed the independent review."}{" "}
          {decisionFailed
            ? "Your last decision could not be confirmed, so check the issue before trying again."
            : "Nothing has been posted."}{" "}
          <button type="button" className="link" onClick={goToApproval}>
            Go to the proposed comment
          </button>
        </p>
      ),
    };
  }

  if (result.classification === "human_review") {
    return {
      tone: "neutral",
      title: "This one is left to a human",
      body: (
        <p>
          The issue already has a proper description, and no failing check was found on a linked pull request.
          ResolveFlow leaves issues like this to people by design, so no diagnosis was attempted and there is nothing to
          post.
        </p>
      ),
    };
  }

  if (review?.outcome === "escalate_to_human") {
    return {
      tone: "gate",
      title: "Escalated to a human",
      body: <p>The diagnosis did not pass every review check, so no comment was proposed. There is nothing to approve.</p>,
    };
  }

  if (review?.outcome === "reject_retrieve_more") {
    return {
      tone: "gate",
      title: "The review asked for more evidence",
      body: <p>The diagnosis was not strong enough to act on, so no comment was proposed.</p>,
    };
  }

  return { tone: "neutral", title: "The run finished", body: <p>No action was proposed and nothing was posted.</p> };
}

interface Props {
  result: GraphResult;
  issue: IssueRef;
  expectedRoute: GraphResult["classification"];
  decisionFailed: boolean;
}

export function Outcome({ result, issue, expectedRoute, decisionFailed }: Props) {
  const { tone, title, body } = describe(result, issue, decisionFailed);
  const actual = result.classification;
  return (
    <section className={`outcome outcome-${tone}`} aria-labelledby="run-status">
      <h2 id="run-status" tabIndex={-1}>
        {title}
      </h2>
      {body}
      {expectedRoute && actual && expectedRoute !== actual && (
        <p className="outcome-note">
          The list expected "{ROUTES[expectedRoute].name}", but this run sorted the issue as "{ROUTES[actual].name}". The
          issue may have changed since the list was made.
        </p>
      )}
    </section>
  );
}
