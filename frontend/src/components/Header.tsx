import { GITHUB_LOGIN_URL } from "../api";
import type { AuthState } from "../useAuth";
import { GithubIcon } from "./icons";

interface Props {
  auth: AuthState;
  busy: boolean;
  onLogout: () => void;
  onRetry: () => void;
}

export function Header({ auth, busy, onLogout, onRetry }: Props) {
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <span className="brand">ResolveFlow</span>
        <div className="auth" role="status">
          {auth.status === "checking" && (
            <span className="auth-note">
              <span className="spinner" aria-hidden="true" />
              {auth.slow ? "Waking the server" : "Checking sign-in"}
            </span>
          )}
          {auth.status === "unreachable" && (
            <>
              <span className="auth-note">Server unreachable</span>
              <button type="button" className="btn btn-quiet" onClick={onRetry}>
                Retry
              </button>
            </>
          )}
          {auth.status === "signed-in" && (
            <>
              <span className="auth-note">
                <span className="sr-only">Signed in as </span>
                <span className="mono auth-login">{auth.user.login}</span>
              </span>
              <button type="button" className="btn btn-quiet" onClick={onLogout} disabled={busy}>
                Log out
              </button>
            </>
          )}
          {auth.status === "signed-out" && (
            <a className="btn btn-primary" href={GITHUB_LOGIN_URL}>
              <GithubIcon size={15} />
              <span>
                Sign in<span className="wide-only"> with GitHub</span>
              </span>
            </a>
          )}
        </div>
      </div>
    </header>
  );
}
