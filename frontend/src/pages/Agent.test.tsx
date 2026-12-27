// The agent on the claim page, on the approvals screen and beside the wording chat.
import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import {
  installFakeBackend,
  sampleProposal,
  sampleRun,
  type FakeBackend,
} from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function open(path: string) {
  renderApp(path);
  return signIn();
}

const agent = async () => within(await screen.findByRole("region", { name: "Agent" }));

function proposalWaits() {
  Object.assign(backend.detail.workflow, { status: "AWAITING_APPROVAL", latest_run_id: 7 });
}

const posts = (part: string) =>
  backend.requests
    .filter((r) => r.method === "POST" && r.path.includes(part))
    .map((r) => [r.path, r.body && (JSON.parse(r.body) as unknown)]);

describe("agent on the claim page", () => {
  it("starts, shows the steps as they come, then the proposal and the new status", async () => {
    const user = await open("/claims/CLM-S-0001");
    const panel = await agent();
    await user.click(panel.getByRole("button", { name: "Start the agent" }));
    expect(await panel.findByText(/The agent is working/)).toBeTruthy();
    expect(panel.getByText("No step yet.")).toBeTruthy();
    expect(panel.queryByRole("button", { name: /Start the agent/ })).toBeNull();
    expect(posts("triage")).toEqual([["/claims/CLM-S-0001/triage", null]]);

    backend.run = { ...backend.run, steps: sampleRun().steps.slice(0, 1) };
    const wait = { timeout: 4000 }; // the page asks every two seconds
    expect(await panel.findByText("Read the description of the caller", {}, wait)).toBeTruthy();

    backend.run = sampleRun();
    backend.detail.workflow.status = "AWAITING_APPROVAL";
    expect(await panel.findByText("Settlement offer (simulated): £460.00", {}, wait)).toBeTruthy();
    const workflow = within(screen.getByRole("region", { name: "Workflow" }));
    expect(await workflow.findByText("Awaiting approval")).toBeTruthy();

    // It has stopped asking.
    const asked = () => backend.requests.filter((r) => r.path === "/agent-runs/7").length;
    const before = asked();
    await new Promise((resolve) => setTimeout(resolve, 2300));
    expect(asked()).toBe(before);
  }, 15_000);

  it("shows the warning first, the clause as text, and why a step was refused", async () => {
    proposalWaits();
    await open("/claims/CLM-S-0001");
    const panel = await agent();
    const warning = await panel.findByText(/A number in the reason/);
    const proposal = panel.getByRole("heading", { name: "Proposal of the agent" });
    expect(warning.compareDocumentPosition(proposal)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(panel.getByText("We cover <b>damage</b>.")).toBeTruthy(); // never run as HTML
    expect(panel.getByText("Ask for photographs.")).toBeTruthy();
    expect(panel.getByText("The policy of this claim is POL-S-0001")).toBeTruthy();
    const steps = panel.getAllByRole("listitem").map((item) => item.textContent);
    expect(steps.at(-1)).toContain("Made a proposal 20.0 s");
  });

  it("gives a handler no decision, and says who decides", async () => {
    proposalWaits();
    await open("/claims/CLM-S-0001");
    const panel = await agent();
    expect(await panel.findByText(/a team leader must decide/)).toBeTruthy();
    expect(panel.queryByRole("form", { name: "Your decision" })).toBeNull();
  });

  it("says why a run ended without a proposal, and can start again", async () => {
    backend.detail.workflow.latest_run_id = 6; // an earlier run than the next one, 7
    Object.assign(backend.run, {
      status: "TIMED_OUT",
      error: "The time limit was reached",
      recommendation: null,
    });
    const user = await open("/claims/CLM-S-0001");
    const panel = await agent();
    expect(await panel.findByText(/took too long. The time limit was reached/)).toBeTruthy();
    await user.click(panel.getByRole("button", { name: "Start the agent again" }));
    expect(await panel.findByText(/The agent is working/)).toBeTruthy();
  });

  it("shows why a start was refused, and what the claim is now", async () => {
    const message = "A proposal for this claim already waits for a decision";
    const user = await open("/claims/CLM-S-0001");
    const panel = await agent();
    backend.agentProblems = [{ status: 409, message }];
    proposalWaits();
    await user.click(panel.getByRole("button", { name: "Start the agent" }));
    expect((await panel.findByRole("alert")).textContent).toBe(message);
    expect(await panel.findByRole("heading", { name: "Proposal of the agent" })).toBeTruthy();
  });

  it("offers no start on a decided claim", async () => {
    backend.detail.workflow.status = "DISPOSITIONED";
    await open("/claims/CLM-S-0001");
    expect((await agent()).queryByRole("button", { name: /Start the agent/ })).toBeNull();
  });
});

describe("decision of a team leader", () => {
  async function openDecision() {
    backend.role = "team_leader";
    proposalWaits();
    const user = await open("/claims/CLM-S-0001");
    const form = within(await screen.findByRole("form", { name: "Your decision" }));
    return { user, form };
  }

  it("preselects nothing, approves, and shows the decision", async () => {
    const { user, form } = await openDecision();
    expect(form.getAllByRole("radio").some((r) => (r as HTMLInputElement).checked)).toBe(false);
    expect(form.queryByRole("button")).toBeNull();
    await user.click(form.getByLabelText("Approve the proposal"));
    await user.click(form.getByRole("button", { name: "Save the decision" }));
    expect(await screen.findByText("by teamlead1, 11 Jun 2026, 10:00 UTC")).toBeTruthy();
    expect(posts("recommendations")).toEqual([["/recommendations/3/approve", {}]]);
    expect(screen.queryByRole("form", { name: "Your decision" })).toBeNull();
    const workflow = within(screen.getByRole("region", { name: "Workflow" }));
    expect(await workflow.findByText("Dispositioned")).toBeTruthy();
  });

  it.each([
    ["SETTLEMENT_OFFER", { action: "SETTLEMENT_OFFER", amount: "400.50" }],
    ["CHANGE_ROUTE", { action: "CHANGE_ROUTE", route: "STANDARD" }],
    ["REFER_SIU", { action: "REFER_SIU" }],
  ])("sends the override %s with its reason", async (action, override) => {
    const { user, form } = await openDecision();
    await user.click(form.getByLabelText("Decide something else"));
    await user.selectOptions(form.getByLabelText("Action"), action);
    if ("amount" in override) {
      await user.type(form.getByLabelText("Amount in pounds"), override.amount as string);
    }
    if ("route" in override) {
      const select = form.getByLabelText("New route");
      // CLM-S-0001 is complex by the rules, so that is no change.
      expect(within(select).queryByRole("option", { name: "Complex" })).toBeNull();
      await user.selectOptions(select, override.route as string);
    }
    await user.type(form.getByLabelText("Reason"), "Old damage");
    await user.click(form.getByRole("button", { name: "Save the decision" }));
    await waitFor(() =>
      expect(posts("recommendations")).toEqual([
        ["/recommendations/3/approve", { override, reason: "Old damage" }],
      ]),
    );
  });

  it("rejects only with a reason, and the agent can start again", async () => {
    const { user, form } = await openDecision();
    await user.click(form.getByLabelText("Reject the proposal"));
    await user.click(form.getByRole("button", { name: "Save the decision" }));
    expect(posts("recommendations")).toEqual([]);
    await user.type(form.getByLabelText("Reason"), "Wrong clause");
    await user.click(form.getByRole("button", { name: "Save the decision" }));
    expect(await screen.findByRole("button", { name: "Start the agent again" })).toBeTruthy();
    expect(posts("recommendations")).toEqual([
      ["/recommendations/3/reject", { reason: "Wrong clause" }],
    ]);
  });

  it("shows what the server refuses and keeps the form", async () => {
    const problem = "The highest possible offer is £460.00";
    backend.agentProblems = [
      { status: 422, message: "Not allowed", details: [{ field: "override.amount", problem }] },
    ];
    const { user, form } = await openDecision();
    await user.click(form.getByLabelText("Reject the proposal"));
    await user.type(form.getByLabelText("Reason"), "Too high");
    await user.click(form.getByRole("button", { name: "Save the decision" }));
    expect((await form.findByRole("alert")).textContent).toContain(problem);
    expect((form.getByLabelText("Reason") as HTMLTextAreaElement).value).toBe("Too high");
  });

  it("shows the decision of someone who was faster", async () => {
    const { user, form } = await openDecision();
    backend.agentProblems = [{ status: 409, message: "Already decided" }];
    const decided = { status: "OVERRIDDEN", final_action: "REFER_SIU", decided_by: "teamlead2" };
    backend.run = {
      ...sampleRun(),
      recommendation: Object.assign(sampleProposal(), decided),
    };
    await user.click(form.getByLabelText("Approve the proposal"));
    await user.click(form.getByRole("button", { name: "Save the decision" }));
    expect(await screen.findByText("Refer to special investigations (SIU)")).toBeTruthy();
    expect(screen.queryByRole("form", { name: "Your decision" })).toBeNull();
  });
});

describe("approvals", () => {
  it("lists what waits, and a row opens the claim and leads back", async () => {
    backend.role = "team_leader";
    proposalWaits();
    const user = await open("/claims");
    await user.click(await screen.findByRole("link", { name: "Approvals" }));
    const link = await screen.findByRole("link", { name: "CLM-S-0001" });
    const row = link.closest("tr") as HTMLElement;
    expect(row.textContent).toContain("Settlement offer (simulated): £460.00");
    expect(row.textContent).toContain("started by handler1");
    await user.click(link);
    expect(await screen.findByRole("form", { name: "Your decision" })).toBeTruthy();
    await user.click(screen.getByRole("link", { name: "Back to the approvals" }));
    expect(await screen.findByRole("heading", { name: "Approvals" })).toBeTruthy();
  });

  it("says when nothing waits", async () => {
    backend.role = "team_leader";
    backend.waiting = [];
    await open("/approvals");
    expect(await screen.findByText("No proposal is waiting.")).toBeTruthy();
  });

  it("is not in a handler's menu, and the server refuses the address", async () => {
    await open("/approvals");
    expect((await screen.findByRole("alert")).textContent).toContain("do not have permission");
    expect(screen.queryByRole("link", { name: "Approvals" })).toBeNull();
  });
});

describe("agent beside the wording chat", () => {
  it("shows the run of the claim that the claim page links to, without a decision", async () => {
    backend.role = "team_leader";
    proposalWaits();
    const user = await open("/claims/CLM-S-0001");
    await user.click(await screen.findByRole("link", { name: /next to the wording chat/ }));
    expect(await screen.findByRole("heading", { name: "Wording chat" })).toBeTruthy();
    expect(await screen.findByRole("heading", { name: "Proposal of the agent" })).toBeTruthy();
    expect(screen.queryByRole("form", { name: "Your decision" })).toBeNull();
    expect(screen.getByRole("link", { name: "Open claim CLM-S-0001" })).toBeTruthy();
  });

  it("is closed until a claim is chosen, and answers for any claim ID", async () => {
    const user = await open("/chat");
    const box = (await screen.findByText("Agent's work on a claim")).closest("details");
    expect(box?.open).toBe(false);
    await user.type(screen.getByLabelText("Claim ID"), " clm-s-0001 ");
    await user.click(screen.getByRole("button", { name: "Show" }));
    expect(await screen.findByText("The agent has not worked on this claim yet.")).toBeTruthy();
    expect(box?.open).toBe(true);
    await user.clear(screen.getByLabelText("Claim ID"));
    await user.type(screen.getByLabelText("Claim ID"), "CLM-X");
    await user.click(screen.getByRole("button", { name: "Show" }));
    expect(await screen.findByText("There is no claim with this ID.")).toBeTruthy();
  });
});
