# ADR-002: Application stack

- **Status:** Accepted
- **Date:** 2026-12-05
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1; TypeScript decided 5 Dec, closes O6)

## Context

The assignment fixes React (Vite) or Angular for the SPA, FastAPI with Pydantic and JWT OAuth2 password flow for the backend, and PostgreSQL. The rest must be chosen and justified. The developer knows React and JavaScript, is learning TypeScript, and the data volume is small (5,000 policies, 10,000 claims).

## Decision

**Frontend:** React 18 + Vite + TypeScript at beginner level: `strict` mode, plain `interface`/`type` declarations, string-literal unions for statuses, routes and actions, and hand-written API types in `src/api/types.ts` mirroring the Pydantic models. Plain components, small custom hooks, one typed fetch helper, React Router, hand-drawn SVG charts. Auth token kept in memory.

**Backend:** FastAPI + Pydantic v2 + **synchronous** SQLAlchemy 2 + Alembic + psycopg 3; PyJWT + bcrypt for auth; pydantic-settings for configuration.

**Python tooling:** one uv project (`pyproject.toml` + `uv.lock`) with `core`, `pipelines`, `ai` and `backend` as import packages; ruff for lint and format; pytest + pytest-cov; import-linter for package boundaries. **Frontend tooling:** ESLint, Vitest + React Testing Library.

## Alternatives rejected

- Angular: steeper learning curve, no benefit for four screens.
- TanStack Query, Redux, a UI component framework, Recharts: each solves a problem ClaimPilot does not have at this size.
- Async SQLAlchemy or raw asyncpg: harder to learn and debug; the volume does not need it.
- Keycloak or another identity provider: the assignment asks for JWT with two roles.
- A uv workspace with four member packages: four pyproject files and harder Docker builds for the same boundaries import-linter already enforces.

## Consequences

- Synchronous DB access is slightly less scalable, which is irrelevant at this volume.
- Charts are hand-drawn SVG; the assignment names chart libraries only as examples (blueprint final consistency review, 6.1).
- Runtime dependencies are added by the milestone module that first needs them, so every dependency has a recorded reason.

## Amendment 1 (2026-12-05, M1.5)

Approved by Sadique Ul Hussain on the M1.5 design card.

- **React 19 instead of React 18.** React 19 is the current supported line, and the current React Router (8.x) requires it. Staying on React 18 would have meant starting a new project on the older React Router 7 line. Nothing else in this ADR changes.
- **TypeScript 6.0, not 7.** TypeScript 7 is released, but typescript-eslint (8.74) supports TypeScript only below 6.1.
- Exact versions are pinned in `frontend/package.json` and locked in `frontend/package-lock.json` (npm). React Router 8 needs Node.js 22.22 or newer.
