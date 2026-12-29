import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { installFakeBackend, TOKEN, type FakeBackend } from "./test/fakeBackend";
import { renderApp, signIn } from "./test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function signInAndWaitForQueue(path = "/login") {
  renderApp(path);
  const user = await signIn();
  await screen.findByText("CLM-S-0001");
  return user;
}

const claimRequests = () => backend.requests.filter((r) => r.path.startsWith("/claims"));

describe("login", () => {
  it("sends a signed-out visitor from /claims to the login page", () => {
    renderApp("/claims");
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
    expect(backend.requests).toHaveLength(0);
  });

  it("shows the server's generic message for bad credentials and stays signed out", async () => {
    renderApp("/login");
    await signIn("handler1", "wrong-password");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("Incorrect username or password");
    expect((screen.getByLabelText("Password") as HTMLInputElement).value).toBe("");
    expect(claimRequests()).toHaveLength(0);
    expect(screen.queryByRole("heading", { name: "Claims queue" })).toBeNull();
  });

  it("shows the same message for an unknown username", async () => {
    renderApp("/login");
    await signIn("nobody", "whatever-password");
    expect((await screen.findByRole("alert")).textContent).toBe("Incorrect username or password");
  });

  it("signs in, shows the user, and keeps the token out of browser storage", async () => {
    await signInAndWaitForQueue();
    expect(screen.getByText("handler1 (Claims handler)")).toBeTruthy();
    expect(claimRequests()[0].authorization).toBe(`Bearer ${TOKEN}`);
    expect(JSON.stringify({ ...localStorage })).not.toContain(TOKEN);
    expect(JSON.stringify({ ...sessionStorage })).not.toContain(TOKEN);
    expect(document.cookie).not.toContain(TOKEN);
  });

  it("returns to the page the visitor asked for after signing in", async () => {
    renderApp("/claims?status=NEW");
    await signIn();
    await screen.findByText("Page 1 of 1 (13 claims)");
    expect(claimRequests()[0].path).toBe("/claims?page=1&size=25&status=NEW");
  });

  it("signs out to the login page, and the next user starts without the old filters", async () => {
    const user = await signInAndWaitForQueue("/claims?status=NEW");
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
    await signIn();
    await screen.findByText("Page 1 of 2 (26 claims)");
    expect(claimRequests().at(-1)?.path).toBe("/claims?page=1&size=25");
  });
});

