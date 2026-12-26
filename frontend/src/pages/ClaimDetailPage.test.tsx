import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { installFakeBackend, sampleHistory, type FakeBackend } from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function openClaim(path = "/claims/CLM-S-0001") {
  renderApp(path);
  const user = await signIn();
  await screen.findByRole("region", { name: "Reported facts" });
  return user;
}

const panel = (name: string) => within(screen.getByRole("region", { name }));

// The value beside a name in a panel, e.g. fact("Workflow", "Status") -> "New".
function fact(panelName: string, name: string): string | null | undefined {
  return panel(panelName).getByText(name, { selector: "dt" }).nextElementSibling?.textContent;
}

describe("claim detail", () => {
  it("shows the reported facts, with the description as plain text", async () => {
    await openClaim();
    expect(screen.getByRole("heading", { name: "Claim CLM-S-0001" })).toBeTruthy();
    expect(fact("Reported facts", "Estimate")).toBe("£57,145.00");
    expect(fact("Reported facts", "Circumstance")).toBe("Keys left in vehicle");
    expect(fact("Reported facts", "Injuries")).toBe("No");
    expect(fact("Reported facts", "Third party involved")).toBe("Yes");
    expect(fact("Reported facts", "Police report")).toBe("None given");
    // The tags are shown, not run as HTML.
    expect(screen.getByText("Car taken from a <b>station</b> car park.")).toBeTruthy();
  });

  it("shows the policy and the vehicle", async () => {
    await openClaim();
    expect(fact("Policy context", "Cover type")).toBe("Comprehensive");
    expect(fact("Policy context", "Period")).toBe("10 Jan 2026 to 9 Jan 2027");
    expect(fact("Policy context", "Young driver excess, if it applies")).toBe("£300.00");
    expect(fact("Policy context", "Vehicle")).toBe("BMW 3 Series, 2025");
  });

  it("explains the rule results and says they are not a decision", async () => {
    await openClaim();
    const rules = panel("Rule results");
    expect(rules.getByText("Refer: a person must decide")).toBeTruthy();
    expect(rules.getByText("The theft has no police report number.")).toBeTruthy();
    expect(rules.getByText("Policy wording: PW-N.2, PW-B.3")).toBeTruthy();
    expect(fact("Rule results", "Excess that applies")).toBe("Only for a covered claim");
    expect(fact("Rule results", "Suggested route")).toBe("Complex");
    expect(rules.getByText("Score: 75")).toBeTruthy();
    const names = rules.getAllByRole("term").map((term) => term.textContent);
    expect(names.slice(-2)).toEqual(["Estimate", "Theft or fire"]); // largest first
    expect(rules.getByText("Theft without a police report")).toBeTruthy();
    expect(rules.getByText(/not proof of fraud/)).toBeTruthy();
    expect(fact("Workflow", "Decision")).toBe("Waiting for a team leader");
  });

  it("shows an excess of zero as an amount, not as missing", async () => {
    if (backend.detail.assessment) backend.detail.assessment.excess_applicable = "0.00";
    await openClaim();
    expect(fact("Rule results", "Excess that applies")).toBe("£0.00");
  });

  it("says so for an unknown policy, a claim without points and one not yet scored", async () => {
    backend.detail.policy = null;
    backend.detail.vehicle = null;
    if (backend.detail.assessment) {
      Object.assign(backend.detail.assessment, { score: 0, score_points: {}, indicators: [] });
    }
    await openClaim();
    expect(panel("Policy context").getByText(/is not in the system/)).toBeTruthy();
    expect(screen.queryByText("Insured vehicle")).toBeNull();
    expect(screen.getByText("Nothing on this claim adds points.")).toBeTruthy();
    expect(screen.getByText("None found.")).toBeTruthy();
  });

  it("says when the rules have not run", async () => {
    backend.detail.assessment = null;
    await openClaim();
    expect(screen.getByText("The rules have not run on this claim yet.")).toBeTruthy();
  });

  it("shows a decision, a simulated offer and who made the last change", async () => {
    Object.assign(backend.detail.workflow, {
      status: "DISPOSITIONED",
      disposition: "SIU_REFERRAL",
      settlement_offer_amount: "1200.00",
      updated_by: "teamlead1",
      updated_at: "2026-06-05T10:00:00Z",
    });
    await openClaim();
    expect(fact("Workflow", "Decision")).toBe("SIU referral");
    expect(fact("Workflow", "Settlement offer (simulated)")).toBe("£1,200.00");
    expect(fact("Workflow", "Last change")).toBe("5 Jun 2026, 10:00 UTC by teamlead1");
  });

  it.each(["/claims/CLM-UNKNOWN", "/claims/not%20an%20id"])("handles %s", async (path) => {
    renderApp(path);
    await signIn();
    expect((await screen.findByRole("alert")).textContent).toBe("There is no claim with this ID.");
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
    expect(screen.getByRole("link", { name: "Back to the queue" })).toBeTruthy();
    // The ID is one path segment, whatever the URL contains.
    expect(backend.requests.at(-1)?.path).toBe(path);
  });
});

