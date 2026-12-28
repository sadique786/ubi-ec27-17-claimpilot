import { fireEvent, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { gridStep } from "../components/MonthChart";
import { installFakeBackend, type FakeBackend } from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function openOverview() {
  renderApp("/overview");
  const user = await signIn();
  await screen.findByRole("region", { name: "Work now" });
  return user;
}

// The cells of a table row, e.g. ["Standard", "1,200", "35", "0", "0", "0", "1,235"].
async function rowOf(regionName: string, rowName: string) {
  const region = within(await screen.findByRole("region", { name: regionName }));
  const row = (await region.findByRole("rowheader", { name: rowName })).closest("tr");
  return [...(row?.cells ?? [])].map((cell) => cell.textContent);
}

describe("overview", () => {
  it("counts the live work per queue and status, with totals", async () => {
    await openOverview();
    expect(await rowOf("Work now", "Standard")).toEqual([
      "Standard",
      "1,200",
      "35",
      "0",
      "0",
      "0",
      "1,235",
    ]);
    expect(await rowOf("Work now", "SIU referral")).toEqual([
      "SIU referral",
      "0",
      "0",
      "0",
      "1",
      "0",
      "1",
    ]);
    expect(await rowOf("Work now", "All queues")).toEqual([
      "All queues",
      "1,200",
      "35",
      "0",
      "1",
      "0",
      "1,236",
    ]);
  });

  it("opens the queue with the filters of the number that was clicked", async () => {
    const user = await openOverview();
    await rowOf("Work now", "Standard"); // wait for it
    await user.click(screen.getAllByRole("link", { name: "35" })[0]); // the second is the total
    expect(await screen.findByRole("heading", { name: "Claims queue" })).toBeTruthy();
    const last = backend.requests.filter((r) => r.path.startsWith("/claims?")).at(-1);
    expect(last?.path).toContain("queue=STANDARD");
    expect(last?.path).toContain("status=UNDER_TRIAGE");
  });

  it("says for each part when it was measured", async () => {
    await openOverview();
    expect(await screen.findByText(/Counted at 10 Jun 2026, 08:00 UTC/)).toBeTruthy();
    expect(await screen.findByText(/1,000 claims.*9 Jun 2026, 06:00 UTC/)).toBeTruthy();
  });

  it("counts the time targets per queue, with totals", async () => {
    await openOverview();
    expect(await rowOf("Time targets", "Standard")).toEqual([
      "Standard",
      "5 days",
      "1,100",
      "30",
      "104",
      "0",
      "0",
      "1,234",
    ]);
    expect(await rowOf("Time targets", "All queues")).toEqual([
      "All queues",
      "–",
      "1,100",
      "30",
      "104",
      "1",
      "1",
      "1,236",
    ]);
  });

  it("opens exactly the claims behind a time target, at the time of the count", async () => {
    const user = await openOverview();
    await rowOf("Time targets", "Standard"); // wait for it
    const region = within(screen.getByRole("region", { name: "Time targets" }));
    await user.click(region.getAllByRole("link", { name: "30" })[0]);
    expect(await screen.findByRole("heading", { name: "Claims queue" })).toBeTruthy();
    const last = backend.requests.filter((r) => r.path.startsWith("/claims?")).at(-1);
    const sent = new URLSearchParams(last?.path.split("?")[1]);
    expect(Object.fromEntries(sent)).toEqual({
      page: "1",
      size: "25",
      route: "STANDARD",
      sla: "DUE_SOON",
      as_of: "2026-06-10T08:00:00.123456Z",
    });
    expect(screen.getByText("10 Jun 2026, 08:00 UTC")).toBeTruthy();
  });

  it("shows the time targets at a chosen time, and at the present time again", async () => {
    const user = await openOverview();
    await rowOf("Time targets", "Standard");
    const region = within(screen.getByRole("region", { name: "Time targets" }));
    const field = () => region.getByLabelText("Show figures as of (UTC)");
    const asked = () => backend.requests.filter((r) => r.path.startsWith("/metrics/sla")).at(-1);
    fireEvent.change(field(), { target: { value: "2026-06-05T12:30" } });
    await user.click(region.getByRole("button", { name: "Show" }));
    expect(await region.findByText("5 Jun 2026, 12:30 UTC")).toBeTruthy();
    expect(asked()?.path).toBe("/metrics/sla?as_of=2026-06-05T12%3A30%3A00Z");

    fireEvent.change(field(), { target: { value: "2030-01-01T00:00" } });
    await user.click(region.getByRole("button", { name: "Show" }));
    expect((await region.findByRole("alert")).textContent).toContain("must not be in the future");

    await user.click(region.getByRole("button", { name: "Use the present time" }));
    expect(await region.findByText("10 Jun 2026, 08:00 UTC")).toBeTruthy();
    expect(asked()?.path).toBe("/metrics/sla");
  });

  it("shows the routes from fast track to complex, with their two figures", async () => {
    await openOverview();
    const name = "Claims by suggested route";
    expect(await rowOf(name, "Standard")).toEqual(["Standard", "500", "£3,420.79", "8.8%"]);
    const region = screen.getByRole("region", { name });
    const names = within(region)
      .getAllByRole("rowheader")
      .map((cell) => cell.textContent);
    expect(names).toEqual(["Fast track", "Standard", "Complex"]);
    // The bars are in proportion to the largest number.
    const bars = [...region.querySelectorAll<SVGElement>(".bar")];
    expect(bars.map((bar) => bar.style.width)).toEqual(["60%", "100%", "40%"]);
  });

  it("shows the loss types with the most claims first", async () => {
    await openOverview();
    const region = await screen.findByRole("region", { name: "Claims by loss type" });
    const names = within(region)
      .getAllByRole("rowheader")
      .map((cell) => cell.textContent);
    expect(names).toEqual(["Theft", "Collision"]);
  });

  it("keeps a month without claims in the chart and in its table", async () => {
    await openOverview();
    const name = "Claims reported per month";
    expect(await rowOf(name, "Feb 2026")).toEqual(["Feb 2026", "100", "500", "200", "800"]);
    expect(await rowOf(name, "Mar 2026")).toEqual(["Mar 2026", "0", "0", "0", "0"]);
    expect(await rowOf(name, "Apr 2026")).toEqual(["Apr 2026", "200", "0", "0", "200"]);
  });

  it("stacks the routes of a month without changing their total height", async () => {
    await openOverview();
    const february = (await screen.findByTestId("2026-02-01")).parentElement;
    const parts = [...(february?.querySelectorAll("rect[class]") ?? [])].map((part) => ({
      route: part.getAttribute("class"),
      y: Number(part.getAttribute("y")),
      height: Number(part.getAttribute("height")),
    }));
    // The axis ends at 800, the total, so one claim is a quarter of a pixel.
    expect(parts).toEqual([
      { route: "fast_track", y: 175, height: 25 },
      { route: "standard", y: 50, height: 125 - 2 }, // 2 pixels are the gap below it
      { route: "complex", y: 0, height: 50 - 2 },
    ]);
  });

  it("shows the numbers of the month under the mouse", async () => {
    await openOverview();
    const legend = () => document.querySelector(".legend")?.textContent;
    const april = await screen.findByTestId("2026-04-01");
    expect(legend()).toContain("All months");
    expect(legend()).toContain("Fast track 300");
    fireEvent.pointerEnter(april);
    expect(legend()).toContain("Apr 2026");
    expect(legend()).toContain("Fast track 200");
    expect(legend()).toContain("Complex 0");
    fireEvent.pointerLeave(screen.getByRole("img"));
    expect(legend()).toContain("All months");
  });

  it("keeps the live counts when the charts cannot be loaded, and tries again", async () => {
    backend.failMetricsWith = 500;
    const user = await openOverview();
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(await rowOf("Work now", "Standard")).toContain("1,200");
    backend.failMetricsWith = null;
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("region", { name: "Claims by loss type" })).toBeTruthy();
  });

  it("explains missing charts before the first pipeline run", async () => {
    backend.metrics = {
      run_id: null,
      as_of: null,
      total_claims: 0,
      by_route: [],
      by_loss_type: [],
      by_month: [],
    };
    await openOverview();
    expect(await screen.findByText(/No pipeline run has published claims yet/)).toBeTruthy();
  });
});

describe("gridStep", () => {
  it.each([
    [1, 1],
    [5, 1],
    [6, 2],
    [25, 5],
    [26, 10],
    [765, 200],
    [10000, 2000],
  ])("for up to %i claims is %i", (largest, step) => {
    expect(gridStep(largest)).toBe(step);
  });
});
