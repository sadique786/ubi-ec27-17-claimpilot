import { screen, waitFor, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { installFakeBackend, sampleNewClaim, type FakeBackend } from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function openForm() {
  renderApp("/claims/new");
  const user = await signIn();
  await screen.findByRole("heading", { name: "New claim" });
  return user;
}

const answer = (question: string, value: "Yes" | "No") =>
  within(screen.getByRole("group", { name: question })).getByRole("radio", { name: value });

// Fills in sampleNewClaim.
async function fillIn(user: UserEvent) {
  await user.type(screen.getByLabelText("Policy number"), " POL-S-0001 ");
  await user.type(screen.getByLabelText("Date of the loss"), "2026-06-03");
  await user.selectOptions(screen.getByLabelText("Loss type"), "vandalism");
  await user.selectOptions(screen.getByLabelText("Circumstance"), "none_reported");
  await user.click(answer("Was anyone injured?", "No"));
  await user.click(answer("Was a third party involved?", "Yes"));
  await user.type(screen.getByLabelText("Estimated amount (£)"), "250.00");
  await user.type(screen.getByLabelText("What happened?"), "Scratched door");
}

const save = (user: UserEvent) => user.click(screen.getByRole("button", { name: "Save claim" }));

const sent = () =>
  backend.requests
    .filter((r) => r.path === "/claims/fnol")
    .map((r) => JSON.parse(r.body ?? "null") as unknown);

const repeated = {
  status: 409,
  message: "This policy already has a claim",
  details: [{ field: "existing_claim_id", problem: "CLM-S-0001" }],
};

describe("new claim", () => {
  it("sends the claim as typed and opens it with a message", async () => {
    const user = await openForm();
    await fillIn(user);
    await save(user);
    expect(await screen.findByRole("heading", { name: "Claim CLM-API-000001" })).toBeTruthy();
    expect(screen.getByText(/^Claim saved/)).toBeTruthy();
    expect(sent()).toEqual([sampleNewClaim]);
  });

  it("starts without answers, and sends nothing until all are given", async () => {
    const user = await openForm();
    for (const question of ["Was anyone injured?", "Was a third party involved?"]) {
      expect((answer(question, "Yes") as HTMLInputElement).checked).toBe(false);
      expect((answer(question, "No") as HTMLInputElement).checked).toBe(false);
    }
    expect((screen.getByLabelText("Circumstance") as HTMLSelectElement).value).toBe("");
    await save(user);
    expect(sent()).toHaveLength(0);
  });

  it("shows the policy after the number is typed", async () => {
    const user = await openForm();
    await user.type(screen.getByLabelText("Policy number"), "POL-S-0001");
    expect(backend.requests.some((r) => r.path.startsWith("/policies"))).toBe(false);
    await user.tab();
    const preview = await screen.findByRole("region", { name: "Policy found" });
    expect(preview.textContent).toContain("10 Jan 2026 to 9 Jan 2027");
    expect(preview.textContent).toContain("BMW 3 Series, FP41 JGW");
    // A changed number makes the old policy disappear at once.
    await user.type(screen.getByLabelText("Policy number"), "9");
    expect(screen.queryByRole("region", { name: "Policy found" })).toBeNull();
    await user.tab();
    expect(await screen.findByText("No policy has the number POL-S-00019.")).toBeTruthy();
  });

  it("puts each server message at its field, goes to the first one and keeps the input", async () => {
    backend.fnolProblems = [
      {
        status: 422,
        message: "Request validation failed",
        details: [
          { field: "body.estimated_amount", problem: "Input should be greater than 0" },
          { field: "body.loss_date", problem: "The loss date is in the future (UTC)" },
        ],
      },
    ];
    const user = await openForm();
    await fillIn(user);
    await save(user);
    await screen.findByText("The claim was not saved. Please correct the marked fields.");
    const date = screen.getByLabelText("Date of the loss") as HTMLInputElement;
    expect(date.getAttribute("aria-invalid")).toBe("true");
    expect(date.getAttribute("aria-describedby")).toContain("loss_date-error");
    expect(document.getElementById("loss_date-error")?.textContent).toBe(
      "The loss date is in the future (UTC)",
    );
    expect(document.activeElement).toBe(date); // first on the screen, second in the answer
    expect(date.value).toBe("2026-06-03");

    await user.type(screen.getByLabelText("Estimated amount (£)"), "1");
    expect(screen.queryByText("Input should be greater than 0")).toBeNull();
  });

  it("sends one claim when the button is clicked twice", async () => {
    let release = () => {};
    backend.fnolGate = new Promise((resolve) => (release = resolve));
    const user = await openForm();
    await fillIn(user);
    await save(user);
    const button = screen.getByRole("button", { name: "Saving…" });
    await user.click(button);
    expect(button.matches(":disabled")).toBe(true);
    release();
    await screen.findByRole("heading", { name: "Claim CLM-API-000001" });
    expect(sent()).toHaveLength(1);
  });

  it("does not pull the user back when they left while saving", async () => {
    let release = () => {};
    backend.fnolGate = new Promise((resolve) => (release = resolve));
    const user = await openForm();
    await fillIn(user);
    await save(user);
    await user.click(screen.getByRole("link", { name: "Claims queue" }));
    await screen.findByText("CLM-S-0001");
    release();
    await new Promise((resolve) => setTimeout(resolve, 20)); // let the answer arrive
    expect(screen.getByRole("heading", { name: "Claims queue" })).toBeTruthy();
  });

  it("returns to the login page when the session has ended", async () => {
    backend.fnolProblems = [{ status: 401, message: "Not authenticated" }];
    const user = await openForm();
    await fillIn(user);
    await save(user);
    expect(await screen.findByText("Your session has ended. Please sign in again.")).toBeTruthy();
  });
});

describe("a repeated incident", () => {
  it("shows the existing claim and saves only after a yes", async () => {
    backend.fnolProblems = [repeated];
    const user = await openForm();
    await fillIn(user);
    await save(user);
    const question = await screen.findByRole("alert");
    expect(question.textContent).toContain("Claim CLM-S-0001 has the same policy");
    expect(await within(question).findByText("£57,145.00")).toBeTruthy();
    expect(sent()).toHaveLength(1);

    await user.click(within(question).getByRole("button", { name: "Yes, save as a new claim" }));
    await screen.findByRole("heading", { name: "Claim CLM-API-000001" });
    expect(sent()[1]).toEqual({ ...sampleNewClaim, confirm_duplicate: true });
  });

  it("can open the existing claim instead", async () => {
    backend.fnolProblems = [repeated];
    const user = await openForm();
    await fillIn(user);
    await save(user);
    await user.click(await screen.findByRole("link", { name: /^No, open CLM-S-0001/ }));
    expect(await screen.findByRole("heading", { name: "Claim CLM-S-0001" })).toBeTruthy();
    expect(sent()).toHaveLength(1);
  });

  it("asks again after a change, because the question was about the old data", async () => {
    backend.fnolProblems = [repeated, repeated];
    const user = await openForm();
    await fillIn(user);
    await save(user);
    await screen.findByText("Is this a different incident?");
    await user.type(screen.getByLabelText("What happened?"), " again");
    expect(screen.queryByText("Is this a different incident?")).toBeNull();
    await save(user);
    await screen.findByText("Is this a different incident?");
    expect(sent()[1]).toMatchObject({ confirm_duplicate: false });
  });

  it("forgets the yes when the answer got lost, so a resend cannot make a second copy", async () => {
    backend.fnolProblems = [repeated, "offline", repeated];
    const user = await openForm();
    await fillIn(user);
    await save(user);
    await user.click(await screen.findByRole("button", { name: "Yes, save as a new claim" }));
    expect(await screen.findByText(/may or may not have been saved/)).toBeTruthy();
    expect((screen.getByLabelText("What happened?") as HTMLTextAreaElement).value).toBe(
      "Scratched door",
    );
    await save(user);
    await screen.findByText("Is this a different incident?");
    await waitFor(() => expect(sent()).toHaveLength(3));
    expect(sent()).toMatchObject([
      { confirm_duplicate: false },
      { confirm_duplicate: true },
      { confirm_duplicate: false },
    ]);
  });
});
