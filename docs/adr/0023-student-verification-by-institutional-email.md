# ADR 0023 — Student verification by institutional email

- Status: accepted (2026-12-10). Supersedes ADR 0005 (admin-reviewed evidence workflow).
- Context: students had to describe evidence (DU ID card, registration card, admission
  letter) for an administrator to check; Jubair's branch added uploading an ID-card image or
  PDF. The owners decided that MealMind must not ask for ID cards or any identity document:
  a valid student email address is the only verification method.

## Decision

1. **Verified = a confirmed address at an accepted student domain.** A student account is
   `verified` when it has confirmed ownership of its email address (the existing single-use,
   hashed, 24-hour, address-bound token) and that address is at one of its institution's
   student email domains. No request, document or administrator approval is involved; the
   status is set automatically when the email is confirmed.
2. **Configurable per institution.** `institutions.student_email_domains` holds lowercase
   domains; an address qualifies when its domain is a listed domain or a subdomain of one.
   University of Dhaka: `du.ac.bd` (so `cse.du.ac.bd` and other department addresses qualify;
   `evildu.ac.bd` and `du.ac.bd.example.com` do not). `institutions.verification_policy` is
   `institutional_email`. A future institution adds its own domains; no `.edu`/`.ac` pattern is
   assumed. Changing the list is a data change (migration or SQL by an administrator).
3. **Honest meaning.** It shows that the address belongs to the institution, not that the
   person is currently enrolled (staff and alumni may also hold such addresses). The UI badge
   reads "Verified DU email".
4. **Server-only, address-bound.** `identity/student_email.py` is the only writer. Clients
   cannot set the status (profile and admin schemas reject unknown fields). The address that
   granted it is stored in `student_profiles.du_verified_email`; if the account's email ever
   differs, the status is treated as unverified everywhere and `refresh_student_status`
   withdraws it (MealMind has no email-change feature today; one must call it). Synthetic
   accounts are never verified (also enforced on reviews by a CHECK).
5. **Registration stays open.** Any valid email can register and use MealMind (and review once
   the email is confirmed); only accepted-domain addresses get the student badge and its count
   in rating summaries. The register and account pages say which domains qualify.
6. **Removed:** the request/withdraw/approve/reject API (`/verification/du*`,
   `/admin/verification-requests*`), the ID-proof upload and download (Jubair's branch), the
   student request form, the admin review queue page, its navigation entries and overview
   tile, and the `pending`/`rejected` statuses.
7. **Backward-compatible data.** Migration 0021 recalculates every profile with the new rule and
   recalculates review badges the same way. It keeps `student_verification_requests` (with the
   0020 ID-proof columns) and `student_profiles.du_verification_request_id` as unused legacy
   data; nothing is deleted. Dropping them, and deleting any ID-proof files stored under
   `.data/verification_proofs/` on machines that ran Jubair's branch, needs a separate,
   explicitly approved step.

## Consequences

- Existing accounts keep working; accounts that were document-verified with a non-DU address
  become unverified (they can still sign in, review and use every feature).
- No identity documents are collected, stored or reviewed, which removes a privacy risk and an
  admin workload.
- Email deliverability now matters for verification: production needs `EMAIL_BACKEND=smtp`
  (docs/AUTHENTICATION.md). Resends stay rate-limited (`EMAIL_VERIFICATION_REQUESTS_PER_USER`).
