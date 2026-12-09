# Authentication, Sessions and Authorization

Implemented in Phase 2 (`services/api/src/mealmind_api/modules/identity`, `verification`,
`organization`; frontend `apps/web/src/components/auth`, `services/auth.ts`). Decisions: ADR 0004
and ADR 0005.

## Overview

```text
Browser ──same-origin──► Next.js (/api/v1/* rewrite) ──► FastAPI ──► PostgreSQL
   │  cookies: mm_session (HttpOnly) + mm_csrf (readable)        user_sessions (hashes only)
   └─ X-CSRF-Token header on every POST/PUT/PATCH/DELETE
```

- **FastAPI owns authentication.** No third-party auth service, no JWTs, nothing in
  `localStorage`/`sessionStorage`/IndexedDB (a unit test scans the frontend source for it).
- **Same-origin only.** The browser calls `/api/v1/*` on the web origin; Next.js forwards to
  FastAPI, so cookies are first-party and need no `SameSite=None`.

## Passwords

| Aspect | Design |
| --- | --- |
| Hash | **Argon2id** via `argon2-cffi` 25.1.0, RFC 9106 low-memory profile: `m=64 MiB, t=3, p=4` (`$argon2id$v=19$m=65536,t=3,p=4$…`). Rehashed on login if parameters change. |
| Policy | NIST SP 800-63B style: 10–128 characters, not all whitespace, not equal to the email. No composition rules. Max length bounds hashing cost. |
| Enumeration | Unknown email and wrong password return the same `401 invalid_credentials` message, and unknown accounts still spend one Argon2 verification (timing). Duplicate registration returns `409 email_taken` (documented trade-off; registration is rate-limited). |
| Tests | `password_hash_profile=test_cheap` (Argon2id, minimal cost) is allowed only in `development`/`test`; settings validation rejects it elsewhere. |

## Sessions

| Aspect | Design |
| --- | --- |
| Token | 256-bit random (`secrets.token_urlsafe(32)`), sent only in the `mm_session` cookie; **only its SHA-256 is stored** (`user_sessions.token_hash`). |
| Cookie | `HttpOnly; SameSite=Lax; Path=/; Max-Age=<absolute lifetime>`; `Secure` and the `__Host-` prefix (`__Host-mm_session`) automatically outside development/test. |
| Expiry | Idle timeout 2 days (sliding, refreshed at most every 5 min) and absolute lifetime 14 days; both enforced server-side on every request and by DB CHECKs (`idle_expires_at <= expires_at`). |
| Rotation | A new session (new token + new CSRF token) is issued on every **login** (the previous session is revoked with reason `rotated`, linked via `rotated_from_id`) and on **password change**. Prevents session fixation. |
| Revocation | `logout` (this session), `logout-all`, revoke one session from the device list, password change (all others), admin role change (`role_changed`), suspension (`account_suspended`). Revoked sessions stay for audit with `revoked_at`/`revoked_reason`. |
| Account state | Suspended/deactivated accounts cannot log in and their existing sessions stop working immediately. |

## CSRF protection

All state-changing endpoints depend on `csrf_protect` (`modules/identity/deps.py`):

1. **Fetch metadata / Origin:** `Sec-Fetch-Site: cross-site` → rejected; an `Origin` header not
   in `CORS_ORIGINS` → rejected.
2. **Signed double-submit:** the `X-CSRF-Token` header must equal the `mm_csrf` cookie
   (constant-time) and carry a valid HMAC-SHA256 signature (`<nonce>.<hmac(nonce)>`, key =
   `AUTH_SECRET_KEY`). Planted/forged cookies fail the signature check.
3. **Session binding:** when signed in, the token's SHA-256 must equal
   `user_sessions.csrf_token_hash`; pre-login or other-session tokens are refused.

`mm_csrf` is readable by same-origin JavaScript, `SameSite=Strict`, and rotated with the
session. `GET /api/v1/auth/csrf` issues an anonymous token or rotates the session-bound one. The
frontend API client sends the header automatically and retries once after refreshing on
`csrf_failed`. Safe methods (`GET/HEAD/OPTIONS`) never change state.

## Rate limiting

PostgreSQL-backed fixed windows (`auth_rate_limits`, shared by all API workers). Keys are
HMAC digests — no raw IPs or emails are stored. Defaults (per 15 min, configurable):

| Scope | Limit |
| --- | --- |
| Login per account (email) | 10 |
| Login per client IP | 100 (generous: hall/department networks share NAT addresses) |
| Registration per IP | 20 |
| Password change per account | 10 |
| Email-verification sends per user | 5 |

Exceeding a limit returns `429 rate_limited` with `Retry-After`. Failed attempts are counted
(committed) before the credential check. The client IP is the socket peer; `X-Forwarded-For`
is honoured only from `TRUSTED_PROXY_IPS` (the local Next.js server), using the right-most hop.

## Roles (RBAC)

| Capability | student | moderator | admin |
| --- | :-: | :-: | :-: |
| Own account, sessions, profile, DU request | ✓ | ✓ | ✓ |
| View DU verification queue (`GET /admin/verification-requests`) | 403 | ✓ | ✓ |
| Approve / reject DU requests | 403 | 403 | ✓ (never own request) |
| List users, change role/status (`/admin/users`) | 403 | 403 | ✓ (never self) |

