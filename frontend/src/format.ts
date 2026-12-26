// Small display helpers. They only change how values look, never the values themselves.
import type { CoverType, Role } from "./api/types";

// "AWAITING_APPROVAL" -> "Awaiting approval", "third_party_injury" -> "Third party injury",
// "SIU_REFERRAL" -> "SIU referral" (an abbreviation: special investigations unit)
export function humanize(value: string): string {
  const words = value.toLowerCase().replaceAll("_", " ").replace(/\bsiu\b/, "SIU");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function roleLabel(role: Role): string {
  return role === "team_leader" ? "Team leader" : "Claims handler";
}

export const COVER_LABELS: Record<CoverType, string> = {
  TPO: "Third party",
  TPFT: "Third party, fire, theft",
  COMP: "Comprehensive",
};

// Shown in UTC so every user (and every test run) sees the same text.
const dateTimeFormat = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

export function formatDateTime(isoDateTime: string): string {
  return `${dateTimeFormat.format(new Date(isoDateTime))} UTC`;
}

const dateFormat = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });

// Takes a date ("2026-06-03") or a date-time and shows the UTC day.
export function formatDate(isoDate: string): string {
  return dateFormat.format(new Date(isoDate));
}

const monthFormat = new Intl.DateTimeFormat("en-GB", {
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

// "2026-08-01" -> "Aug 2026"
export function formatMonth(isoDate: string): string {
  return monthFormat.format(new Date(isoDate));
}

const moneyFormat = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" });

// "4137.50" -> "£4,137.50". The API sends money as a decimal string, and Intl formats the
// string itself, so the amount is never turned into a binary floating-point number.
export function formatMoney(amount: string): string {
  return moneyFormat.format(amount as `${number}`);
}

const shareFormat = new Intl.NumberFormat("en-GB", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

// "0.0883" -> "8.8%"
export function formatShare(share: string): string {
  return shareFormat.format(share as `${number}`);
}

export function formatCount(count: number): string {
  return count.toLocaleString("en-GB");
}
