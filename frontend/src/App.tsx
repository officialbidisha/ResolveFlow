import { useEffect, useRef, useState } from "react";
import { ApiError, analyze, logout, resume } from "./api";
import { AnalyzeForm } from "./components/AnalyzeForm";
import { ExternalLink } from "./components/ExternalLink";
import { Header } from "./components/Header";
import { IssueBrowser } from "./components/IssueBrowser";
import { RunBar } from "./components/RunBar";
import { RunView } from "./components/RunView";
import { ServerNotice } from "./components/ServerNotice";
import { SignInDialog } from "./components/SignInDialog";
import { CURATED_ISSUES } from "./issues";
import { issueLabel, issueUrl } from "./issueUrl";
import type { IssueRef } from "./issueUrl";
import { forgetIssue, recallIssueUrl, rememberIssue } from "./pendingIssue";
import type { Run } from "./run";
import { useAuth } from "./useAuth";

type View = "browse" | "run";

const messageOf = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong.");
const isSignedOut = (err: unknown) => err instanceof ApiError && err.status === 401;

export default function App() {
  const { auth, recheck, markSignedOut } = useAuth();
  const [view, setView] = useState<View>("browse");
  const [run, setRun] = useState<Run | null>(null);
  const [signIn, setSignIn] = useState<{ issue: IssueRef; expired: boolean } | null>(null);
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const [initialUrl] = useState(recallIssueUrl);
  const browseRef = useRef<HTMLDivElement>(null);
  const previousView = useRef<View>("browse");

  const busy = run !== null && run.phase !== "idle";
  const login = auth.status === "signed-in" ? auth.user.login : null;

  // The browser's Back button should return to the list, not leave the site
  // and lose a run that is waiting for a decision.
  useEffect(() => {
    const onPopState = () => setView(history.state?.view === "run" ? "run" : "browse");
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const showRun = view === "run" && run !== null;

  useEffect(() => {
    const cameBack = previousView.current === "run" && view === "browse";
    previousView.current = view;
    if (!cameBack) return;
    const root = browseRef.current;
    const origin = run && root?.querySelector<HTMLElement>(`[data-issue="${CSS.escape(issueLabel(run.issue))}"]`);
    const target = origin && !origin.matches(":disabled") ? origin : root?.querySelector<HTMLElement>("#browser-title");
    target?.focus();
  }, [view, run]);

  function openRun() {
    if (history.state?.view !== "run") history.pushState({ view: "run" }, "");
    setView("run");
  }

  function backToList() {
    if (history.state?.view === "run") history.back();
    else setView("browse");
  }

  function promptSignIn(issue: IssueRef, expired: boolean) {
    rememberIssue(issue);
    setSignIn({ issue, expired });
  }

  async function startRun(issue: IssueRef) {
    if (busy) return;
    if (auth.status === "signed-out") {
      promptSignIn(issue, false);
      return;
    }
    // While sign-in is still being checked, just try: the server decides.
    setRun({ issue, phase: "analyzing", result: null, error: null });
    openRun();
    try {
      const result = await analyze(issueUrl(issue));
      setRun({ issue, phase: "idle", result, error: null });
      forgetIssue();
      if (auth.status === "unreachable") recheck();
    } catch (err) {
      if (isSignedOut(err)) {
        markSignedOut();
        setRun(null);
        backToList();
        promptSignIn(issue, auth.status === "signed-in");
        return;
      }
      setRun({ issue, phase: "idle", result: null, error: messageOf(err) });
    }
  }

  async function decide(approved: boolean) {
    if (!run?.result || busy) return;
    setRun({ ...run, phase: approved ? "approving" : "rejecting", error: null });
    try {
      const result = await resume(run.result.thread_id, approved);
      setRun({ ...run, phase: "idle", result, error: null });
    } catch (err) {
      if (isSignedOut(err)) {
        markSignedOut();
        rememberIssue(run.issue);
      }
      const message = isSignedOut(err)
        ? "Your session has expired. Sign in again and re-run the analysis; this page cannot keep the run across sign-in."
        : messageOf(err);
      setRun({ ...run, phase: "idle", error: message });
    }
  }

  async function handleLogout() {
    setLogoutError(null);
    try {
      await logout();
    } catch {
      setLogoutError("Could not log you out. You are still signed in; try again in a moment.");
      return;
    }
    markSignedOut();
    forgetIssue();
    setRun(null);
    if (view === "run") backToList();
  }

  return (
    <>
      <Header auth={auth} busy={busy} onLogout={handleLogout} onRetry={recheck} />
      <main className="page">
        {logoutError && (
          <p className="notice notice-error" role="alert">
            {logoutError}
          </p>
        )}
        <ServerNotice auth={auth} onRetry={recheck} />

        {showRun && (
          <RunView
            run={run}
            login={login}
            onBack={backToList}
            onRetry={() => startRun(run.issue)}
            onDecide={decide}
          />
        )}

        {/* Hidden rather than unmounted, so filters and the pasted URL survive a run. */}
        <div className="browse" hidden={showRun} ref={browseRef}>
          <div className="intro">
            <h1>Get a second opinion on a GitHub issue</h1>
            <p>
              ResolveFlow reads an issue, sorts it, and may draft a diagnosis, which a separate review then checks. Nothing
              is posted to GitHub unless you approve the exact comment.
            </p>
          </div>
          {run && <RunBar run={run} onOpen={openRun} />}
          <AnalyzeForm
            initialUrl={initialUrl}
            restored={initialUrl !== "" && login !== null && run === null}
            busy={busy}
            onAnalyze={startRun}
          />
          <IssueBrowser issues={CURATED_ISSUES} busy={busy} onAnalyze={startRun} />
        </div>
      </main>
      <footer className="footer">
        <span>Fetch, classify, diagnose, review, approve, execute</span>
        <span>Visits are logged with IP address, browser and referring site.</span>
        <ExternalLink href="https://github.com/officialbidisha/ResolveFlow">ResolveFlow on GitHub</ExternalLink>
      </footer>
      {signIn && <SignInDialog {...signIn} onClose={() => setSignIn(null)} />}
    </>
  );
}
