// Small display helpers. They only change how values look, never the values themselves.
import type { Role } from "./api/types";

// "AWAITING_APPROVAL" -> "Awaiting approval", "third_party_injury" -> "Third party injury"
export function humanize(value: string): string {
  const words = value.toLowerCase().replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function roleLabel(role: Role): string {
  return role === "team_leader" ? "Team leader" : "Claims handler";
}

// Shown in UTC so every user (and every test run) sees the same text.
const dateTimeFormat = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

export function formatDateTime(isoDateTime: string): string {
  return `${dateTimeFormat.format(new Date(isoDateTime))} UTC`;
}
