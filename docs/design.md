# Rollcall | product and design baseline

## Product contract
Universities provision memberships, offerings, teachers and rosters independently. A teacher starts a timed challenge from a scheduled class. Students scan once. Only the server can accept presence. Staff resolve uncertainty with recorded reasons, including an accessible manual route. Students can contest outcomes. Counts must reconcile to the eligible roster. No background tracking, biometrics, payment gateway or automatic disciplinary action. Paid rollout remains disabled. This document describes the target. See progress.md for actual coverage.

## Architecture
One Next.js TypeScript application shares responsive components across public, student, faculty, admin and console hosts. Route by host at ingress and use paths locally. Route web and Flutter API requests through the same Node server to a FastAPI modular monolith. The server signs internal batches, including arrival times, and keeps unacknowledged work bounded. Use same-origin host-only cookies on web, short access and rotating refresh credentials in OS storage on mobile. Separate platform and institution privileges. Resolve membership server-side on every request. Staff without an authorized scope get no academic access. Require MFA for administrative access. Explicit support grants must expire and be audited.

PostgreSQL is authoritative. Use transactional writes and row locks at close, unique constraints for races and SSE or bounded polling for roster reconciliation. Cache authorized counts briefly and share traffic quotas in Redis. Use PostgreSQL for encrypted queued scans and transactional worker recovery. Limit connections as worker counts grow. Use transactional outbox for notification delivery and retries. Keep keys and backups outside application data. Separate dev, staging and production databases, domains, keys and provider accounts. Docker for portable hosting, managed Postgres optional. SMS, push enrollment, store memberships, monitoring, managed databases, KMS and egress require cost review before purchase.

## Relational design
UUID primary keys and composite tenant foreign keys on scoped resources. Natural identifiers unique within institution. RLS keyed by transaction-local institution plus role and ownership checks in the service. Snapshot enrollment and policy at start. Preserve history when membership is disabled. Index lookup and reporting paths by institution, offering and date.

```mermaid
erDiagram
  Institution ||--o{ Membership : authorizes
  Membership ||--o{ Login : authenticates
  Membership ||--o{ Device : registers
  Institution ||--|| Policy : configures
  Institution ||--o{ Campus : operates
  Campus ||--o{ Department : contains
  Department ||--o{ Programme : offers
  Programme ||--o{ Section : groups
  Section ||--o{ Offering : studies
  Offering ||--o{ Enrollment : admits
  Membership ||--o{ Enrollment : joins
  Offering ||--o{ Meeting : schedules
  Meeting ||--o{ Checkpoint : challenges
  Checkpoint ||--o{ Record : snapshots
  Record ||--o| AttendanceInbox : reserves
  Institution ||--o| QueueDepth : schedules
  Record ||--o{ Submission : evaluates
  Record ||--o{ Correction : disputes
  Submission ||--o{ Alert : raises
  Institution ||--o{ Audit : preserves
  Institution ||--o{ Subscription : licenses
  Subscription ||--o{ Invoice : bills
  Invoice ||--o{ Payment : settles
```

Target extensions include a global principal with multiple scoped role grants, identifier aliases, OTP digests, login events and revocations. Offerings join subject, specialization, semester, academic year, batch, instructor allocation and timetable slots with classroom coordinates, timezone and holiday overrides. Unique record per checkpoint and student, submission UUID per device attempt, immutable revisions with actor, time, reason and before/after. Separate encrypted raw evidence with short expiry from derived outcomes. Plans carry rates, basis, entitlements and trial dates. Usage, incidents and support tickets contain minimized metadata. Platform reports use aggregate views only.

## Threat model and verification protocol
- Malicious clients can forge tenant IDs, roles, clocks, GPS and integrity claims. Check live membership, assignment and frozen eligibility. Parameterize SQL. Limit bodies, attempts and session age. Use HttpOnly Secure cookies, origin validation, output encoding and CSP. Test direct requests across tenants. Keep signing, evidence and audit keys separate.
- A forwarded projection is replayable. Sign institution, checkpoint, nonce, key ID, issuance and expiry with Ed25519. Check signature and server window with bounded grace. Multiple students share one challenge. Bind submissions to installation keys and account. Compare fresh accuracy-bounded fixes by great-circle distance. Poor evidence requires review. GPS alone cannot establish presence. Native attestation and authenticated beacon receipts are additional signals.
- Generate non-exportable device keys where available. Flag reused public keys within a tenant. Reinstallation can evade detection. Require independent confirmation for new keys. Encrypt offline queue, bind exact payload bytes to signature, retry identical UUID on reconnect and relaunch. Reject altered evidence. Expired signed challenges within sync deadline require review. A stronger future BLE protocol exchanges a single-use nonce and student key digest with a faculty device signing checkpoint, challenge digest, nonce, device digest and trusted time anchor. Relay attacks remain possible. Fully disconnected faculty need expiring server grants limited to roster, course, instructor key and monotonic counter range. Reconcile conflicts in quarantine. Keep disabled until independent review and field tests.
- Malicious insiders can alter records or export PII. Require reasoned decisions, immutable audit trail with external signed checkpoints and narrow export grants. Compromised database owners can truncate local history. Encrypt backups and rehearse restores. Proposed retention is 30 days for precise evidence, subject to local law, appeals and holds. Agree academic retention, data rights, residency and breach notification with each institution before launch.

## Delivery gates
1. Foundation, scoped authentication, onboarding, migration and isolation tests.
2. Timetable to QR to live roster, history and reports. Exercise duplicates, concurrency, closure and expiry.
3. Device, proximity, explainable review and audit tests. Validate native integrity separately.
4. Encrypted offline queue, reconnection tests and supervised classroom pilot before BLE or offline issuance.
5. Administration, subscriptions, public site and requests. Validate permissions and exports.
6. Independent OWASP web/API/MASVS assessment, accessibility and device matrix, disaster recovery, staging load and pilot sign-off. Proposed targets are 1,000 concurrent scans over five seconds, p95 below 750 ms, zero duplicate records, monthly availability 99.9%, RPO 15 minutes and RTO four hours. No production changes without approval.
