# Attendance completion and semester history

Plan and release gates for the evaluation branch

1. Freeze the active roster size and optional headcount at session creation. The smaller of these numbers is the target. Blank means all enrolled active students. An existing live session keeps its original values.
2. Update accepted totals per meeting in the same database transaction as status changes. Lock meetings in UUID order before updating records. Close at or above the target, remove the QR and audit the transition. Do not delete valid in-flight receipts. The final count can exceed a low estimate. Closing leaves review, offline sync and finalization separate. An administrator may reopen with a reason for the remaining roster.
3. Define semesters by institution, inclusive dates and a time zone. Resolve student identity from the active session. Show personal history for the whole selected term, with percentages based only on finalized records.
4. Test mixed outcomes, simultaneous receipts, retried starts, tenant boundaries, manual decisions, semester filters and browser controls before rollout. No change to QR lifetime, subscription services or production settings.

A mistaken headcount may close the window early. A headcount is never evidence of an individual student's attendance. Never accept a tally or user identity supplied by the browser. Back up first, stop writers and apply database/005.sql after 004 before upgrading the API and drain workers together. Never roll back to an older worker while using these counters.
