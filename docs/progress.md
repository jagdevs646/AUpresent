# Pilot status and release gates

**Evaluation only.** Each phase below is partial. No phase has passed commercial acceptance. The GitHub, Vercel and Neon pilot uses fictional accounts. No payment processing or live messaging is configured. The local performance/durable-intake branch includes the queue upgrade.

| Phase | Implemented and files | Database and verification | Gaps and next steps |
|---|---|---|---|
| 1 Foundation | docs/design.md, backend/core.py, main.py, seed.py, setup.sh. Tenant-bound sessions, Argon2id, privileged TOTP, four roles and institution onboarding | database/001.sql provisions institutions, membership, logins, offerings, enrollment, RLS and restricted grants. Tested repeated IDs across tenants, scoped access, MFA, escalation denial, enrollment and suspension | Add principal aliases, multiple granular roles, program and calendar hierarchy, secure self-service reset, OTP delivery, session rotation, account-specific throttling and production onboarding. Remove sample access before any non-demo use |
| 2 Attendance | web/app/dashboard.tsx, live.tsx, page.tsx and backend/main.py. Admin-controlled weekly timetable and one-click attendance (migration 006), presentation, lifecycle, paginated roster and aggregate projection polling, search, reports and corrections | Meetings, roster snapshots, corrections and submissions. Tested genuine tokens, expiry, tampering, retries, student visibility and closure | Add checkpoints, normalized calendars, richer reporting and explicit accommodations. Current percentages use attended over the roster and include excused records in the denominator. Reports cover the latest 300 sessions. Polling can briefly blank the QR between slots |
| 3 Verification | backend/verification.py, check_audit.py and web/app/client.ts. Ed25519 codes, signed registration, GPS uncertainty, shared keys, review, chained audit | Devices, events and encrypted evidence. Tested inaccurate and remote fixes, shared installation flag and reasoned manual changes. Audit chain read back locally | Need independently anchored logs, native attestation, hardware-backed keys, classroom coordinates, device step-up, graded alerts, shared-device exceptions, overlap detection, reminders and push notifications. An untrusted key generates review. Disabling trust is not key revocation |
| 4 Offline | web/app/client.ts and mobile/lib. AES-GCM in IndexedDB or SQLite payloads, signing and retry on reentry and foreground intervals | Offline flag on submissions and UUID deduplication. Simulated browser camera, network interruption, automatic replay and live pending status passed. Flutter vault unit test and Dart-to-Python signature check passed | Browser requires an already loaded registered session to scan offline. Local OS/browser data clearance can destroy the queue. Flutter needs field validation. No background scheduler, BLE receipts or offline faculty issuance. Those protocols remain design-only |
| 5 Administration | web/app/admin.tsx, exchange.tsx, backend/exchange.py. Trial onboarding, suspension, weekly class allocation, credentials, CSV/XLSX validation, CSV/XLSX/PDF exports, public information and demo intake | Institution plan field, leads and audit entries. Tested spreadsheet import, duplicate detection and scoped file generation | No invoicing, pricing engine, full subscription lifecycle, branding, multi-campus hierarchy, support workflow, revenue or operations monitoring. Public copy is for demo use. Complete legal review and accessibility testing. Verify PDF glyphs for local languages |
| 6 Readiness | tests/, web/*test.mjs, web/smoke.mjs, mobile/test, ops/restore-drill.sh, .github/workflows/checks.yml | Local builds, test suites and temporary encrypted restore passed. CI definition is unrun remotely | Blocked for commercial use pending full device/browser matrix, sustained load, independent security review, privacy agreements, production secrets, retained backups, monitoring, disaster exercise, pilot and explicit infrastructure approval |

## Reproduction and observed results

Run from the repository root after setup. Test scripts recreate only rollcall_test and rollcall_camera in the local rollcall-db container. Do not use these names for persistent data.

| Command | Local result |
|---|---|
| bash test.sh | Seven tests passed across two pytest runs. Scenarios include 12 concurrent requests for one scan, cross-tenant receipt denial, saturation and worker rollback |
| npm run build --prefix web | Next.js optimized build and TypeScript check passed |
| node web/smoke.mjs | Chromium 1440 and 390 pixel widths, attendance form, student and administrator navigation passed with the local server running |
| bash scan-test.sh | Isolated virtual camera scan of actual rendered QR, offline pending state, injected 503, identical retry, receipt and faculty roster update passed with the local server running |
| bash ops/restore-drill.sh | Restored ordered attendance record checksum matched |
| flutter analyze and flutter test in mobile | No analysis issues and one encrypted evidence test passed |
| dart run tool/sign.dart in mobile | Generated test signature validated by backend.verification.proof in Python |

## Attendance queue upgrade

- **Completed locally** — database/002.sql, backend/intake.py, drain.py, traffic.py and web/server.cjs add a bounded encrypted PostgreSQL queue, batched writes, trusted arrival times, two workers, aggregate counters and distributed quotas. Browser and Flutter clients preserve pending evidence. tests/load and tests/test_recovery.py exercise the overload and recovery paths.
- **Verified locally** — The [original failure](load-test/report.md) was followed by [three successful 10,000-student tests](load-test/after.md). Each finished with one committed mark per student and all 10,000 receipt checks succeeded. A small forced-overload test returned 503 beyond the configured capacity. A Redis outage test passed with 100 students.
- **Pending** — Verify the latency, availability and recovery targets in design.md, address campus login throttling, monitor queue age, and conduct multi-host, sustained, mixed-client and real classroom trials. Android and iOS binaries have not been built or tested. Cloud hosting, DNS, managed database, provider and app-store accounts remain unconfigured. No paid services were enabled.
