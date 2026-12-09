# 0010 Users, roles, project-scoped tokens and the audit log

Status: accepted (2026-12-09)

**Context.** Until now anyone with an API token could do everything, and the UI kept a token in the browser's storage. A team needs people to sign in, to see without being able to change prod, to give CI a token that can run one project's jobs and nothing else, and to know who ran or changed what. The Studio (milestones 7 and 8) also needs a user to own a branch and a dev schema. Options: an external identity provider (OIDC/SAML) from the start; a reverse proxy that authenticates; or built-in accounts first, with SSO later.

**Decision.**

- **Built-in accounts.** Email and password; passwords are hashed with scrypt (standard library, memory-hard, salted). At least 12 characters. Admins add people and set a first password; nobody signs up alone. The first admin is created in the UI with a bootstrap token from `DBTUI_API_TOKENS`, which proves control of the server; this works only while there is no user.
- **Sessions are server-side.** Signing in sets an `HttpOnly`, `SameSite=Lax` cookie (HTTPS-only in prod) holding a random token; only its SHA-256 hash is stored, so a database leak gives no usable session. Sessions end on sign-out, after `DBTUI_SESSION_HOURS`, and everywhere at once when the user's role or password changes or they are disabled. Writes made with a cookie must also send `X-Requested-With: dbtui`, which a cross-site form cannot send (CSRF). The UI no longer stores tokens.
- **Three roles**, checked in one table (`app/users/policy.py`) from the route and method: **viewer** reads everything (secrets are never returned anyway); **developer** also runs, cancels and edits jobs; **admin** also manages connections, projects, environments, users and reads the audit log. A write route is admin-only unless listed, so a new endpoint is closed by default; a test checks the table against the app's routes.
- **API tokens belong to a user** and act with the lower of their own role and their owner's, so demoting or disabling a person also limits or stops their tokens. A token can be **limited to one project**: it may then use only the routes that read or run that project's jobs, runs and lineage, and anything of another project answers 404. Tokens made before users existed keep admin rights without an owner, as do bootstrap tokens.
- **The audit log** records every successful change through the API (a middleware names it `<resource>.<verb>` from the route, with the id of what was created or changed), plus sign-ins, failed sign-ins and the first setup. Refused requests are not recorded. Runs also store who started them (`created_by`).
- **Failed sign-ins are throttled** in memory: 10 per email and per client address per 15 minutes. Behind Caddy the client address comes from `X-Forwarded-For`, which the API trusts because it has no port of its own.

**Consequences.**

- One more thing to back up and to administer (users). Losing the last admin's password needs a database update or a bootstrap token with `PATCH /users`; the API refuses to demote or disable the last active admin.
- The throttle is per process; with several API processes the limit multiplies. Fine for one VM.
- No SSO yet, no per-project roles for people (only for tokens), no password reset by email (no mail sending). OIDC sign-in can be added beside passwords later: sessions, roles and the audit log do not depend on how someone signed in.
- The audit log grows without bound; retention is a hardening task.
