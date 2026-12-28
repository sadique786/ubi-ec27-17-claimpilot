import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { fetchClaimStatus, type ApiError } from "../api/client";
import type { CustomerClaim } from "../api/types";
import { useSubmit } from "../api/useApi";
import { Fact } from "../components/Fact";
import { CUSTOMER_STATUS_TEXT, formatDate, humanize } from "../format";

// What a customer can do about it. The server never says which of the three facts is wrong.
function messageFor(error: ApiError): string {
  if (error.status === 404) {
    return "We found no claim with these details. Please check all three, or contact your claims handler.";
  }
  if (error.status === 429) return "Too many attempts. Please wait a minute and try again.";
  return "We cannot show the status right now. Please try again later.";
}

// The page for customers. It stands outside the staff screens and needs no login.
export function StatusPage() {
  const { busy, error, submit } = useSubmit();
  const [claim, setClaim] = useState<CustomerClaim | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "").trim();
    setClaim(null); // never show the last claim next to the entries of another one
    await submit(async () => {
      setClaim(
        await fetchClaimStatus({
          claim_id: text("claim_id"),
          policy_no: text("policy_no"),
          registration: text("registration"),
        }),
      );
    });
  }

  return (
    <main className="login status-page">
      <title>Claim status | ClaimPilot</title>
      <h1>ClaimPilot</h1>
      <p className="subtitle">Status of your motor claim</p>
      <form onSubmit={handleSubmit} className="card">
        <h2>Check your claim</h2>
        {/* autoComplete off: on a shared computer the next person should not see the entries. */}
        <label>
          Claim number
          <input name="claim_id" placeholder="CLM-000001" maxLength={40} autoComplete="off" required />
        </label>
        <label>
          Policy number
          <input name="policy_no" placeholder="POL-000001" maxLength={40} autoComplete="off" required />
        </label>
        <label>
          Vehicle registration
          <input name="registration" placeholder="AB34 CDE" maxLength={40} autoComplete="off" required />
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Checking…" : "Show status"}
        </button>
      </form>
      {error && (
        <p role="alert" className="error">
          {messageFor(error)}
        </p>
      )}
      {/* Always on the page, so that a screen reader notices when the answer arrives. */}
      <div role="status">
        {claim && (
          <section className="card">
            <h2>{CUSTOMER_STATUS_TEXT[claim.status]}</h2>
            <dl className="facts">
              <Fact name="Claim number">{claim.claim_id}</Fact>
              <Fact name="Type of loss">{humanize(claim.loss_type)}</Fact>
              <Fact name="Reported">{formatDate(claim.reported_on)}</Fact>
              <Fact name="Last update">{formatDate(claim.updated_on)}</Fact>
            </dl>
          </section>
        )}
      </div>
      <p className="small">
        <Link to="/login">Staff sign-in</Link>
      </p>
    </main>
  );
}
