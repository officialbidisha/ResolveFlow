import { useCallback, useEffect, useState } from "react";
import { getCurrentUser } from "./api";
import type { CurrentUser } from "./api";

export type AuthState =
  | { status: "checking"; slow: boolean }
  | { status: "signed-in"; user: CurrentUser }
  | { status: "signed-out" }
  | { status: "unreachable" };

const SLOW_AFTER_MS = 2500;

export function useAuth() {
  const [auth, setAuth] = useState<AuthState>({ status: "checking", slow: false });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      if (current) setAuth({ status: "checking", slow: true });
    }, SLOW_AFTER_MS);

    getCurrentUser()
      .then(
        (user): AuthState => (user ? { status: "signed-in", user } : { status: "signed-out" }),
        (): AuthState => ({ status: "unreachable" }),
      )
      .then((next) => {
        clearTimeout(timer);
        if (current) setAuth(next);
      });

    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [attempt]);

  const recheck = useCallback(() => {
    setAuth({ status: "checking", slow: false });
    setAttempt((n) => n + 1);
  }, []);

  const markSignedOut = useCallback(() => setAuth({ status: "signed-out" }), []);

  return { auth, recheck, markSignedOut };
}
