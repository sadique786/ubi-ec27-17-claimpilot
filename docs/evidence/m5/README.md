# M5 evidence: the Wording chat with real answers

These pictures show the screen. They are not part of the evaluation; its result is in [ac12](../ac12/README.md).

| 1280 px | 375 px |
|---|---|
| [open](wording-chat-1280.png) | [open](wording-chat-375.png) |

Taken on 27 December 2026 in Claude's cloud workspace, in Chromium, from the production build of commit `54fc163` with the real backend, database and models (the same model IDs as in the evaluation). Each width is its own session. Neither scrolls sideways.

The questions are the three example buttons on the screen and one that the documents do not answer. Each was asked once per width, so the wording can differ slightly between the two pictures. Every source is opened. No answer was picked from several tries.

- **Windscreen and young drivers:** the answers agree with the clause below them.
- **Theft evidence:** the answer leaves out "all sets of keys", which stands in the opened clause CM-2.2. This is the weakness that the evaluation found. It also cites CM-5.1, which it does not need.
- **Breakdown recovery:** refused, because neither document covers it.

The pictures were reduced to 128 colours to keep the repository small; nothing else was changed.
