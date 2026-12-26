import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// jsdom has no layout, so it cannot scroll. Tests can still check that it was asked to.
window.scrollTo = vi.fn();

// Remove rendered components after each test so tests do not see each other's output.
afterEach(() => {
  cleanup();
});
