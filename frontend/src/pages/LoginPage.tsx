import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation } from "react-router";
import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";

export function LoginPage() {
  const { session, notice, login } = useAuth();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (session !== null) {
    // RequireAuth notes which page the visitor wanted; go back there after signing in.
    const returnTo = (location.state as { returnTo?: string } | null)?.returnTo;
    return <Navigate to={returnTo ?? "/claims"} replace />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username, password);
    } catch (err) {
      // The backend sends one message for an unknown user and a wrong password, so the
      // page cannot reveal which usernames exist. We show that message as it is.
      setError(err instanceof ApiError ? err.message : "Sign-in failed. Please try again.");
      setPassword("");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login">
      <title>Sign in | ClaimPilot</title>
      <h1>ClaimPilot</h1>
      <p className="subtitle">Motor claims intake and triage</p>
      <form onSubmit={handleSubmit} className="card">
        <h2>Sign in</h2>
        {notice && <p className="notice">{notice}</p>}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <label>
          Username
          <input
            name="username"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
        </label>
        <label>
          Password
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        <button type="submit" disabled={submitting}>
          {submitting ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <p className="small">
        Are you a customer? <Link to="/status">Check the status of your claim</Link>
      </p>
    </main>
  );
}
