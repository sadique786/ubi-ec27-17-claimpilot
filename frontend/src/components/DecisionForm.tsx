import { useState, type FormEvent } from "react";
import { approve, reject } from "../api/client";
import { ACTIONS, ROUTES, type Action, type Recommendation, type Route } from "../api/types";
import { useSubmit } from "../api/useApi";
import { ACTION_LABELS, humanize } from "../format";

type Choice = "approve" | "override" | "reject";

const CHOICES: Record<Choice, string> = {
  approve: "Approve the proposal",
  override: "Decide something else",
  reject: "Reject the proposal",
};

// A team leader's decision on a waiting proposal. Nothing is chosen in advance, so that
// approving is always a choice. Which offer or route is allowed is decided by the server.
export function DecisionForm({
  proposal,
  rulesRoute,
  onChange,
}: {
  proposal: Recommendation;
  rulesRoute: Route | null;
  onChange: () => void;
}) {
  const { busy, error, submit } = useSubmit();
  const [choice, setChoice] = useState<Choice | null>(null);
  const [action, setAction] = useState<Action | "">("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const reason = text("reason");
    const problem = await submit((token) => {
      if (choice === "reject") return reject(token, proposal.id, reason);
      if (choice === "approve" || action === "") {
        return approve(token, proposal.id, reason === "" ? {} : { reason });
      }
      const override = {
        action,
        ...(action === "CHANGE_ROUTE" && { route: text("route") as Route }),
        ...(action === "SETTLEMENT_OFFER" && { amount: text("amount") }),
      };
      return approve(token, proposal.id, { override, reason });
    });
    // 409: someone else has decided, or the rules changed. The page must show that.
    if (problem === null || problem.status === 409) onChange();
  }

  return (
    <form className="decision" aria-label="Your decision" onSubmit={(e) => void handleSubmit(e)}>
      <fieldset disabled={busy} className="field">
        <legend>
          <strong>Your decision</strong>
        </legend>
        {(Object.keys(CHOICES) as Choice[]).map((value) => (
          <label key={value} className="choice">
            <input
              type="radio"
              name="choice"
              required
              checked={choice === value}
              onChange={() => setChoice(value)}
            />
            {CHOICES[value]}
          </label>
        ))}
        {choice === "override" && (
          <>
            <label>
              Action
              <select
                required
                value={action}
                onChange={(e) => setAction(e.target.value as Action | "")}
              >
                <option value="">Choose…</option>
                {ACTIONS.map((value) => (
                  <option key={value} value={value}>
                    {ACTION_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
            {action === "CHANGE_ROUTE" && (
              <label>
                New route
                <select name="route">
                  {ROUTES.filter((route) => route !== rulesRoute).map((route) => (
                    <option key={route} value={route}>
                      {humanize(route)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {action === "SETTLEMENT_OFFER" && (
              <label>
                Amount in pounds
                <input name="amount" required inputMode="decimal" maxLength={12} />
              </label>
            )}
          </>
        )}
        {choice !== null && (
          <>
            <label>
              {choice === "approve" ? "Note (optional)" : "Reason"}
              <textarea name="reason" rows={2} maxLength={1000} required={choice !== "approve"} />
            </label>
            <div>
              <button type="submit">Save the decision</button>
            </div>
          </>
        )}
      </fieldset>
      {error !== null && (
        <div role="alert" className="error">
          <p>{error.message}</p>
          {error.details.map((detail) => (
            <p key={detail.field}>{detail.problem}</p>
          ))}
          {error.requestId && <p className="small">Request ID: {error.requestId}</p>}
        </div>
      )}
    </form>
  );
}
