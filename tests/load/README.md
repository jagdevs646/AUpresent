# Local attendance burst

Run from the repository root after setup in the main README. Use a disposable workspace with Docker, Chromium, the web dependencies, the Python virtual environment and ports 3115 and 8115 available. Raise the per-process file descriptor limit to at least 16,384. This exercise can saturate the entire host.

```sh
bash tests/load/build.sh
CHECK_RECEIPTS=1 bash tests/load/run.sh 100
CHECK_RECEIPTS=1 bash tests/load/run.sh 10000
EXPECT_BUSY=1 INTAKE_CAPACITY=100 bash tests/load/run.sh 500
```

The harness uses the normal Node web server, an isolated Next.js build, two Uvicorn processes, Redis and a fresh PostgreSQL database removed on exit. It targets loopback only and caps the student count at 10,000. For the Redis outage exercise, set REDIS_URL=redis://127.0.0.1:1/0 on the 100-student command. Check for fallback warnings in the API log.

The fixture inserts fictional enrollments, active sessions and trusted P-256 device keys. A faculty user opens the real Chromium dashboard, starts a session and projects its QR code. The generator reads the image with jsQR, signs unique evidence with synthetic nearby locations, then sends one submission per student over preconnected HTTP sockets. All share one address. The five-second QR, one-second grace and traffic limits apply. The instructor continues polling. No retries occur. CHECK_RECEIPTS=1 adds a separate burst of authenticated result requests after the queue drains.

The last command deliberately constrains intake. It checks that each request is either durably admitted or explicitly told to retry, and verifies the accepted count against attendance and audit rows.

Inspect .next/rollcall_load_*/results.json, faculty.log, web.log and api.log. Keep raw logs private. Response times are measured from release to socket close and exclude connection setup, QR acquisition and signing. Health probes request /api/config during each burst with a three-second timeout. The database check waits up to 90 seconds from release for the queue to drain, validates the audit chain and compares row counts. The command fails on a missed submission, wrong count, health failure or an unexpected response. Check the final faculty screen separately. The test excludes mass login and registration, phones, TLS, internet delays, multiple campuses, concurrent retry traffic and sustained load. See [results](../../docs/load-test/after.md).