describe("claim history", () => {
  it("says so when nothing has changed", async () => {
    await openClaim();
    expect(await screen.findByText(/Nothing has changed on this claim/)).toBeTruthy();
  });

  it("shows who changed what, and folds large values away", async () => {
    backend.history = sampleHistory();
    await openClaim();
    const [change, creation] = await panel("History").findAllByRole("listitem");
    expect(change.textContent).toContain("Status changed by the system, 5 Jun 2026, 10:00 UTC");
    expect(within(change).getByText("Status: New → Awaiting approval")).toBeTruthy();
    expect(within(change).getByText("Disposition: none → SIU referral")).toBeTruthy();
    expect(creation.textContent).toContain("Claim created by handler1");
    expect(within(creation).getByText("Data as submitted").closest("details")?.open).toBe(false);
  });

  it("pages through a long history and keeps the way back to the queue", async () => {
    backend.history = Array.from({ length: 30 }, (_, i) => ({ ...sampleHistory()[0], id: i }));
    renderApp("/claims?status=NEW&sort=highest_score");
    const user = await signIn();
    await user.click(await screen.findByRole("link", { name: "CLM-S-0001" }));
    await screen.findByText("Page 1 of 2 (30 changes)");
    await user.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText("Page 2 of 2 (30 changes)");
    expect(backend.requests.at(-1)?.path).toBe("/claims/CLM-S-0001/audit?page=2");

    await user.click(screen.getByRole("link", { name: "Back to the queue" }));
    await screen.findByText("Page 1 of 1 (13 claims)");
    expect(backend.requests.filter((r) => r.path.startsWith("/claims?")).at(-1)?.path).toBe(
      "/claims?page=1&size=25&status=NEW&sort=highest_score",
    );
  });

  it("keeps the claim on screen when only the history fails", async () => {
    backend.failHistoryWith = 500;
    const user = await openClaim();
    const history = panel("History");
    await history.findByRole("alert");
    expect(screen.getByText("Score: 75")).toBeTruthy();
    backend.failHistoryWith = null;
    await user.click(history.getByRole("button", { name: "Retry" }));
    expect(await history.findByText(/Nothing has changed/)).toBeTruthy();
  });
});

describe("moving between screens", () => {
  it("starts a claim at the top of the page", async () => {
    renderApp("/claims");
    const user = await signIn();
    const link = await screen.findByRole("link", { name: "CLM-S-0001" });
    const scrollTo = window.scrollTo as unknown as { mock: { calls: number[][] } };
    const before = scrollTo.mock.calls.length;
    await user.click(link);
    await screen.findByRole("region", { name: "Reported facts" });
    await waitFor(() => expect(scrollTo.mock.calls.length).toBeGreaterThan(before));
  });
});
