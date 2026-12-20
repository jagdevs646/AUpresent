# Rollcall

Development pilot for university attendance. Fictional data only. No commercial or production use. See [phase tracker](docs/progress.md), [target design, ERD and threats](docs/design.md) and [operator notes](docs/operations.md).

## Attendance at peak demand

The [local burst report](docs/load-test/after.md) covers three successful 10,000-student runs, queue overflow and recovery. See [reproduction steps](tests/load/README.md) and [capacity settings](docs/operations.md). A scan marked Processing has been saved and still awaits a decision.

See [Vercel and Neon deployment](docs/hosted.md) for the hosted evaluation runtime.

## Run locally

Requires Docker, Bash, OpenSSL, Python 3.12, Node 24 and npm. From this checkout run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci --prefix web
bash setup.sh
npm run build --prefix web
bash run.sh
```

The installer creates local PostgreSQL 17 and Redis containers named rollcall-db and rollcall-cache, stores random secrets in a private .env, applies the local migrations and seeds two fictional universities plus a management account. It expects an unused container name and empty environment on first run. Rerunning with the same .env reuses data. Never point setup or the test scripts at a shared environment. The web server listens on port 3000 and batches submissions and receipt lookups before forwarding to two API workers on loopback port 8100. Keep access private. Use localhost or HTTPS for camera and cryptographic APIs.

## Guided demo

- **Faculty** — On Today, tap Start attendance under Teaching now. Enter the optional headcount first if needed. View session returns to a live or paused register. Between periods the next scheduled class is shown. Location is requested once. The session closes automatically when confirmed attendance reaches the headcount or the full active roster. Pending scans and unresolved alerts never count. The QR screen loads totals only. View roster reveals names and statuses. Pause, resume or close the session.
- **Student** — Use a separate browser profile. Tap Scan QR code on Today. Register online before scanning offline. Reconnect with the same account and browser to synchronize. History shows recent classes and administrator-defined semesters, including older sessions. Select a record for a correction request. The profile menu has device information and subject reports.
- **University administrator** — Create accounts in People. Assign faculty, class types, rooms and [weekly teaching periods](docs/admin-workflow.md) in Academics. Add a named semester with dates and the local time zone for student history. Enroll or remove up to 500 IDs at once for future meetings. Set recording duration in Policy. Use Review queue for exceptions and Sessions to extend, reopen or finalize. Verify identity before trusting replacement devices. Apply database/004.sql, database/005.sql and database/006.sql before upgrading an existing API.
- **Platform administrator** — Switch to Platform admin to add a trial institution, suspend access or view demo requests. Capture the one-time authenticator setup secret privately. Use /login with institution code, identifier, password and current authenticator code. The sample role switch bypasses MFA for allowlisted fictional accounts only. Everyone with access to this demo can use the switch. Avoid real contact details, passwords and student records.
- **Public** — Open /welcome for product information and the demo form. Requests go to the local console. No message is sent externally.

Flutter setup and verification are in [mobile/README.md](mobile/README.md). Browser test scripts use Chromium at /usr/bin/chromium or CHROME. The faculty sample portrait comes from Unsplash image 1580489944761-15a19d654956. The campus illustration is an original SVG.
