import type { IssueRef } from "./issueUrl";
import type { Phase } from "./pipeline";
import type { GraphResult } from "./types";

export interface Run {
  issue: IssueRef;
  phase: Phase;
  result: GraphResult | null;
  error: string | null;
}
