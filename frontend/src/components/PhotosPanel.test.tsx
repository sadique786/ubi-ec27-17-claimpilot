import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  installFakeBackend,
  sampleHistory,
  samplePhotos,
  type FakeBackend,
} from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
  vi.stubGlobal("isSecureContext", true); // as on localhost
});

async function openPhotos() {
  renderApp("/claims/CLM-S-0001");
  const user = await signIn();
  const panel = within(await screen.findByRole("region", { name: "Photos" }));
  await panel.findByRole("button", { name: "Add details" });
  return { user, panel };
}

const photo = (content = "abc", type = "image/jpeg") => new File([content], "front.jpg", { type });
const sent = () => backend.requests.filter((r) => r.method === "POST" && r.path.includes("photos"));

describe("photos of a claim", () => {
  it("shows the saved details, with the caption as plain text", async () => {
    backend.photos = samplePhotos();
    const { panel } = await openPhotos();
    const row = panel.getByRole("rowheader", { name: "front.jpg" }).closest("tr");
    expect([...(row?.cells ?? [])].map((cell) => cell.textContent)).toEqual([
      "front.jpg",
      "Damage at the <b>front</b>",
      "JPEG",
      "2.2 MB",
      "5 Jun 2026, 10:00 UTC by handler1",
    ]);
    expect(panel.getByText(/The photo itself is not stored/)).toBeTruthy();
  });

  it("sends the details and never the photo", async () => {
    const { user, panel } = await openPhotos();
    await user.upload(panel.getByLabelText(/^Photo/), photo());
    await user.type(panel.getByLabelText("Caption (optional)"), "  Front ");
    backend.history = sampleHistory();
    await user.click(panel.getByRole("button", { name: "Add details" }));
    expect(await panel.findByRole("rowheader", { name: "front.jpg" })).toBeTruthy();
    expect(sent()).toHaveLength(1);
    expect(JSON.parse(sent()[0].body ?? "")).toEqual({
      file_name: "front.jpg",
      media_type: "image/jpeg",
      size_bytes: 3,
      // The published SHA-256 test value for the text "abc".
      sha256: "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
      caption: "Front",
    });
    // The form is empty again, and the history shows the new entry.
    expect((panel.getByLabelText("Caption (optional)") as HTMLInputElement).value).toBe("");
    expect(await screen.findByText("Status changed")).toBeTruthy();
  });

  it.each([
    ["This is not a JPEG, PNG or WebP file.", () => photo("abc", "image/gif")],
    ["This file is empty.", () => photo("")],
    ["This file is larger than 10 MB.", () => photo("x".repeat(10 * 1024 * 1024 + 1))],
  ])("says before sending: %s", async (message, file) => {
    const { user, panel } = await openPhotos();
    // A browser lets people choose any file, whatever the form suggests.
    panel.getByLabelText(/^Photo/).removeAttribute("accept");
    await user.upload(panel.getByLabelText(/^Photo/), file());
    await user.click(panel.getByRole("button", { name: "Add details" }));
    expect((await panel.findByRole("alert")).textContent).toBe(message);
    expect(sent()).toHaveLength(0);
  });

  it("asks for a photo if none is chosen", async () => {
    const { user, panel } = await openPhotos();
    await user.click(panel.getByRole("button", { name: "Add details" }));
    expect((await panel.findByRole("alert")).textContent).toBe("Choose a photo first.");
    expect(sent()).toHaveLength(0);
  });

  it("explains why it does not work without HTTPS on another computer", async () => {
    vi.stubGlobal("isSecureContext", false);
    const { user, panel } = await openPhotos();
    await user.upload(panel.getByLabelText(/^Photo/), photo());
    await user.click(panel.getByRole("button", { name: "Add details" }));
    expect((await panel.findByRole("alert")).textContent).toContain("only on localhost");
  });

  it("shows the server's answer and keeps the input", async () => {
    backend.photoProblems = [{ status: 409, message: "This photo is already on the claim" }];
    const { user, panel } = await openPhotos();
    await user.type(panel.getByLabelText("Caption (optional)"), "Front");
    await user.upload(panel.getByLabelText(/^Photo/), photo());
    await user.click(panel.getByRole("button", { name: "Add details" }));
    expect((await panel.findByRole("alert")).textContent).toContain("already on the claim");
    expect((panel.getByLabelText("Caption (optional)") as HTMLInputElement).value).toBe("Front");
  });

  it("offers no form for an eleventh photo", async () => {
    const [first] = samplePhotos().items;
    backend.photos = { items: Array.from({ length: 10 }, (_, id) => ({ ...first, id })) };
    renderApp("/claims/CLM-S-0001");
    await signIn();
    expect(await screen.findByText(/has 10 photos/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Add details" })).toBeNull();
  });
});
