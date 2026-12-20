# Admin-managed attendance pilot

The teaching and student web views focus on Today and History. Faculty initiate the location check in class. The authenticated university administrator controls class setup, student membership, attendance policy, manual decisions, reopening and finalization. Existing courses default to Lecture. Existing meetings keep their original settings and roster. Enrollment changes are audited and only affect future sessions.

## Rollout

Back up the database and apply database/004.sql, database/005.sql and database/006.sql as migration owner before deploying the API. No paid dependencies are required. Verify the five-second default, enrollment, cross-university restrictions, duplicate starts, signed offline retry and administrator review in an isolated environment. Monitor the review queue and provide a manual alternative for students without devices. Do not use this pilot for paid attendance.

## Verification boundary

This branch was reconstructed from the hosted main branch following a workspace interruption. The local prototype and this branch differ. Historical capacity measurements refer to specific builds and machines. Repeat the dedicated load harness and device checks before any rollout. The Vercel runtime does not run the dedicated Node batching server.

## Publishing a timetable

1. In Academics, check University timetable clock. Set an IANA zone such as Asia/Kolkata. Migration 006 uses the most recently added semester zone or UTC. Timetable dates follow this clock. Semester history uses the time zone on each semester.
2. Create a class with its teacher, section, room and session type. Choose one or more weekdays, start time and duration. Add period supports different times on different days. Optionally restrict the schedule to a semester, including both endpoints. Manage enrollment assigns the same timetable to students.
3. Use Weekly timetable → Edit timetable to change the plan. Remove all periods and save to pause future classes. Already open sessions keep their attendance windows and rosters. Administrative edits are audited. Overlapping assignments for a teacher are rejected. Room conflicts, student scheduling conflicts, holiday exceptions and overnight periods need separate planning.
4. Faculty use Today → Start attendance. Enter headcount first only when needed. A browser or operating system may request location permission. Live or paused sessions can be viewed. A closed register can only be reopened by an administrator with a reason. Students can scan an authorized live QR including while offline under the existing evidence rules.

## Implementation and checks

Migration 006 adds a university clock, a scoped optional semester, weekly periods and a schedule revision to each offering, plus a unique (course, scheduled_for) index for scheduled meetings. Existing offerings retain their daily time until edited. The periods JSON array is one versioned plan per course. Days use ISO numbers 1–7. Legacy slot and duration mirror the first period. Old meetings have no scheduled_for and keep their history.

GET /api/home includes today. GET /api/today refreshes authorized schedules at period boundaries and within about a minute while connected. POST /api/timetable-zone and POST /api/timetable/{course} are administrator-only. POST /api/start locks the offering and rechecks server time, assignment, dates and any submitted revision and scheduled_for. A live retry returns the existing register. The attendance window still follows the institution recording policy.

Use bash test.sh for API tests. On a fresh local seed run node web/smoke.mjs, node web/timetable-test.mjs and bash scan-test.sh. The timetable test pauses and restores a fictional class and records a session. Run flutter test inside mobile. Test on real phones before rollout.
