# ADR 0018 — Live crowd and waiting time

- Status: accepted (2026-12-05)
- Scope: "Feature 07 — Live Crowd & Waiting Time". This is a new team request (2026-12-05). It is
  not one of the report's MVP items, and Phase 2 does not list it either. It is built on
  request and does not change the MVP or Phase 2 scope.
- Context: before going to eat, students want to see which place is less crowded. The display
  is Low / Moderate / Busy with an estimated waiting time. Canteen staff can update the status,
  or it can be estimated from recent student reports. Old reports must not be shown as live.

## Decision

1. **Data** (migration `0016`). Table `crowd_reports` holds one row per report:
   - place, account, institution
   - `source` (`staff` / `student`), `level` (`low` / `moderate` / `busy`)
   - `wait_band` (`under_5`, `5_to_10`, `10_to_20`, `over_20` minutes), `reported_at` (UTC)

   Composite keys keep the account and the place in one institution. Provenance follows the
   reporting account, as for meal plans.
2. **Live window: 30 minutes** (`modules/crowd/status.py`, unit-tested).
   - **Staff first.** A live report from the place's canteen manager, or from a MealMind admin
     of the same institution, sets the status on its own, with high confidence.
   - **Otherwise students.** Each student's latest live report counts once. The level and the
     wait are the median of those reports; ties go to the busier or longer side, so the
     estimate is cautious. Confidence depends on the number of students: 1 is low, 2–3 is
     medium, 4 or more is high.
   - **Older reports are never shown as the current status.** The page only says when the
     last report was, labelled "not live".
3. **Waiting time is a band, reported by people.** It is never calculated or invented. The UI
   calls it "Est. wait".
4. **Anti-spam and trust.**
   - Reporting requires sign-in, CSRF and an active account.
   - A student can report a place once every 10 minutes (429 with the time remaining), and an
     account can send at most 20 reports per hour across all places.
   - Synthetic accounts cannot report on real places (403).
   - Staff updates are audit-logged (`crowd.staff_update`).
   - Real reports on demo places block `make demo-reset`; the reset removes demo reports.
5. **API.**
   - `GET /crowd` (public): live places, quietest first, and places that are "not live"
     (reported in the last 12 hours, but nothing in the live window).
   - `GET /places/{slug}/crowd`: the status, plus `you` with `can_report`, `source` and
     `next_report_at`.
   - `POST /places/{slug}/crowd-reports`.
   - All three send `no-store`, because the data changes by the minute.
6. **No seeded live data.** Seeds and the demo dataset add no crowd reports. Any seeded "live"
   status would be fabricated and would go stale within 30 minutes. With no reports, the page
   shows an empty state that asks people to report.
7. **UI.**
   - `/crowd` ("Campus crowd monitor") refreshes every minute while visible.
   - A "Crowd right now" section on each place page has the report form.
   - The level is shown with a three-step bar, a label and an icon: leaf for Low, teal for
     Moderate, ink for Busy. Red is never used, because a busy canteen is not an error.

## Consequences

- The status is only as good as recent reports. Quiet hours will often show nothing live, and
  the UI says so honestly.
- The thresholds are engineering assumptions, not survey results: 30 minutes, the 10-minute
  cooldown, the median and the confidence steps. They are constants in `status.py` and can be
  tuned with real use.
