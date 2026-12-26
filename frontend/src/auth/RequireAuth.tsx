import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { useAuth } from "./AuthContext";

// Hides a page from signed-out users. This is only convenience: the real protection is
// the backend, which rejects every request without a valid token (401).
export function RequireAuth({ children }: { children: ReactNode }) {
  const { session, signedOut } = useAuth();
  const location = useLocation();
  if (session === null) {
    // Remember the page for after sign-in, unless the user chose to sign out: the next
    // person at this computer should not land on the previous person's search.
    const state = signedOut ? null : { returnTo: location.pathname + location.search };
    return <Navigate to="/login" replace state={state} />;
  }
  return children;
}
