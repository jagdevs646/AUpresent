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

The installer creates local PostgreSQL 17 and Redis containers named rollcall-db and rollcall-cache, stores random secrets in a private .env, applies both migrations and seeds two fictional universities plus a management account. It expects an unused container name and empty environment on first run. Rerunning with the same .env reuses data. Never point setup or the test scripts at a shared environment. The web server listens on port 3000 and batches submissions and receipt lookups before forwarding to two API workers on loopback port 8100. Keep access private. Use localhost or HTTPS for camera and cryptographic APIs.

## Guided demo

- **Faculty** — Go to http://localhost:3000 in Chromium. The development build signs into a sample faculty account. Choose Start on a scheduled class. Allow location for this action or continue with manual review. Project QR hides names. Leave the roster open to see updates. Pause, resume, extend, or close. Open a row to approve an exception, excuse or reject with a reason. Finalization waits for the policy deadline and unresolved flags.
- **Student** — Use another device or isolated browser profile, since tabs share cookies. Choose Demo workspace or the profile menu, then Student. Scan a projected code. If offline, leave the app open or reopen it online using the same account and browser. The browser must have registered online first. Pending verification needs an instructor. Open Sessions to request a correction and Reports for subject thresholds. Students without a device can ask faculty for a manual decision.
- **University administrator** — Switch to University admin. Create faculty and student IDs in People with passwords of at least 12 characters. Add a daily class, select the teacher, then enroll students under Academics. Policy changes apply to future sessions. Verify a student's identity independently before enabling a replacement installation in Devices. Audit log displays the latest 200 events.
- **Platform administrator** — Switch to Platform admin to add a trial institution, suspend access or view demo requests. Capture the one-time authenticator setup secret privately. Use /login with institution code, identifier, password and current authenticator code. The sample role switch bypasses MFA for allowlisted fictional accounts only. Everyone with access to this demo can use the switch. Avoid real contact details, passwords and student records.
- **Public** — Open /welcome for product information and the demo form. Requests go to the local console. No message is sent externally.

Flutter setup and verification are in [mobile/README.md](mobile/README.md). Browser test scripts use Chromium at /usr/bin/chromium or CHROME. The faculty sample portrait comes from Unsplash image 1580489944761-15a19d654956. The campus illustration is an original SVG.
