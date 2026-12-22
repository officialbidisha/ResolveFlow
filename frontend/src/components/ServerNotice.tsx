import type { AuthState } from "../useAuth";

export function ServerNotice({ auth, onRetry }: { auth: AuthState; onRetry: () => void }) {
  if (auth.status === "checking" && auth.slow) {
    return (
      <p className="notice" role="status">
        <strong>Waking the server.</strong> It sleeps when nobody is using it and can take up to a minute to start. You
        can browse the issues while you wait.
      </p>
    );
  }
  if (auth.status === "unreachable") {
    return (
      <div className="notice notice-gate" role="alert">
        <p>
          <strong>The server is not responding,</strong> so we could not check whether you are signed in. You can still
          browse the issues.
        </p>
        <button type="button" className="btn btn-secondary" onClick={onRetry}>
          Try again
        </button>
      </div>
    );
  }
  return null;
}
