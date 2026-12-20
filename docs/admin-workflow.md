# Admin-managed attendance pilot

The teaching and student web views focus on Today and History. Faculty initiate the location check in class. The authenticated university administrator controls class setup, student membership, attendance policy, manual decisions, reopening and finalization. Existing courses default to Lecture. Existing meetings keep their original settings and roster. Enrollment changes are audited and only affect future sessions.

## Rollout

Back up the database and apply database/004.sql and database/005.sql as migration owner before deploying the API. No paid dependencies are required. Verify the five-second default, enrollment, cross-university restrictions, duplicate starts, signed offline retry and administrator review in an isolated environment. Monitor the review queue and provide a manual alternative for students without devices. Do not use this pilot for paid attendance.

## Verification boundary

This branch was reconstructed from the hosted main branch following a workspace interruption. The local prototype and this branch differ. Historical capacity measurements refer to specific builds and machines. Repeat the dedicated load harness and device checks before any rollout. The Vercel runtime does not run the dedicated Node batching server.