Anonymous requests to protected endpoints get `401 not_authenticated`; insufficient role gets
`403 forbidden`. Roles are enforced in FastAPI dependencies (`require_roles`); the Next.js
`proxy.ts` and `<RequireAuth>` only improve UX (redirects) and are not security boundaries.
Role/status changes revoke the target's sessions and are audit-logged with a reason.

## Account (email) verification — separate from DU-student status

- On registration (and on request) a 256-bit single-use token is created (stored hashed, 24 h
  expiry, bound to the current email address) and a link `PUBLIC_WEB_URL/verify-email?token=…`
  is sent.
- **Delivery architecture:** `modules/identity/email.py`. `EMAIL_BACKEND=dev_outbox` writes each
  message as a mode-600 JSON file under `.tmp/mail/` (gitignored) — development/test only, no
  real email is sent; `smtp` sends real email through any SMTP server (Python standard
  library: STARTTLS on 587 or implicit TLS on 465, certificates verified); `disabled` drops
  messages. Settings validation refuses `dev_outbox` outside development/test and an
  incomplete SMTP configuration. Recipients, bodies and credentials are never logged.
- After "Send confirmation link" the API returns `delivery` (`email`, `dev_outbox` or
  `disabled`) and the account page says where the link went. If the mail server fails, resend
  returns `503 email_unavailable`; registration still succeeds and the student can resend.
- **Gmail:** `EMAIL_BACKEND=smtp`, `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`,
  `SMTP_USERNAME` and `SMTP_FROM` = the Gmail address, `SMTP_PASSWORD` = a Google App Password
  (Google Account → Security → 2-Step Verification → App passwords), never the account
  password. Keep it only in the untracked `.env`.
- The confirm page requires a button press (link scanners cannot consume the token) and removes
  the token from the address bar; the page sets `Referrer-Policy: no-referrer`.
- Confirming an email sets `users.email_verified_at` only. **It never changes DU-student status,
  and no email domain (e.g. a DU domain) is required or treated specially.**

## DU-student verification workflow

```text
unverified ──submit──► pending ──admin approve──► verified
     ▲                    │  └──admin reject───► rejected ──submit──► pending
     └────withdraw────────┘
```

- Preconditions: complete profile (department, residency, hall if resident/attached, admission
  session); not already pending/verified; not a synthetic dev account.
- The student chooses an evidence type (DU ID card, registration card, admission letter,
  in-person, other document) and describes how an administrator can check it. **No documents
  are uploaded and no student ID numbers are stored** (data minimisation); the UI says so.
- Only an **admin** can decide, never on their own request, and must record a decision note
  describing what was checked. Moderators can view the queue.
- Database guarantees: `student_profiles.du_verification_status = 'verified'` **iff** it has
  `du_verified_at` and a `du_verification_request_id`; approved/rejected requests require a
  reviewer, timestamp and note; reviewer ≠ applicant; at most one pending request per user.
- Every submission/decision/withdrawal is audit-logged (without the evidence text).

## Audit log

`audit_logs` records `auth.register`, `auth.login` (success/failure/denied), `auth.logout`,
`auth.logout_all`, `auth.session_revoked`, `auth.password_change`, `auth.email_verification_sent`,
`auth.email_verified`, `profile.updated`, `verification.submitted|withdrawn|approved|rejected`,
and `admin.user_updated` — with actor, target, outcome and request id. Details never contain
passwords, tokens, raw IPs or evidence text (verified by `test_secret_leakage.py`).

## Configuration

| Variable | Default | Notes |
| --- | --- | --- |
| `AUTH_SECRET_KEY` | generated by `make env` | Required (≥ 32 chars) outside development/test |
| `COOKIE_SECURE` | auto | `true` outside development/test (cannot be disabled there) |
| `SESSION_IDLE_TIMEOUT_MINUTES` | 2880 | |
| `SESSION_ABSOLUTE_TIMEOUT_HOURS` | 336 | |
| `PASSWORD_MIN_LENGTH` | 10 | |
| `RATE_LIMIT_WINDOW_SECONDS`, `LOGIN_ATTEMPTS_PER_ACCOUNT`, `LOGIN_ATTEMPTS_PER_IP`, `REGISTRATIONS_PER_IP`, `EMAIL_VERIFICATION_REQUESTS_PER_USER` | see above | |
| `TRUSTED_PROXY_IPS` | `127.0.0.1,::1` | Whose `X-Forwarded-For` is trusted |
| `EMAIL_BACKEND` | `dev_outbox` | `dev_outbox` (dev/test only), `smtp` or `disabled` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TIMEOUT_SECONDS` | –, `587`, –, –, –, `15` | Required for `smtp` (username and password together, or neither) |
| `PUBLIC_WEB_URL` | `http://127.0.0.1:3000` | Used in emailed links |

## Known limitations

- No real email provider yet (dev outbox only); no password-reset flow yet (needs email delivery).
- Rate limiting is per fixed window, not adaptive; no CAPTCHA.
- No multi-factor authentication.
- `X-Forwarded-For` trust assumes the API is reachable only via the local Next.js server; a
  production deployment must set `TRUSTED_PROXY_IPS` to the real proxy addresses.
