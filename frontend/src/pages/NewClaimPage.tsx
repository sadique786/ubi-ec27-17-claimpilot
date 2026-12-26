import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { ApiError, createClaim, isUnauthenticated } from "../api/client";
import {
  CIRCUMSTANCES,
  LOSS_TYPES,
  type Circumstance,
  type ClaimDetail,
  type LossType,
  type NewClaim,
  type PolicyDetail,
} from "../api/types";
import { SESSION_ENDED, useApi } from "../api/useApi";
import { useAuth } from "../auth/AuthContext";
import { Fact } from "../components/Fact";
import { RequestState } from "../components/RequestState";
import { COVER_LABELS, formatDate, formatDateTime, formatMoney, humanize } from "../format";

// Problems per field, e.g. { loss_date: "The loss date is in the future (UTC)" }. The
// inputs have the same names as the API's fields, so no translation table is needed.
type FieldErrors = Record<string, string>;

type Outcome =
  | { kind: "editing" }
  | { kind: "saving" }
  | { kind: "invalid"; errors: FieldErrors }
  | { kind: "repeated"; existingId: string; claim: NewClaim }
  | { kind: "failed"; error: ApiError };

// Turns the server's answer into what the form shows.
function outcomeOf(error: ApiError, claim: NewClaim): Outcome {
  const existing = error.details.find((detail) => detail.field === "existing_claim_id");
  if (error.status === 409 && existing) {
    return { kind: "repeated", existingId: existing.problem, claim };
  }
  if (error.status === 422 && error.details.length > 0) {
    const errors: FieldErrors = {};
    for (const { field, problem } of error.details) {
      errors[field.replace("body.", "")] = problem;
    }
    return { kind: "invalid", errors };
  }
  return { kind: "failed", error };
}

function readForm(form: HTMLFormElement): NewClaim {
  const data = new FormData(form);
  const text = (name: string) => String(data.get(name) ?? "").trim();
  return {
    policy_no: text("policy_no"),
    loss_date: text("loss_date"),
    loss_type: text("loss_type") as LossType, // from the drop-down's fixed list
    circumstance: text("circumstance") as Circumstance,
    description: text("description"),
    estimated_amount: text("estimated_amount"),
    injuries: text("injuries") === "yes",
    third_party: text("third_party") === "yes",
    police_report_no: text("police_report_no") || null,
    confirm_duplicate: false,
  };
}

