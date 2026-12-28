import { screen, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import {
  installFakeBackend,
  NOT_FOUND,
  sampleChatAnswer,
  type FakeBackend,
} from "../test/fakeBackend";
import { renderApp, signIn } from "../test/renderApp";

let backend: FakeBackend;

beforeEach(() => {
  backend = installFakeBackend();
});

async function openChat() {
  renderApp("/chat");
  const user = await signIn();
  await screen.findByRole("heading", { name: "Wording chat" });
  return user;
}

async function ask(user: UserEvent, question: string) {
  await user.type(screen.getByLabelText("Your question"), question);
  await user.click(screen.getByRole("button", { name: "Ask" }));
}

const sent = () =>
  backend.requests
    .filter((r) => r.path === "/chat")
    .map((r) => JSON.parse(r.body ?? "null") as unknown);

const exchanges = () =>
  within(screen.getByRole("list", { name: "Questions and answers" })).queryAllByRole("listitem");

describe("wording chat", () => {
  it("shows the answer with a source that opens to the full clause", async () => {
    const user = await openChat();
    await ask(user, "  Is the windscreen covered?  ");
    expect(await screen.findByText(sampleChatAnswer().answer)).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Is the windscreen covered?" })).toBeTruthy();
    expect(sent()).toEqual([
      { question: "Is the windscreen covered?", cover_type: null, document: null },
    ]);

    const summary = screen.getByText("PW-D.4").closest("summary") as HTMLElement;
    const source = summary.parentElement as HTMLDetailsElement;
    expect(source.open).toBe(false);
    await user.click(summary);
    expect(source.open).toBe(true);
    expect(source.textContent).toContain("Motor Policy Wording, Section D");
    expect(source.textContent).toContain("<b>Not HTML</b>"); // shown as text, never run
    // The box is empty again for the next question.
    expect((screen.getByLabelText("Your question") as HTMLTextAreaElement).value).toBe("");
  });

  it("sends the filters and says which ones an answer used", async () => {
    const user = await openChat();
    await user.selectOptions(screen.getByLabelText("Cover type"), "TPO");
    await user.selectOptions(screen.getByLabelText("Document"), "claims_handling_manual");
    await ask(user, "Is it covered?");
    await screen.findByText(sampleChatAnswer().answer);
    expect(sent()).toEqual([
      { question: "Is it covered?", cover_type: "TPO", document: "claims_handling_manual" },
    ]);
    expect(screen.getByText("Searched only: Third party, Claims handling manual")).toBeTruthy();
  });

  it("says that nothing was found, without sources", async () => {
    backend.chatReplies = [NOT_FOUND];
    const user = await openChat();
    await ask(user, "What is the capital of Australia?");
    expect(await screen.findByText("Not found in the available sources.")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Sources" })).toBeNull();
  });

  it("asks an example question with one click and puts the newest answer first", async () => {
    const user = await openChat();
    await user.click(screen.getByRole("button", { name: "What excess applies to young drivers?" }));
    await screen.findByText(sampleChatAnswer().answer);
    await ask(user, "And the second one?");
    await screen.findByRole("heading", { name: "And the second one?" });
    const [first, second] = exchanges();
    expect(first.textContent).toContain("And the second one?");
    expect(second.textContent).toContain("What excess applies to young drivers?");
  });

  it("waits for one answer before the next question", async () => {
    let release = () => {};
    backend.chatGate = new Promise((resolve) => (release = resolve));
    const user = await openChat();
    await ask(user, "Is theft covered?");
    const waiting = "Searching the documents… This can take up to 3 minutes.";
    expect(await screen.findByText(waiting)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Ask" }).matches(":disabled")).toBe(true);
    release();
    await screen.findByText(sampleChatAnswer().answer);
    expect(screen.queryByText(/^Searching the documents/)).toBeNull();
    expect(screen.getByRole("button", { name: "Ask" }).matches(":disabled")).toBe(false);
    expect(sent()).toHaveLength(1);
  });

  it("shows why there is no answer, and tries the same question again", async () => {
    const slow = "The answer took longer than 180 seconds. Try again";
    backend.chatReplies = [{ status: 503, message: slow }];
    const user = await openChat();
    await ask(user, "Is theft covered?");
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(slow);
    expect(alert.textContent).toContain("Request ID");
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(sampleChatAnswer().answer)).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(exchanges()).toHaveLength(1);
    expect(sent()[1]).toEqual(sent()[0]);
  });

  it("sends nothing for an empty question", async () => {
    const user = await openChat();
    await ask(user, "   ");
    expect(sent()).toHaveLength(0);
  });

  it("returns to the login page when the session has ended", async () => {
    backend.chatReplies = [{ status: 401, message: "Not authenticated" }];
    const user = await openChat();
    await ask(user, "Is theft covered?");
    expect(await screen.findByText(/session has ended/)).toBeTruthy();
    expect(screen.getByLabelText("Username")).toBeTruthy();
  });

  it("is in the menu", async () => {
    renderApp("/claims");
    const user = await signIn();
    await user.click(await screen.findByRole("link", { name: "Wording chat" }));
    expect(await screen.findByRole("heading", { name: "Wording chat" })).toBeTruthy();
  });
});
