import { useEffect, useRef } from "react";
import { GITHUB_LOGIN_URL } from "../api";
import { issueLabel } from "../issueUrl";
import type { IssueRef } from "../issueUrl";
import { GithubIcon } from "./icons";

interface Props {
  issue: IssueRef;
  expired: boolean;
  onClose: () => void;
}

export function SignInDialog({ issue, expired, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal();
  }, []);

  // Always close natively and unmount on the close event: that is what returns
  // focus to the button that opened the dialog.
  return (
    <dialog ref={ref} className="dialog" aria-labelledby="signin-title" onClose={onClose}>
      <h2 id="signin-title">{expired ? "Sign in again to continue" : "Sign in to analyze this issue"}</h2>
      <p className="mono dialog-issue">{issueLabel(issue)}</p>
      <p>
        ResolveFlow reads the issue as you, so it needs your GitHub account. GitHub will ask you to allow access to
        public repositories. Nothing is posted unless you read the exact comment and approve it.
      </p>
      <p>Each account can run 30 analyses a day.</p>
      <div className="dialog-actions">
        <a className="btn btn-primary" href={GITHUB_LOGIN_URL}>
          <GithubIcon />
          Sign in with GitHub
        </a>
        <button type="button" className="btn btn-secondary" onClick={() => ref.current?.close()}>
          Keep browsing
        </button>
      </div>
    </dialog>
  );
}
