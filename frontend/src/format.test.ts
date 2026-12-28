import { describe, expect, it } from "vitest";
import {
  formatCount,
  formatDate,
  formatDateTime,
  formatMoney,
  formatSize,
  humanize,
  roleLabel,
} from "./format";

describe("format helpers", () => {
  it("humanizes enum values", () => {
    expect(humanize("AWAITING_APPROVAL")).toBe("Awaiting approval");
    expect(humanize("third_party_injury")).toBe("Third party injury");
    expect(humanize("SIU_REFERRAL")).toBe("SIU referral");
  });

  it("labels roles", () => {
    expect(roleLabel("handler")).toBe("Claims handler");
    expect(roleLabel("team_leader")).toBe("Team leader");
  });

  it("shows date-times in UTC regardless of the machine's time zone", () => {
    expect(formatDateTime("2026-06-04T09:30:00Z")).toBe("4 Jun 2026, 09:30 UTC");
  });

  it("shows the UTC day of a date or a date-time", () => {
    expect(formatDate("2026-06-03")).toBe("3 Jun 2026");
    expect(formatDate("2026-06-04T23:59:00Z")).toBe("4 Jun 2026");
  });

  it("formats money from the string without losing a digit", () => {
    expect(formatMoney("4137.50")).toBe("£4,137.50");
    expect(formatMoney("0.00")).toBe("£0.00");
    // As a JavaScript number this would become ...992.
    expect(formatMoney("9007199254740993.10")).toBe("£9,007,199,254,740,993.10");
  });

  it("groups thousands in counts", () => {
    expect(formatCount(10000)).toBe("10,000");
    expect([900, 2_345_678].map(formatSize)).toEqual(["1 KB", "2.2 MB"]);
  });
});