export function NewClaimPage() {
  const { session, logout } = useAuth();
  const navigate = useNavigate();
  const formRef = useRef<HTMLFormElement>(null);
  const messageRef = useRef<HTMLDivElement>(null);
  const [outcome, setOutcome] = useState<Outcome>({ kind: "editing" });
  const [policyNo, setPolicyNo] = useState(""); // the number being looked up
  const errors = outcome.kind === "invalid" ? outcome.errors : {};

  // If the user leaves while the claim is being saved, the answer must not pull them back.
  const onScreen = useRef(true);
  useEffect(() => {
    onScreen.current = true;
    return () => {
      onScreen.current = false;
    };
  }, []);

  // Take the user to the first field with a problem, or to the message below the form.
  useEffect(() => {
    if (outcome.kind === "invalid") {
      formRef.current?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus();
    } else {
      messageRef.current?.focus(); // there is one only for "failed" and "repeated"
    }
  }, [outcome]);

  async function save(claim: NewClaim) {
    setOutcome({ kind: "saving" });
    try {
      const saved = await createClaim(session?.token ?? "", claim);
      if (!onScreen.current) return;
      // replace: the Back button must not return to a filled-in form.
      navigate(`/claims/${saved.claim.claim_id}`, { replace: true, state: { justSaved: true } });
    } catch (err) {
      if (!onScreen.current) return;
      if (isUnauthenticated(err)) {
        logout(SESSION_ENDED);
        return;
      }
      const error =
        err instanceof ApiError ? err : new ApiError(0, "UNKNOWN_ERROR", "Saving failed.", null);
      setOutcome(outcomeOf(error, claim));
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // Always sent without the confirmation, so the server checks for a repeat each time.
    void save(readForm(event.currentTarget));
  }

  // Any change makes old messages, and a pending "is this a repeat?" question, out of date.
  function handleChange() {
    if (outcome.kind !== "editing") setOutcome({ kind: "editing" });
  }

  // The attributes that tie an input to its label, hint and error message.
  function inputProps(name: string) {
    return {
      id: name,
      name,
      "aria-invalid": name in errors,
      "aria-describedby": `${name}-hint ${name}-error`,
    };
  }

  return (
    <>
      <title>New claim | ClaimPilot</title>
      <h1>New claim</h1>
      <p>The rules score the claim as soon as it is saved.</p>

      <form ref={formRef} className="claim-form" onSubmit={handleSubmit} onChange={handleChange}>
        {/* Disabled while saving, so one claim is sent once and cannot change on the way. */}
        <fieldset disabled={outcome.kind === "saving"}>
          <Field name="policy_no" label="Policy number" hint="For example POL-000007" errors={errors}>
            <input
              {...inputProps("policy_no")}
              required
              maxLength={40}
              autoComplete="off"
              onChange={() => setPolicyNo("")}
              onBlur={(e) => setPolicyNo(e.target.value.trim())}
            />
          </Field>
          <Field name="loss_date" label="Date of the loss" hint="Up to today (UTC)" errors={errors}>
            <input {...inputProps("loss_date")} type="date" required />
          </Field>
          {policyNo !== "" && !("policy_no" in errors) && <PolicyPreview policyNo={policyNo} />}

          <Field name="loss_type" label="Loss type" errors={errors}>
            <Options {...inputProps("loss_type")} values={LOSS_TYPES} />
          </Field>
          <Field name="circumstance" label="Circumstance" errors={errors}>
            <Options {...inputProps("circumstance")} values={CIRCUMSTANCES} />
          </Field>

          <YesNo name="injuries" question="Was anyone injured?" errors={errors} />
          <YesNo name="third_party" question="Was a third party involved?" errors={errors} />

          <Field
            name="estimated_amount"
            label="Estimated amount (£)"
            hint="For example 1234.50, without commas"
            errors={errors}
          >
            <input
              {...inputProps("estimated_amount")}
              required
              inputMode="decimal"
              autoComplete="off"
            />
          </Field>
          <Field
            name="police_report_no"
            label="Police report number (optional)"
            errors={errors}
          >
            <input {...inputProps("police_report_no")} maxLength={50} autoComplete="off" />
          </Field>
          <Field name="description" label="What happened?" errors={errors} wide>
            <textarea {...inputProps("description")} required maxLength={2000} rows={4} />
          </Field>
          <div className="wide">
            <button type="submit">{outcome.kind === "saving" ? "Saving…" : "Save claim"}</button>
          </div>
        </fieldset>
      </form>

      {outcome.kind === "invalid" && (
        <p role="alert" className="error">
          The claim was not saved. Please correct the marked fields.
        </p>
      )}
      {outcome.kind === "failed" && (
        <div ref={messageRef} tabIndex={-1} role="alert" className="error">
          <p>{outcome.error.message}</p>
          <p>
            The claim may or may not have been saved. Your input is still here, and it is safe to
            save again: the server notices a repeat.
          </p>
          {outcome.error.requestId && (
            <p className="small">Request ID: {outcome.error.requestId}</p>
          )}
        </div>
      )}
      {outcome.kind === "repeated" && (
        <div ref={messageRef} tabIndex={-1}>
          <RepeatQuestion
            existingId={outcome.existingId}
            onConfirm={() => void save({ ...outcome.claim, confirm_duplicate: true })}
          />
        </div>
      )}
    </>
  );
}

interface FieldProps {
  name: string;
  label: string;
  hint?: string;
  errors: FieldErrors;
  wide?: boolean;
  children: ReactNode;
}

function Field({ name, label, hint, errors, wide, children }: FieldProps) {
  return (
    <div className={wide ? "field wide" : "field"}>
      <label htmlFor={name}>{label}</label>
      {children}
      {hint && (
        <p id={`${name}-hint`} className="small">
          {hint}
        </p>
      )}
      <FieldError name={name} errors={errors} />
    </div>
  );
}

function FieldError({ name, errors }: { name: string; errors: FieldErrors }) {
  return name in errors ? (
    <p id={`${name}-error`} className="field-error">
      {errors[name]}
    </p>
  ) : null;
}

// A drop-down that starts empty, so the user has to choose. The other props go to <select>.
function Options({ values, ...selectProps }: { values: string[]; id: string; name: string }) {
  return (
    <select {...selectProps} required defaultValue="">
      <option value="" disabled>
        Choose…
      </option>
      {values.map((value) => (
        <option key={value} value={value}>
          {humanize(value)}
        </option>
      ))}
    </select>
  );
}

// Starts without an answer on purpose: a preselected "No" could hide an injury.
function YesNo({
  name,
  question,
  errors,
}: {
  name: string;
  question: string;
  errors: FieldErrors;
}) {
  return (
    <fieldset className="field">
      <legend>{question}</legend>
      <div className="choices">
        <label>
          <input type="radio" name={name} value="yes" required /> Yes
        </label>
        <label>
          <input type="radio" name={name} value="no" required /> No
        </label>
      </div>
      <FieldError name={name} errors={errors} />
    </fieldset>
  );
}

// Shows whose policy it is before the rest is typed. It only informs: a loss outside the
// period can still be saved, and the rules then say that it is not covered.
function PolicyPreview({ policyNo }: { policyNo: string }) {
  const { state, retry } = useApi<PolicyDetail>(`/policies/${encodeURIComponent(policyNo)}`);

  if (state.kind === "error" && (state.error.status === 404 || state.error.status === 422)) {
    return (
      <p role="status" className="field-error wide">
        No policy has the number {policyNo}.
      </p>
    );
  }
  if (state.kind !== "ready") {
    return (
      <div className="wide">
        <RequestState state={state} what="policy" onRetry={retry} />
      </div>
    );
  }
  const { policy, vehicle } = state.data;
  return (
    <section className="preview wide" aria-label="Policy found">
      <dl className="facts">
        <Fact name="Period">
          {formatDate(policy.start_date)} to {formatDate(policy.end_date)}
        </Fact>
        <Fact name="Cover type">{COVER_LABELS[policy.cover_type]}</Fact>
        {vehicle !== null && (
          <Fact name="Vehicle">
            {vehicle.make} {vehicle.model}, {vehicle.registration}
          </Fact>
        )}
      </dl>
    </section>
  );
}

// The server found a claim with the same policy, loss date and loss type. The user sees
// that claim here, because opening it would lose the form.
function RepeatQuestion({ existingId, onConfirm }: { existingId: string; onConfirm: () => void }) {
  const { state, retry } = useApi<ClaimDetail>(`/claims/${encodeURIComponent(existingId)}`);

  return (
    <section role="alert" className="conflict">
      <h2>Is this a different incident?</h2>
      <p>
        Claim {existingId} has the same policy, loss date and loss type. Nothing has been saved yet.
      </p>
      <RequestState state={state} what="existing claim" onRetry={retry} />
      {state.kind === "ready" && (
        <dl className="facts">
          <Fact name="Reported">{formatDateTime(state.data.claim.reported_at)}</Fact>
          <Fact name="Estimate">{formatMoney(state.data.claim.estimated_amount)}</Fact>
          <Fact name="Description">{state.data.claim.description}</Fact>
        </dl>
      )}
      <div className="actions">
        <button type="button" onClick={onConfirm}>
          Yes, save as a new claim
        </button>
        <Link to={`/claims/${existingId}`}>No, open {existingId} and discard this form</Link>
      </div>
    </section>
  );
}
