import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { issueUrlProblem, parseIssueUrl } from "../issueUrl";
import type { IssueRef } from "../issueUrl";

interface Props {
  initialUrl: string;
  restored: boolean; // the URL was carried across a sign-in
  busy: boolean;
  onAnalyze: (issue: IssueRef) => void;
}

export function AnalyzeForm({ initialUrl, restored, busy, onAnalyze }: Props) {
  const [url, setUrl] = useState(initialUrl);
  const [problem, setProblem] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const issue = parseIssueUrl(url.trim());
    if (!issue) {
      setProblem(issueUrlProblem(url));
      inputRef.current?.focus();
      return;
    }
    setProblem(null);
    onAnalyze(issue);
  }

  return (
    <form className="analyze-form" onSubmit={handleSubmit} noValidate>
      <label htmlFor="issue-url">Paste a GitHub issue URL</label>
      <div className="analyze-row">
        <input
          ref={inputRef}
          id="issue-url"
          className="field mono"
          type="url"
          inputMode="url"
          autoComplete="off"
          spellCheck={false}
          value={url}
          onChange={(e) => {
            setUrl(e.target.value);
            setProblem(null);
          }}
          placeholder="https://github.com/owner/repo/issues/123"
          aria-invalid={problem !== null}
          aria-describedby={problem ? "issue-url-problem" : undefined}
        />
        <button type="submit" className="btn btn-primary" disabled={busy}>
          Analyze
        </button>
      </div>
      {restored && !problem && url === initialUrl && (
        <p className="field-hint">This is the issue you chose before signing in. Press Analyze to start.</p>
      )}
      {problem && (
        <p className="field-problem" id="issue-url-problem" role="alert">
          {problem}
        </p>
      )}
    </form>
  );
}
