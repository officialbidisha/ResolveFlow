import type { IssueRef } from "./issueUrl";
import { issueUrl } from "./issueUrl";

// Signing in leaves the page, so remember what the visitor was about to
// analyze and prefill it on return. Storage can be unavailable; losing the
// prefill is harmless.
const KEY = "resolveflow:pending-issue";

export function rememberIssue(issue: IssueRef): void {
  try {
    sessionStorage.setItem(KEY, issueUrl(issue));
  } catch {
    /* see above */
  }
}

export function recallIssueUrl(): string {
  try {
    return sessionStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

export function forgetIssue(): void {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* see above */
  }
}
