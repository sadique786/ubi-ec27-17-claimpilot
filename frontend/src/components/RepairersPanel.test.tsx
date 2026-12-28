import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { installFakeBackend, sampleRepairers, type FakeBackend } from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function openPanel() {
  renderApp("/claims/CLM-S-0001");
  const user = await signIn();
  return { user, panel: within(await screen.findByRole("region", { name: "Repairer suggestion" })) };
}

describe("repairer suggestion", () => {
  it("lists the repairers in the server's order, with the reasons", async () => {
    backend.repairers = sampleRepairers();
    const { panel } = await openPanel();
    const rows = (await panel.findAllByRole("listitem")).map((row) => row.textContent);
    expect(rows).toEqual([
      "Sample Bodyshop 07Repairs bodywork · Specialist for BMW · Can start in 7 days",
      "Sample Bodyshop 01Repairs bodywork · Works on all makes · Can start in 4 days",
    ]);
    expect(panel.getByText(/Nothing is booked, and nobody is contacted/)).toBeTruthy();
  });

  it("says why there is no suggestion", async () => {
    const { panel } = await openPanel();
    expect(await panel.findByText("No suggestion. The car was stolen.")).toBeTruthy();
    expect(panel.queryByRole("list")).toBeNull();
  });

  it("asks again when the claim changes", async () => {
    const { user } = await openPanel();
    const asked = () => backend.requests.filter((r) => r.path.includes("/repairers")).length;
    await waitFor(() => expect(asked()).toBe(1));
    await user.click(screen.getByRole("button", { name: "Start the agent" }));
    await waitFor(() => expect(asked()).toBe(2));
  });
});
