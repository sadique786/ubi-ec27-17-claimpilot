import { describe, expect, it } from "vitest";
import { formatDateTime, humanize, roleLabel } from "./format";

describe("format helpers", () => {
  it("humanizes enum values", () => {
    expect(humanize("AWAITING_APPROVAL")).toBe("Awaiting approval");
    expect(humanize("third_party_injury")).toBe("Third party injury");
  });

  it("labels roles", () => {
    expect(roleLabel("handler")).toBe("Claims handler");
    expect(roleLabel("team_leader")).toBe("Team leader");
  });

  it("shows date-times in UTC regardless of the machine's time zone", () => {
    expect(formatDateTime("2026-06-04T09:30:00Z")).toBe("4 Jun 2026, 09:30 UTC");
  });
});
