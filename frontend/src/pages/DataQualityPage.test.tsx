import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { installFakeBackend, type FakeBackend } from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function openQuality(path = "/data-quality") {
  renderApp(path);
  const user = await signIn();
  await screen.findByRole("heading", { name: "Data quality" });
  return user;
}

async function rowOf(name: string) {
  const row = (await screen.findByRole("rowheader", { name })).closest("tr");
  return [...(row?.cells ?? [])].map((cell) => cell.textContent);
}

describe("data quality", () => {
  it("shows each check with its counts and what its result means", async () => {
    await openQuality();
    expect((await rowOf("Vehicle registration format")).slice(0, 5)).toEqual([
      "Vehicle registration format",
      "Warning",
      "! Flagged",
      "15,000",
      "1,200",
    ]);
    expect(await rowOf("One route per claim")).toEqual([
      "One route per claim",
      "Blocking",
      "✓ Passed",
      "10,000",
      "0",
      "",
    ]);
    expect(screen.getByText(/run was published on 9 Jun 2026, 06:00 UTC/)).toBeTruthy();
  });

  it("links an example claim to its screen, but not a policy number", async () => {
    const user = await openQuality();
    await user.click(await screen.findByText("Examples: 2 of 1,200"));
    expect(screen.getByText("POL-S-0007").closest("a")).toBeNull();
    await user.click(screen.getByRole("link", { name: "CLM-S-0001" }));
    expect(await screen.findByRole("region", { name: "Reported facts" })).toBeTruthy();
  });

  it("shows a failed run with the check that stopped it", async () => {
    const { run, checks } = backend.quality;
    if (run === null) throw new Error("the sample has a run");
    run.status = "FAILED";
    Object.assign(checks[2], { passed: false, failed_count: 1, sample_ids: ["CLM-S-0002"] });
    await openQuality();
    expect((await screen.findByRole("alert")).textContent).toContain("published nothing");
    expect(await rowOf("One route per claim")).toContain("✕ Run stopped");
    // The claim may not be in the database, so there is no link that could fail.
    expect(screen.getByText("CLM-S-0002").closest("a")).toBeNull();
  });

  it("says so when a run failed before its checks", async () => {
    if (backend.quality.run) backend.quality.run.status = "FAILED";
    backend.quality.checks = [];
    await openQuality();
    expect(await screen.findByText(/stopped before its checks/)).toBeTruthy();
  });

  it("explains an empty screen before the first run", async () => {
    backend.quality = { run: null, checks: [] };
    await openQuality();
    expect(await screen.findByText(/No pipeline run has finished yet/)).toBeTruthy();
  });

  it("offers to try again when the checks cannot be loaded", async () => {
    backend.failQualityWith = 500;
    const user = await openQuality();
    expect((await screen.findByRole("alert")).textContent).toContain("Internal server error");
    backend.failQualityWith = null;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await rowOf("Dates in order")).toContain("✓ Passed");
  });

  it("never asks for the run history as a handler", async () => {
    await openQuality();
    await rowOf("Dates in order");
    expect(screen.queryByRole("region", { name: "Run history" })).toBeNull();
    expect(backend.requests.filter((r) => r.path.startsWith("/pipeline"))).toEqual([]);
  });

  it("shows a team leader the run history, page by page", async () => {
    backend.role = "team_leader";
    const user = await openQuality();
    expect((await rowOf("26 May 2026, 06:00 UTC")).slice(1, 6)).toEqual([
      "26 May 2026, 06:01 UTC",
      "Failed",
      "None",
      "None",
      "None",
    ]);
    expect((await rowOf("25 May 2026, 06:00 UTC")).slice(2, 6)).toEqual([
      "Published",
      "10,000",
      "9,990",
      "9,990",
    ]);
    const history = within(screen.getByRole("region", { name: "Run history" }));
    await user.click(history.getByRole("button", { name: "Next" }));
    expect(await rowOf("1 May 2026, 06:00 UTC")).toContain("Published");
    expect(history.getByText("Page 2 of 2 (26 runs)")).toBeTruthy();
  });
});
