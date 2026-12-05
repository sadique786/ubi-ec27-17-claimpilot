// Who is signed in. The token lives only in React state (memory): it is never written to
// localStorage, sessionStorage or a cookie, so a page reload signs the user out.
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { fetchMe, requestToken } from "../api/client";
import type { Me } from "../api/types";

interface Session {
  token: string;
  user: Me;
}

interface AuthContextValue {
  session: Session | null;
  notice: string | null; // shown on the login page, e.g. after the session expired
  login: (username: string, password: string) => Promise<void>;
  logout: (notice?: string) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // useCallback keeps the same function object between renders, so pages can list
  // logout as an effect dependency without re-running the effect on every render.
  const login = useCallback(async (username: string, password: string): Promise<void> => {
    const token = await requestToken(username, password);
    const user = await fetchMe(token.access_token);
    setNotice(null);
    setSession({ token: token.access_token, user });
  }, []);

  const logout = useCallback((message?: string): void => {
    setSession(null);
    setNotice(message ?? null);
  }, []);

  return (
    <AuthContext.Provider value={{ session, notice, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (value === null) {
    throw new Error("useAuth must be used inside <AuthProvider>");
  }
  return value;
}
