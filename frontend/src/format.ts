// Small display helpers. They only change how values look, never the values themselves.
import type {
  Action,
  CoverageResult,
  CoverType,
  CustomerStatus,
  Role,
  Route,
  SlaState,
} from "./api/types";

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

export const SLA_LABELS: Record<SlaState, string> = {
  OVERDUE: "Overdue",
  DUE_SOON: "Due within 24 hours",
  DUE_LATER: "Due later",
  DECIDED_IN_TIME: "Decided in time",
  DECIDED_LATE: "Decided late",
};

export const COVERAGE_LABELS: Record<CoverageResult, string> = {
  COVERED: "Covered",
  NOT_COVERED: "Not covered",
  REFER: "Refer: a person must decide",
};

// What a customer reads. The last one is the same for every decision, so the page never says
// that a claim was referred to special investigations.
export const CUSTOMER_STATUS_TEXT: Record<CustomerStatus, string> = {
  RECEIVED: "We have received your claim.",
  IN_ASSESSMENT: "We are assessing your claim.",
  INFO_NEEDED: "We need more information. A claims handler will contact you.",
  ASSESSED:
    "The first assessment of your claim is complete. A claims handler will contact you about the next step.",
};

export const ACTION_LABELS: Record<Action, string> = {
  CONFIRM_ROUTE: "Confirm the route of the rules",
  CHANGE_ROUTE: "Change the route",
  REFER_SIU: "Refer to special investigations (SIU)",
  SETTLEMENT_OFFER: "Settlement offer (simulated)",
  REQUEST_INFO: "Ask for more information",
};

// "Settlement offer (simulated): £460.00", "Confirm the route of the rules: Fast track"
export function actionText(action: Action, route: Route | null, amount: string | null): string {
  if (action === "SETTLEMENT_OFFER" && amount !== null) {
    return `${ACTION_LABELS[action]}: ${formatMoney(amount)}`;
  }
  const withRoute = action === "CONFIRM_ROUTE" || action === "CHANGE_ROUTE";
  return withRoute && route !== null
    ? `${ACTION_LABELS[action]}: ${humanize(route)}`
    : ACTION_LABELS[action];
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

// 2345678 -> "2.2 MB", 900 -> "1 KB"
export function formatSize(bytes: number): string {
  const kilobytes = bytes / 1024;
  return kilobytes < 1024
    ? `${Math.ceil(kilobytes)} KB`
    : `${(kilobytes / 1024).toFixed(1)} MB`;
}
