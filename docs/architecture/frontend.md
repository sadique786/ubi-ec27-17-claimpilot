# Frontend design (M1.5)

React 19 + Vite + TypeScript, beginner level (ADR-002). The browser app is a thin client: it shows data and collects input, and **makes no security decisions**. The backend decides who may see or do what (401/403); hiding a page or a button in the UI is only convenience.

## Screens in M1

| Route | Screen | Access |
|---|---|---|
| `/login` | Sign-in form | Public; a signed-in user is sent to `/claims` |
| `/claims` | Claims queue: table, status and loss-type filters, paging | Signed in (`RequireAuth`); the API enforces it again |
| anything else | Redirect to `/claims` | |

Claim detail, approvals and charts arrive in M4 and M6.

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
    FE->>API: GET /claims?page&size&status&loss_type (Bearer token)
    API-->>FE: ClaimPage (money as decimal strings)
    Note over FE,API: any 401 → token dropped → login page with a notice
```

## Files

| File | Responsibility |
|---|---|
| `src/api/types.ts` | Hand-written copies of the Pydantic response models; status and loss type as string-literal unions |
| `src/api/client.ts` | The only code that calls `fetch`: adds the token, turns the backend error shape into `ApiError`, endpoint functions |
| `src/auth/AuthContext.tsx` | Signed-in session (token + user) in memory; `login`, `logout`, `useAuth()` |
| `src/auth/RequireAuth.tsx` | Sends signed-out visitors to `/login` |
| `src/pages/LoginPage.tsx`, `src/pages/ClaimsQueuePage.tsx` | The two screens |
| `src/format.ts` | Display helpers (labels, UTC date-times); never change values |

## Design choices

- **Token in memory, not localStorage.** Script injected into the page (XSS) cannot read it from storage, and it disappears when the tab closes. The cost: a page reload signs the user out. Tokens last 30 minutes, so this is acceptable for an internal claims tool.
- **Same-origin API calls.** The app calls `/api/v1`; the Vite dev server (and nginx in Docker, M1.6) forwards `/api` to the backend, so no CORS is needed. `VITE_API_BASE_URL` can point the bundle at another origin; it is build-time and public, never a secret.
- **Money stays a string** (`"4137.50"`), exactly as the API sends it; JavaScript numbers are binary floats.
- **Filters and page live in the URL** (`/claims?status=NEW&page=2`), so Back and Forward work. Values read from the URL are checked against the union lists before use.
- **One error shape.** Every failed request becomes an `ApiError` with the server's safe message; network failures and non-JSON error pages get a fixed generic message.
- No state, data-fetching or UI libraries (ADR-002): `useState`, `useEffect`, one context and plain CSS.

## Tests

`npm test` (Vitest + React Testing Library, jsdom). `src/test/fakeBackend.ts` replaces `fetch` with a fake that answers like the FastAPI app and records every request, so tests check both what the user sees and what was sent.
