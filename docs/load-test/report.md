# Historical load test before queueing

See [the follow-up measurements](after.md) for the upgraded implementation.

**Release decision: fail.** The local pilot cannot accept a synchronized 10,000-student check-in on the tested configuration.

## Method

The code under test was revision ce7d78e. The load test uses a separate database and local processes with the same application code as the pilot. The cloud host has a quota of two CPU cores and 8 GiB memory. PostgreSQL 17, one Uvicorn worker, Next.js in production build mode, Chromium and the load generator share this host. There is no external network or provider.

The teacher used the regular browser dashboard with simulated geolocation. The generator decoded the actual projected QR from the rendered image and signed one unique payload per student. All students were simulated with distinct identities, enrollments, sessions, trusted signing keys and nearby locations. The fixture preloaded those prerequisites. Login, registration, phone cameras, mobile retries and real-world connectivity were outside the test. Every submission traversed the Next.js proxy, with one shared client address and no limits disabled. Ten thousand TCP connections were established before dispatch. The test allowed 90 seconds for responses. A student who remained unmarked at cutoff was not counted as absent.

## Control and first run

The [20-student control](control-20.json) recorded all 20 as present, with 20 distinct committed submissions. Completed responses had a p95 of 650 ms measured from release. This is a functional check only.

The first 10,000 requests were sent over 359 ms. [PostgreSQL observations](first-observations.txt) showed one distinct submission and 9,999 unmarked students through the end of observation. The projected view displayed zero submitted and was stuck refreshing, so its count was already stale. Logs included 240 database pool timeout exceptions and 512 proxy failures on the submission route. These log counts can overlap and are not additive. The final health probe timed out and interrupted writing the first run's client report. The isolated worker required forced shutdown. The repeat harness catches health probe timeouts and bounds test-worker shutdown. Neither change affects how attendance is processed.

## Repeat with complete client measurements

| Outcome | Students | Share |
|---|---:|---:|
| HTTP 200 and present | 4 | 0.04% |
| HTTP 500 | 512 | 5.12% |
| No response by 90 seconds | 9,484 | 94.84% |

It took 15.7 seconds from the faculty start action through projection and decoding a fresh QR. After signing, all 10,000 requests were sent in 452.59 ms with 2.065 seconds remaining before QR expiry at the last send. This measures client dispatch, not simultaneous server arrival. No client received a 429 response. All 23 three-second health probes timed out. A separate ten-second check after the burst timed out too. The service was effectively unavailable, although both server processes remained running.

Among the 516 completed responses, median time from release was 34.71 seconds and p95 was 64.92 seconds. These numbers include HTTP 500 responses and exclude timeouts. For all 10,000 students both the median and p95 exceeded the observation window. PostgreSQL had four submissions for four distinct students. Sixteen refusal events also appeared in the audit log. They are not additional client outcomes. The last faculty display showed zero submitted and the QR stuck refreshing. Recovery time without intervention was not measured.

See [raw measurements](repeat-10000.json), [database observations](repeat-observations.txt) and [faculty display text](faculty-screen.txt). The observation files record UTC samples, roster counts, submissions and distinct submitters separated by a pipe, PostgreSQL session states and audit actions.

## Diagnosis and actions before retesting

1. **Pool starvation is the leading explanation.** The application uses a 16-connection pool (backend/core.py). During both runs 16 sessions sat idle in transactions after the membership lookup. In the repeat, one sample showed a 19-second-old transaction. The API logged 30-second connection pool timeouts. The synchronous auth dependency in backend/main.py acquires a connection and yields it to a separate synchronous handler. Other requests can occupy the available worker threads waiting for connections before already authenticated handlers get CPU time to release theirs. This mechanism fits the observations but has not been isolated by an A/B test. Use one bounded unit of work per submission or an asynchronous database path. Instrument queue, acquisition, transaction and commit times. Avoid solving this by raising the pool size alone.
2. **The proxy and roster also suffered.** Web logs showed connection resets and the teacher could not rely on the displayed count. The current projection fetches the full roster every 1.5 seconds. Separate QR issuance and aggregate counts from a paginated roster. Give faculty controls a separate processing budget. Avoid queuing thousands of requests behind a saturated worker pool.
3. **Check timing at trusted ingress.** The default five-second QR has one second of grace. The current code obtains database receipt time after acquiring a connection. A request sent in time can therefore fail after waiting. Capture authenticated server-side arrival evidence before long queues, preserve that time through idempotent processing and recheck eligibility and session state. Never accept a device timestamp as proof. Investigate the per-institution audit lock as a potential next bottleneck after resolving pool contention.
4. **Retest shared and separate networks.** The API also has a 3,000-request-per-minute limit per source address for general routes. It can affect an entire campus behind NAT. Do not assume it caused these observed failures. Apply per-account and per-device fairness with global abuse protection. Test increasing loads with independent clients on separate hardware, then repeat the synchronized 10,000-student test with faculty polling and realistic retries. A 100,000-student burst was not attempted.

See [the local test procedure](../../tests/load/README.md) for reproduction. No application configuration or production infrastructure was changed.
