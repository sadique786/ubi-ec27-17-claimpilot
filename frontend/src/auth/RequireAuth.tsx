import type { ReactNode } from "react";
import { Navigate } from "react-router";
import { useAuth } from "./AuthContext";

// Hides a page from signed-out users. This is only convenience: the real protection is
// the backend, which rejects every request without a valid token (401).
export function RequireAuth({ children }: { children: ReactNode }) {
  const { session } = useAuth();
  if (session === null) {
    return <Navigate to="/login" replace />;
  }
  return children;
}
