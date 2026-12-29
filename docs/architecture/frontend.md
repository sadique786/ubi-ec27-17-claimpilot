# Frontend design

React 19 + Vite + TypeScript, beginner level (ADR-002). The browser app is a thin client: it shows data and collects input, and **makes no security decisions**. The backend decides who may see or do what (401/403); hiding a page or a button in the UI is only convenience.

## Screens

| Route | Screen | Access |
|---|---|---|
| `/login` | Sign-in form | Public; a signed-in user goes to the page they wanted, or to `/claims` |
| `/claims` | Claims queue: live counts per queue, filters, search, sorting, paging | Signed in (`RequireAuth`); the API enforces it again |
| `/claims/:claimId` | Claim detail: reported facts, policy context, rule results, agent (start, steps, proposal, a team leader's decision), workflow, repairer suggestion, photo details, history | Signed in; the API enforces it again |
| `/claims/new` | New claim form (first notice of loss) | Signed in, both roles; the API enforces it again |
| `/approvals` | Proposals that wait for a decision; each row opens the claim | In the menu for team leaders only; the API enforces it (403) |
| `/chat` | Wording chat: a question about the policy wording or the claims manual, answers with their source clauses. Also the agent's work on one claim, read-only (`?claim=CLM-000001`) | Signed in, both roles; the API enforces it again |
| `/overview` | Five key figures, live work per queue and status, newest claims, time targets, and three charts of the last pipeline run | Signed in; the API enforces it again |
| `/data-quality` | The checks of the last pipeline run; run history | Signed in; the run history only for team leaders, which the API enforces (403) |
| anything else | Redirect to `/claims` | |

The menu is one row at the top, in this order: Overview, Claims queue, New claim, Approvals, Wording chat, Data quality. A screen appears in it when it is built.

## Where state lives

Every fact has one home, so two copies can never disagree.

| Kind of state | Home | What the user notices |
|---|---|---|
| Server data (claims, counts) | PostgreSQL; a screen holds only the last answer | Opening a screen asks the API again |
| Filters, search, sort, page of the queue; page of a claim's history or of the run history | The URL | Back, Forward and bookmarks restore the view |
| Form input | The form's own inputs, read when it is submitted | Leaving the page clears it |
| Questions and answers of the wording chat | The chat screen, in memory | Leaving the page clears them |
| Session (token, user) | React context, in memory | A page reload signs the user out |

## Data flow

```mermaid
sequenceDiagram
    participant U as User
    participant FE as React app
    participant API as FastAPI (/api/v1)
    U->>FE: username + password
    FE->>API: POST /auth/token (form fields)
    API-->>FE: access_token (or one generic 401)
    FE->>API: GET /auth/me (Bearer token)
    API-->>FE: id, username, role
    Note over FE: token + user kept in React state only
    FE->>API: GET /claims?page&size&... and GET /metrics/workload (Bearer token)
    API-->>FE: ClaimPage (money as decimal strings), Workload
    Note over FE,API: any 401 → token dropped → login page with a notice
```

## Files

| File | Responsibility |
|---|---|
| `src/api/types.ts` | Hand-written copies of the API's response models, and the value lists for the filters |
| `src/api/client.ts` | The only code that calls `fetch`: adds the token, turns the backend error shape into `ApiError` (with the problem per field), builds the queue's path, saves a new claim, asks a question, starts the agent, sends a decision |
| `src/api/useApi.ts` | `useApi<ClaimPage>("/claims?page=2")`: loads a GET path, ignores outdated answers, retries, asks again every two seconds while a run works, signs out on 401. `useSubmit()`: the same for a button that sends something |
| `src/auth/AuthContext.tsx` | Signed-in session (token + user) in memory; `login`, `logout`, `useAuth()` |
| `src/auth/RequireAuth.tsx` | Sends signed-out visitors to `/login` and remembers the page they wanted |
| `src/components/Layout.tsx` | Menu, user and sign out around every signed-in screen; the Menu button on narrow screens |
| `src/components/Icon.tsx` | The outline icons, drawn in the app |
| `src/components/StatusBadge.tsx`, `RouteLabel.tsx` | A status and a route: the word with its own shape, so nothing depends on colour |
| `src/components/KeyFigures.tsx` | The five totals on the Overview screen |
| `src/components/RequestState.tsx` | The loading and error display of every data view, with Retry and the request ID |
| `src/components/Fact.tsx` | One name and value line, used by the claim detail and the new claim form |
| `src/components/Pager.tsx` | Previous and Next for any paginated answer; offers the last page when the number in the URL is too high |
| `src/components/ClauseText.tsx` | A clause with its tables and bold words, without a Markdown library |
| `src/components/AgentRunView.tsx` | One run of the agent: proposal, clauses, warnings, decision, steps. The claim page and the wording chat share it |
| `src/components/DecisionForm.tsx` | Approve, decide something else, or reject |
| `src/components/TimeTargets.tsx` | The time targets per queue on the Overview screen, now or at a chosen time |
| `src/components/RepairersPanel.tsx` | Up to three suggested repairers with the reasons, or why there are none |
| `src/components/PhotosPanel.tsx` | The details of a claim's photos and the form to add one |
| `src/components/BarChart.tsx` | A table with a bar in each row, for claims by route and by loss type |
| `src/components/MonthChart.tsx` | Stacked columns per month (SVG), with the same numbers as a table |
| `src/pages/` | One file per screen |
| `src/styles.css` | All styles. The colours are variables at the top |
| `src/format.ts` | Display helpers (labels, UTC dates, money, counts); never change values |

## Design choices

- **Token in memory, not localStorage.** Script injected into the page (XSS) cannot read it from storage, and it disappears when the tab closes. The cost: a page reload signs the user out. Tokens last 30 minutes, so this is acceptable for an internal claims tool.
- **A session ends 30 minutes after sign-in, also during work.** There is no warning, and text that was not saved is lost. Extending it on activity would let a stolen token live longer, because a single token cannot be cancelled; that is left for later.
- **Same-origin API calls.** The app calls `/api/v1`; the Vite dev server (and nginx in Docker, M1.6) forwards `/api` to the backend, so no CORS is needed. `VITE_API_BASE_URL` can point the bundle at another origin; it is build-time and public, never a secret.
- **Money is formatted from the string** (`"4137.50"` → £4,137.50). `Intl.NumberFormat` accepts a decimal string and keeps every digit; JavaScript numbers are binary floats.
- **Filters and page live in the URL** (`/claims?status=NEW&page=2`). Values read from the URL are checked against the lists in `types.ts`; unknown ones are ignored.
- **Queue and suggested route are different.** Queue is the approved decision, or the suggested route while there is none. Suggested route is always the rules' answer. The counts on the queue buttons are live, cover whole queues and ignore the other filters.
- **The path is the identity of a request.** `useApi` stores each answer with the path it belongs to, so a late answer to an old filter is never shown under a new one.
- **After a session ends, signing in returns to the same page.** After "Sign out" it does not: the next person at the computer should not see the previous person's search.
- **Claim detail keeps facts, rules and decisions apart**, as the API does. Rule results say that a team leader decides, and indicators say that they are not proof of fraud. Clause IDs are plain text; the wording chat shows a clause with its text.
- **The history loads on its own**, so a failure there does not hide the claim. Large values, such as the JSON a new claim was sent with, are folded away.
- **The queue hands its filters to the claim** in the router's location state, so "Back to the queue" restores them. A claim opened from a bookmark goes back to the plain queue.
- **Free text is never run as HTML.** React escapes it, and a test checks a description that contains tags.
- **No "overdue" mark.** The synthetic claims were reported up to 1 December 2026, so every one of them would carry it. The queue shows the due date (approved with the M4 design, 2026-12-26), and its filter "Time target" finds the overdue ones. The Overview counts them in one key figure, in the same neutral colour as the other totals.
- **Time targets can be shown at an earlier time,** because today every synthetic claim is overdue. The time in use is always on the screen and in the URL (`?as_of=2026-12-01T12:00:00Z`), and each number opens the queue with the same time, so both show the same claims.
- **A photo never leaves the browser.** The photos panel reads the chosen file only to calculate its SHA-256 checksum, and sends name, type, size, checksum and caption. The panel says so. Browsers offer the checksum only on localhost or with HTTPS; elsewhere the panel explains that.
- **Colours have one meaning each.** Green is for something that worked, amber for something that waits for a person, red only for an error, grey for everything ordinary. "Not covered" is an answer and therefore grey. Text has a contrast of at least 4.5 to 1, field borders and the focus ring 3 to 1.
- **The key figures add no request type and no calculation of their own.** They add up the answers of `/metrics/workload` and `/metrics/sla`. They always show the present, also while the time targets show a chosen time. A number that could not be loaded is a dash, never a zero. "Awaiting approval" opens the approvals for a team leader, and the filtered queue for a handler.
- **Three layouts, by CSS only.** From 1120 px the header is one row and the queue has nine columns. Below that, the Menu button replaces the menu, and the queue leaves out cover type and report date. Below 720 px each queue row becomes a card, also without these two.
- **The open menu lies over the page.** It closes after a choice, on Escape (the focus goes back to the button), and when a click or the focus goes to the page behind it.
- **The column headings do not sort.** The API offers three orders, and "Sort by" lists them; an arrow marks the column in use.
- **The new claim form checks only what the browser can check without a rule:** required fields and maximum lengths. Whether an amount, a date or a policy is acceptable is decided once, on the server. Its answer names the field, the form shows the message there and moves the focus to it. The inputs have the same names as the API's fields, so no translation table is needed.
- **Injuries and third party have no preselected answer.** A preselected "No" could hide an injury, and an injury adds points towards the complex route.
- **The policy preview only informs.** A loss outside the policy period can still be saved; the rules then report that it is not covered.
- **A possible repeat is a question, not an error.** When the server answers 409, the form shows the existing claim and asks whether this is a different incident. Only the answer "Yes" sends `confirm_duplicate: true`, and it sends exactly the claim that the question was about. Changing any field withdraws the question.
- **After a network failure the claim may or may not exist.** The form keeps the input and says so. The next save never carries an earlier confirmation, so the server can notice the repeat.
- **After saving, the claim replaces the form in the browser history,** so Back does not return to a form that is ready to be sent twice. The form is also disabled while the request runs.
- **Live counts and batch charts are kept apart.** A claim captured online is in "Work now" at once, and in the charts only after the next pipeline run. Each part says when it was measured and loads on its own, so one failure does not hide the other.
- **The charts are drawn by hand in SVG** (ADR-002). Horizontal positions are percentages, so a drawing fits any width while its text keeps its size. All numbers are also in a table, so nobody depends on colour or on a mouse. The three route colours go from light to dark and were checked for contrast with a script.
- **A month without claims stays in the chart.** The API has no row for it, so `everyMonth` fills the gap; otherwise the time axis would be wrong.
- **A failed pipeline run is shown, never hidden.** A failed warning check means "published and flagged"; a failed blocking check means that the run published nothing. Example claims are links only after a published run, because a stopped run may name claims that are not in the database.
- **A handler's browser never asks for the run history.** This is only convenience: the API refuses the request anyway.
- **The wording chat shows the source next to the answer.** Each cited clause opens to its full text, which comes from the database and not from the model, so a handler can check the answer. "Not found in the available sources." is an answer; a technical failure is an error with "Try again". A fixed line says that answers do not decide a claim.
- **One question at a time, and each stands alone.** The model needs up to 180 seconds, so "Ask" and the examples wait for the running answer. The newest answer is on top, under the question box.
- **The agent's panel stands next to the rule results,** so a team leader can compare both. Warnings come first. Every step opens to what was asked and what came back.
- **The page asks for a running agent every two seconds** and stops when the run has ended. It then loads the claim again, because the status has changed.
- **No decision is preselected.** Approving is always a choice. Which offer or route is allowed is decided by the server, and its answer names the limit.
- **Decisions are made only on the claim page,** next to the facts. The approvals list and the wording chat link to it.
- **One error shape.** Every failed request becomes an `ApiError` with the server's safe message; network failures and non-JSON error pages get a fixed generic message.
- No state, data-fetching or UI libraries (ADR-002): `useState`, `useEffect`, one context and plain CSS.

## Tests

`npm test` (Vitest + React Testing Library, jsdom). `src/test/fakeBackend.ts` replaces `fetch` with a fake that answers like the FastAPI app and records every request, so tests check both what the user sees and what was sent. For a new claim the fake gives the answers a test asks for (saved, problems per field, repeat, no connection); the rules behind the real answers are tested in Python.

`src/api/contract.test.ts` compares the value lists and the test data with [openapi.json](../api/openapi.json), so the hand-written types cannot drift from the backend unnoticed.

jsdom does not apply the stylesheet, so the layout at 375, 768 and 1280 px is checked in a real browser.
