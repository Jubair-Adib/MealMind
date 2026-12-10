# ADR 0005 — DU-student verification is an admin-reviewed evidence workflow

- Status: Superseded by ADR 0023 (2026-12-10): students are verified by confirming an
  institutional email address; the evidence workflow below was removed.

## Context

The feasibility report requires "DU-student review workflow with actual verification states".
Project rules forbid labelling unverified accounts as verified students and forbid inventing a
DU email-domain requirement.

## Decisions

1. **Two independent verifications.** Email verification proves inbox ownership
   (`users.email_verified_at`). DU-student verification is a separate status on the student
   profile. Neither implies the other; any email domain may register.
2. **Evidence is checked by a person.** The student selects an evidence type and describes how
   an administrator can check it (e.g. show the DU ID card at a help desk). The admin records a
   decision note describing what was checked. No documents or ID numbers are uploaded or stored.
3. **Only admins decide**, never on their own request; moderators may view the queue. One
   pending request per student; rejected students may resubmit; pending requests can be
   withdrawn.
4. **Database-enforced invariant:** `verified` ⇔ (`du_verified_at` and
   `du_verification_request_id` set), with approved requests requiring reviewer, timestamp and
   note, and reviewer ≠ applicant.
5. **Synthetic development accounts can never be DU-verified.**

## Consequences

- Verification requires an operational process (where/when admins check evidence) outside the
  software; this must be organised before a pilot.
- Reviews will snapshot the author's DU status at submission time (`reviews.author_du_status`).