describe("claims queue", () => {
  it("shows the first page of all 26 claims", async () => {
    await signInAndWaitForQueue();
    expect(screen.getAllByRole("row")).toHaveLength(1 + 25); // header + one page
    expect(screen.getByText("Page 1 of 2 (26 claims)")).toBeTruthy();
    expect(claimRequests()[0].path).toBe("/claims?page=1&size=25");
  });

  it("shows money with all its digits, signals, decisions and unknown policies", async () => {
    await signInAndWaitForQueue();
    const first = screen.getByText("CLM-S-0001").closest("tr") as HTMLElement;
    expect(within(first).getByText("£1,000,000.10")).toBeTruthy();
    expect(within(first).getByText("Late report, Early loss")).toBeTruthy();
    const decided = screen.getByText("CLM-S-0003").closest("tr") as HTMLElement;
    expect(within(decided).getByText("New")).toBeTruthy();
    expect(within(decided).getByText("SIU referral")).toBeTruthy();
    // The columns that the redesign put together or added.
    expect(within(decided).getByText("Score 30")).toBeTruthy();
    expect(within(decided).getByText("3 Jun 2026")).toBeTruthy(); // the loss
    expect(within(decided).getByText("9 Jun 2026")).toBeTruthy(); // the decision
    const orphan = screen.getByText("CLM-S-0009").closest("tr") as HTMLElement;
    expect(within(orphan).getByText("Unknown policy")).toBeTruthy();
  });

  it("pages forward and back", async () => {
    const user = await signInAndWaitForQueue();
    const previous = screen.getByRole("button", { name: "Previous" }) as HTMLButtonElement;
    expect(previous.disabled).toBe(true);
    await user.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText("Page 2 of 2 (26 claims)");
    expect(screen.getByText("CLM-S-0026")).toBeTruthy();
    expect(claimRequests().at(-1)?.path).toBe("/claims?page=2&size=25");
    expect((screen.getByRole("button", { name: "Next" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("sends filters to the API and starts again at page 1", async () => {
    const user = await signInAndWaitForQueue();
    await user.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText("Page 2 of 2 (26 claims)");

    await user.selectOptions(screen.getByLabelText("Status"), "NEW");
    await screen.findByText("Page 1 of 1 (13 claims)");
    expect(claimRequests().at(-1)?.path).toBe("/claims?page=1&size=25&status=NEW");

    await user.selectOptions(screen.getByLabelText("Loss type"), "theft");
    await waitFor(() =>
      expect(claimRequests().at(-1)?.path).toBe(
        "/claims?page=1&size=25&status=NEW&loss_type=theft",
      ),
    );
  });

  it.each([
    ["Suggested route", "COMPLEX", "route=COMPLEX"],
    ["Cover type", "TPFT", "cover_type=TPFT"],
    ["Time target", "OVERDUE", "sla=OVERDUE"],
    ["Sort by", "due_soonest", "sort=due_soonest"],
  ])("sends the %s choice", async (label, value, expected) => {
    const user = await signInAndWaitForQueue();
    await user.selectOptions(screen.getByLabelText(label), value);
    await waitFor(() =>
      expect(claimRequests().at(-1)?.path).toBe(`/claims?page=1&size=25&${expected}`),
    );
  });

  it("searches on Enter, not on every key", async () => {
    const user = await signInAndWaitForQueue();
    await user.type(screen.getByLabelText("Search"), " CLM-S-0007 ");
    expect(claimRequests()).toHaveLength(1);
    await user.keyboard("{Enter}");
    await screen.findByText("Page 1 of 1 (1 claim)");
    expect(claimRequests()).toHaveLength(2);
    expect(claimRequests().at(-1)?.path).toBe("/claims?page=1&size=25&q=CLM-S-0007");
  });

  it("shows live counts per queue and filters by queue", async () => {
    const user = await signInAndWaitForQueue();
    await screen.findByRole("button", { name: "All 1,236" });
    expect(screen.getByRole("button", { name: "Standard 1,235" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Fast track 0" })).toBeTruthy();
    const siu = screen.getByRole("button", { name: "SIU referral 1" });
    await user.click(siu);
    await screen.findByText("Page 1 of 1 (1 claim)");
    expect(screen.getByText("CLM-S-0003")).toBeTruthy();
    expect(siu.getAttribute("aria-pressed")).toBe("true");
  });

  it("keeps working without the counts and can load them again", async () => {
    backend.failWorkloadWith = 500;
    const user = await signInAndWaitForQueue();
    await screen.findByText("The counts could not be loaded.");
    expect(screen.getByRole("button", { name: "Standard" })).toBeTruthy();
    backend.failWorkloadWith = null;
    await user.click(screen.getByRole("button", { name: "Load counts again" }));
    expect(await screen.findByRole("button", { name: "Standard 1,235" })).toBeTruthy();
  });

  it("reads every filter from the URL and ignores values it does not know", async () => {
    renderApp(
      "/claims?queue=STANDARD&route=STANDARD&status=NEW&loss_type=collision&cover_type=COMP" +
        "&sla=OVERDUE&as_of=2026-06-10T08:00:00Z&q=CLM&sort=highest_score&page=1",
    );
    const user = await signIn();
    await screen.findByText(/^Page 1 of 1/);
    expect(claimRequests()[0].path).toBe(
      "/claims?page=1&size=25&queue=STANDARD&route=STANDARD&status=NEW&loss_type=collision" +
        "&cover_type=COMP&sla=OVERDUE&as_of=2026-06-10T08%3A00%3A00Z&q=CLM&sort=highest_score",
    );
    await user.click(screen.getByRole("button", { name: "Clear all filters" }));
    await screen.findByText("Page 1 of 2 (26 claims)");
    expect((screen.getByLabelText("Search") as HTMLInputElement).value).toBe("");
  });

  it("falls back to the plain queue for unknown values in the URL", async () => {
    await signInAndWaitForQueue(
      "/claims?queue=x&route=SIU_REFERRAL&status=new&sla=late&as_of=2026-06-10&sort=up&page=-4",
    );
    expect(claimRequests()[0].path).toBe("/claims?page=1&size=25");
  });

  it("says which time the claims belong to, and goes back to the present", async () => {
    const user = await signInAndWaitForQueue("/claims?sla=OVERDUE&as_of=2026-06-10T08:00:00Z");
    expect(screen.getByText("10 Jun 2026, 08:00 UTC")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Use the present time" }));
    await waitFor(() =>
      expect(claimRequests().at(-1)?.path).toBe("/claims?page=1&size=25&sla=OVERDUE"),
    );
    expect(screen.queryByText("10 Jun 2026, 08:00 UTC")).toBeNull();
  });

  it("offers the last page when the page number is too high", async () => {
    renderApp("/claims?page=9");
    const user = await signIn();
    await user.click(await screen.findByRole("button", { name: "Go to the last page (2)" }));
    expect(await screen.findByText("CLM-S-0026")).toBeTruthy();
  });

  it("never shows a late answer to an old filter", async () => {
    const user = await signInAndWaitForQueue();
    const answerNow = window.fetch;
    let release = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    // Only the request for theft waits; the fire request that follows is answered at once.
    window.fetch = async (input, init) => {
      if (String(input).includes("loss_type=theft")) await gate;
      return answerNow(input, init);
    };
    await user.selectOptions(screen.getByLabelText("Loss type"), "theft");
    expect(screen.getByText("Loading claims…")).toBeTruthy();
    await user.selectOptions(screen.getByLabelText("Loss type"), "fire");
    await screen.findByText("CLM-S-0003");
    release();
    await waitFor(() => expect(claimRequests().at(-1)?.path).toContain("loss_type=theft"));
    await new Promise((resolve) => setTimeout(resolve, 20)); // let the late answer arrive
    expect(screen.getByText("CLM-S-0003")).toBeTruthy();
    expect(screen.queryByText("CLM-S-0002")).toBeNull();
  });

  it("says so when no claim matches", async () => {
    const user = await signInAndWaitForQueue();
    await user.selectOptions(screen.getByLabelText("Loss type"), "flood");
    expect(await screen.findByText("No claims match these filters.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Show all claims" }));
    expect(await screen.findByText("Page 1 of 2 (26 claims)")).toBeTruthy();
  });

  it.each([
    ["newest", "Reported", "descending"],
    ["due_soonest", "Decision due", "ascending"],
    ["highest_score", "Suggested route", "descending"],
  ])("marks the column that %s sorts by", async (sort, column, direction) => {
    await signInAndWaitForQueue(`/claims?sort=${sort}`);
    const sorted = screen
      .getAllByRole("columnheader")
      .filter((heading) => heading.hasAttribute("aria-sort"));
    expect(sorted.map((h) => [h.textContent, h.getAttribute("aria-sort")])).toEqual([
      [column, direction],
    ]);
  });

  it("returns to the login page with a notice when the token stops working", async () => {
    backend.failClaimsWith = 401;
    renderApp("/login");
    await signIn();
    expect(await screen.findByText("Your session has ended. Please sign in again.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
  });

  it("returns to the same view after a session that ended by itself", async () => {
    const user = await signInAndWaitForQueue();
    backend.failClaimsWith = 401;
    await user.selectOptions(screen.getByLabelText("Status"), "NEW");
    await screen.findByText("Your session has ended. Please sign in again.");
    backend.failClaimsWith = null;
    await signIn();
    expect(await screen.findByText("Page 1 of 1 (13 claims)")).toBeTruthy();
  });

  it("gives the next user their own menu after a session that ended by itself", async () => {
    const user = await signInAndWaitForQueue();
    expect(screen.queryByRole("link", { name: "Approvals" })).toBeNull();
    backend.failClaimsWith = 401;
    await user.selectOptions(screen.getByLabelText("Status"), "NEW");
    await screen.findByText("Your session has ended. Please sign in again.");
    backend.failClaimsWith = null;
    backend.role = "team_leader";
    await signIn();
    expect(await screen.findByRole("link", { name: "Approvals" })).toBeTruthy();
    expect(screen.getByText("handler1 (Team leader)")).toBeTruthy();
  });

  it("shows the server's safe message with the request ID, and retries", async () => {
    backend.failClaimsWith = 500;
    renderApp("/login");
    const user = await signIn();
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("Internal server error")).toBeTruthy();
    expect(within(alert).getByText("Request ID: req-test")).toBeTruthy();
    backend.failClaimsWith = null;
    await user.click(within(alert).getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("CLM-S-0001")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("menu", () => {
  it("opens and closes on narrow screens and says so to screen readers", async () => {
    const user = await signInAndWaitForQueue();
    const button = screen.getByRole("button", { name: "Menu" });
    expect(button.getAttribute("aria-expanded")).toBe("false");
    await user.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    await user.click(screen.getByRole("link", { name: "Claims queue" }));
    expect(button.getAttribute("aria-expanded")).toBe("false");
  });

  it("closes on Escape and gives the focus back to its button", async () => {
    const user = await signInAndWaitForQueue();
    const button = screen.getByRole("button", { name: "Menu" });
    await user.click(button);
    await user.tab(); // into the menu
    expect(document.activeElement).toBe(screen.getByRole("link", { name: "Overview" }));
    await user.keyboard("{Escape}");
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(button);
  });

  it("closes when a click or the focus goes to the page behind it", async () => {
    const user = await signInAndWaitForQueue();
    const button = screen.getByRole("button", { name: "Menu" });
    await user.click(button);
    await user.click(screen.getByRole("heading", { name: "Claims queue" }));
    expect(button.getAttribute("aria-expanded")).toBe("false");

    await user.click(button);
    screen.getByRole("button", { name: "Sign out" }).focus(); // the last control of the menu
    expect(button.getAttribute("aria-expanded")).toBe("true");
    await user.tab();
    expect(button.getAttribute("aria-expanded")).toBe("false");
  });

  it("lists the screens for each role and marks the current one", async () => {
    const names = () =>
      within(screen.getByRole("navigation", { name: "Main" }))
        .getAllByRole("link")
        .map((link) => link.textContent);
    const user = await signInAndWaitForQueue();
    const all = ["Overview", "Claims queue", "New claim", "Wording chat", "Data quality"];
    expect(names()).toEqual(all);
    const current = screen.getByRole("link", { current: "page" });
    expect(current.textContent).toBe("Claims queue");

    await user.click(screen.getByRole("button", { name: "Sign out" }));
    backend.role = "team_leader";
    await signIn();
    await screen.findByText("CLM-S-0001");
    expect(names()).toEqual([...all.slice(0, 3), "Approvals", ...all.slice(3)]);
  });
});
