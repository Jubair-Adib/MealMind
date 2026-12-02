# ADR 0004 — Database-backed opaque sessions, signed double-submit CSRF, Argon2id

- Status: Accepted (Phase 2, 2026-12-01). Implements the locked auth decision in `CLAUDE.md`.
  Details: `docs/AUTHENTICATION.md`.

## Decisions

1. **Opaque random session tokens** in an HttpOnly cookie; only SHA-256 hashes in
   `user_sessions`. Chosen over JWTs: immediate server-side revocation, no token in JS.
2. **Idle (2 d, sliding) + absolute (14 d) expiry**, rotation on login and password change,
   revocation on logout/logout-all/password change/role change/suspension.
3. **Cookies:** session `SameSite=Lax` (so emailed links keep users signed in); CSRF
   `SameSite=Strict`, readable. `Secure` + `__Host-` prefix automatically outside
   development/test; settings validation forbids insecure production configs.
4. **CSRF:** Fetch-Metadata/Origin rejection + HMAC-signed double-submit token bound to the
   session (hash stored per session). Defends against cookie tossing and cross-site requests
   even though the app is same-origin.
5. **Argon2id** (`argon2-cffi` 25.1.0, RFC 9106 low-memory: 64 MiB, t=3, p=4) with rehash on
   login; a cheap Argon2id profile only for tests.
6. **Rate limiting in PostgreSQL** (fixed windows, HMAC-keyed) instead of a new service
   (e.g. Redis), consistent with "no additional services".
7. **Same-origin proxy** (`/api/v1` rewrite) remains the only browser path to the API; the
   Next.js `proxy.ts` performs optimistic redirects only.

## Dependency

`argon2-cffi==25.1.0` (+ `argon2-cffi-bindings` 26.2.0, `cffi` 2.1.1, `pycparser` 3.12) —
the hashing library implied by the locked "Argon2" decision. All ≥ 7 days old, PyPI Trusted
Publishing provenance from `hynek/argon2-cffi*`, wheels only, `uv audit` clean.

## Consequences

- Every authenticated request costs one indexed session lookup (and at most one write per
  5 minutes for sliding expiry).
- No password reset until a real email provider exists.
