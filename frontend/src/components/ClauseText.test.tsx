import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import manual from "../../../corpus/claims_handling_manual.md?raw";
import wording from "../../../corpus/motor_policy_wording.md?raw";
import { ClauseText } from "./ClauseText";

describe("clause text", () => {
  it("shows tables and bold words, and keeps the rest as text", () => {
    const text =
      "Add the points:\n\n| Fact | Points |\n|---|---|\n| **Injury** | 60 |\n| Theft | 15 |\n\n" +
      "- One **limit**\n- <b>Not HTML</b>";
    const { container } = render(<ClauseText text={text} />);
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows.map((row) => row.textContent)).toEqual(["FactPoints", "Injury60", "Theft15"]);
    expect(Array.from(container.querySelectorAll("strong"), (s) => s.textContent)).toEqual([
      "Injury",
      "limit",
    ]);
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toContain("- <b>Not HTML</b>");
  });

  it.each([
    ["policy wording", wording],
    ["claims manual", manual],
  ])("leaves no table or bold marks in the %s", (_name, document) => {
    const { container } = render(<ClauseText text={document} />);
    expect(container.textContent).not.toMatch(/\*\*|\|/);
    expect(container.querySelectorAll("table").length).toBeGreaterThan(0);
  });
});
