export interface IssueRef {
  repo: string;
  number: number;
}

// Same pattern as _ISSUE_URL_RE in graph/nodes/fetch_evidence.py, so the
// client never rejects a URL the backend would accept.
const ISSUE_URL_RE = /github\.com\/([^/]+\/[^/]+)\/issues\/(\d+)/;

export function parseIssueUrl(text: string): IssueRef | null {
  const match = ISSUE_URL_RE.exec(text);
  return match ? { repo: match[1], number: Number(match[2]) } : null;
}

export function issueUrlProblem(text: string): string | null {
  const value = text.trim();
  if (!value) return "Paste the URL of a GitHub issue first.";
  if (parseIssueUrl(value)) return null;
  if (/github\.com\/[^/]+\/[^/]+\/pull\/\d+/.test(value)) {
    return "That is a pull request. Paste an issue URL, with /issues/ in the path.";
  }
  if (/github\.com\//.test(value)) {
    return "That link does not point to a single issue. It should end in /issues/ and a number.";
  }
  return "That is not a GitHub issue URL. It should look like https://github.com/owner/repo/issues/123.";
}

export function issueUrl({ repo, number }: IssueRef): string {
  return `https://github.com/${repo}/issues/${number}`;
}

export function issueLabel({ repo, number }: IssueRef): string {
  return `${repo}#${number}`;
}
