import type { Classification } from "./types";

// Plain-language versions of the rules in graph/nodes/classify.py.
export const ROUTES: Record<Classification, { name: string; explanation: string }> = {
  ai_investigation: {
    name: "AI diagnosis",
    explanation:
      "The report has very little detail. A model drafts a diagnosis, and a separate review checks it before you decide.",
  },
  deterministic: {
    name: "Failing CI",
    explanation:
      "A linked pull request has a failing check. No model is used; you get a fixed triage note to approve or reject.",
  },
  human_review: {
    name: "Left to a human",
    explanation: "Everything else. The run stops after sorting the issue, and nothing is drafted or posted.",
  },
};

export const ROUTE_KEYS = Object.keys(ROUTES) as Classification[];
