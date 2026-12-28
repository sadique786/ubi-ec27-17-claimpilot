import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import type { CustomerStatus } from "../api/types";
import { installFakeBackend, sampleCustomerClaim, type FakeBackend } from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function check(user = userEvent.setup()) {
  for (const [label, value] of [
    ["Claim number", " CLM-S-0001 "],
    ["Policy number", "POL-S-0001"],
    ["Vehicle registration", "fp41 jgw"],
  ]) {
    await user.clear(screen.getByLabelText(label));
    await user.type(screen.getByLabelText(label), value);
  }
  await user.click(screen.getByRole("button", { name: "Show status" }));
  return user;
}

describe("customer status page", () => {
  it("shows the status and four facts without a login", async () => {
    renderApp("/status");
    await check();
    await screen.findByRole("heading", { name: "We are assessing your claim." });
    const names = screen.getAllByRole("term").map((term) => term.textContent);
    const values = screen.getAllByRole("definition").map((value) => value.textContent);
    expect(names).toEqual(["Claim number", "Type of loss", "Reported", "Last update"]);
    expect(values).toEqual(["CLM-S-0001", "Theft", "4 Jun 2026", "10 Jun 2026"]);
    expect(backend.requests).toHaveLength(1);
    const [request] = backend.requests;
    expect(request).toMatchObject({ method: "POST", path: "/customer/claim-status" });
    expect(request.authorization).toBeNull();
    expect(JSON.parse(request.body ?? "")).toEqual({
      claim_id: "CLM-S-0001",
      policy_no: "POL-S-0001",
      registration: "fp41 jgw",
    });
  });

  it.each<[CustomerStatus, RegExp]>([
    ["RECEIVED", /^We have received your claim\.$/],
    ["INFO_NEEDED", /^We need more information\. A claims handler will contact you\.$/],
    ["ASSESSED", /^The first assessment of your claim is complete\. A claims handler/],
  ])("has a sentence for %s", async (status, sentence) => {
    backend.customerReplies = [{ ...sampleCustomerClaim(), status }];
    renderApp("/status");
    await check();
    expect(await screen.findByRole("heading", { name: sentence })).toBeTruthy();
  });

  it.each<[number | "offline", RegExp]>([
    [404, /^We found no claim with these details\./],
    [429, /^Too many attempts\. Please wait a minute/],
    [500, /^We cannot show the status right now\./],
    ["offline", /^We cannot show the status right now\./],
  ])("explains the problem %s and removes the answer before it", async (problem, message) => {
    backend.customerReplies = [sampleCustomerClaim(), problem];
    renderApp("/status");
    const user = await check();
    await screen.findByText("We are assessing your claim.");
    await check(user);
    expect((await screen.findByRole("alert")).textContent).toMatch(message);
    expect(screen.queryByText("We are assessing your claim.")).toBeNull();
  });

  it("asks for all three facts before it sends anything", async () => {
    renderApp("/status");
    await userEvent.click(screen.getByRole("button", { name: "Show status" }));
    expect(backend.requests).toHaveLength(0);
  });

  it("is linked from the sign-in page, and shows no staff menu", async () => {
    renderApp("/login");
    const user = userEvent.setup();
    await user.click(screen.getByRole("link", { name: "Check the status of your claim" }));
    expect(screen.getByRole("heading", { name: "Check your claim" })).toBeTruthy();
    expect(screen.queryByRole("navigation")).toBeNull();
    await user.click(screen.getByRole("link", { name: "Staff sign-in" }));
    await signIn();
    expect(await screen.findByRole("navigation", { name: "Main" })).toBeTruthy();
  });
});
