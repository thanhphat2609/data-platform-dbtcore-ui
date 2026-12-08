# 0002 Stack

Status: accepted (2026-12-08)

**Decision.**

| Layer | Choice | Note |
|---|---|---|
| Backend | Python, FastAPI | dbt is Python; artifacts (`manifest.json`, `run_results.json`) are easy to parse |
| Frontend | React + TypeScript + **Vite** | Next.js was the first idea; see below |
| Database | PostgreSQL | SQLite acceptable for throwaway local runs |
| Scheduling | APScheduler with Postgres-backed state | No Redis or Celery for a small team |
| Live logs | Server-Sent Events | One-way, simple, proxies well |
| Git | GitHub App | Webhooks for PR/merge runs |
| Reverse proxy | Caddy | Automatic HTTPS |

**Why Vite over Next.js.** This is a logged-in single-page app with a separate API. Next.js server rendering and routing add moving parts we would not use. We can move to Next.js later if a public marketing or docs surface needs it.

**Consequences.** Smaller frontend build and simpler deploy (static files behind Caddy). Revisit if we need server-side rendering.
