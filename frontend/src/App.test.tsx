import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { installFakeBackend, TOKEN, VALID_USER, type FakeBackend } from "./test/fakeBackend";
import { renderApp } from "./test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function signIn(username = VALID_USER.username, password = VALID_USER.password) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Username"), username);
  await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  return user;
}

async function signInAndWaitForQueue() {
  renderApp("/login");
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

  it("signs out back to the login page", async () => {
    const user = await signInAndWaitForQueue();
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
  });
});

describe("claims queue", () => {
  it("shows the first page of all 26 claims", async () => {
    await signInAndWaitForQueue();
    expect(screen.getAllByRole("row")).toHaveLength(1 + 25); // header + one page
    expect(screen.getByText("Page 1 of 2 (26 claims)")).toBeTruthy();
    expect(claimRequests()[0].path).toBe("/claims?page=1&size=25");
  });

  it("shows money exactly as the API sends it and marks orphan claims", async () => {
    await signInAndWaitForQueue();
    const first = screen.getByText("CLM-S-0001").closest("tr") as HTMLElement;
    expect(within(first).getByText("1000000.10")).toBeTruthy();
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

  it("says so when no claim matches", async () => {
    const user = await signInAndWaitForQueue();
    await user.selectOptions(screen.getByLabelText("Loss type"), "flood");
    expect(await screen.findByText("No claims match these filters.")).toBeTruthy();
  });

  it("returns to the login page with a notice when the token stops working", async () => {
    backend.failClaimsWith = 401;
    renderApp("/login");
    await signIn();
    expect(await screen.findByText("Your session has ended. Please sign in again.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Sign in" })).toBeTruthy();
  });

  it("shows the server's safe message when loading fails", async () => {
    backend.failClaimsWith = 500;
    renderApp("/login");
    await signIn();
    expect((await screen.findByRole("alert")).textContent).toBe("Internal server error");
  });
});
