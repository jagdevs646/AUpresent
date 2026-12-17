# Attendance queue test results

**All 10,000 students were recorded exactly once in each of three local bursts.** The [original pilot](report.md) recorded four students in its measured repeat and failed every health probe. The upgraded service remained available during these runs. The largest tested class was 10,000.

| Measurement | [Run A](queued-10000.json) | [Run B](queued-repeat-10000.json) | [Final build](queued-final-10000.json) |
|---|---:|---:|---:|
| Time to send 10,000 requests | 527 ms | 158 ms | 457 ms |
| Last complete request at web server | 2.75 s | 1.27 s | 1.49 s |
| 95% of students received a saved-scan acknowledgment by | 11.65 s | 5.99 s | 7.13 s |
| All 10,000 received acknowledgments by | 11.87 s | 6.06 s | 7.26 s |
| Last attendance row updated | 15.97 s | 7.03 s | 8.15 s |
| Unique students marked present | 10,000 | 10,000 | 10,000 |
| Remaining queued, missing or duplicate submissions | 0 | 0 | 0 |
| Time for a separate burst of 10,000 result checks | 7.49 s | 2.48 s | 3.07 s |
| Successful periodic health checks across both bursts | 12/12 | 7/7 | 8/8 |
| Slowest health check | 2.17 s | 0.64 s | 0.58 s |

Timings start at release of the corresponding burst. Acknowledgments are HTTP 202 after a PostgreSQL commit. The last row update is a database timestamp taken just before its transaction commits. The test separately verified committed totals, distinct students, an empty inbox, the HMAC audit chain, all 10,000 authenticated result responses and the faculty display. See the screens captured as text for [A](queued-faculty.txt), [B](queued-repeat-faculty.txt) and [the final build](queued-final-faculty.txt). All 27 periodic probes and three post-burst checks returned HTTP 200. Health probes sampled /api/config. They do not measure every page or guarantee continuous availability.

## What was exercised

A Chromium faculty session created one class and displayed a real rotating QR code. The generator decoded its pixels. Each simulated student had an independent account, enrollment, session, signing key and receipt. The generator signed nearby synthetic coordinates and the same fresh QR challenge, then released the requests through the public Node entry point on loopback. The projected dashboard kept polling. Connections were opened ahead of time. Students were already signed in and registered. There were no submission retries in these bursts.

The host had two CPU cores and 8 GiB available to the generator, browser, Node, two Uvicorn workers, PostgreSQL and Redis together. Host contention varies. The five-second QR and one-second grace were unchanged. Run A used part of the grace interval. Worker delay after trusted receipt cannot make a valid token expire. Late arrivals and unconfirmed offline scans still follow verification policy.

During tuning, one earlier attempt lost all preconnected clients while waiting for the class QR (648 HTTP 408 responses and 9,352 resets). The Node listener now allows 60 seconds for headers and 65 for a request. Runs A and B include that change. The final build also fixes overly conservative accounting for partially filled batches, found by testing a deliberately small intake limit. The table documents successful full runs across revisions. It does not estimate an uptime percentage.

## Failure and recovery checks

- **Web entry full.** With a deliberate 100-request limit, [500 requests](overload-500.json) produced 100 saved scans and 400 explicit HTTP 503 responses. Those 400 were [unmarked](overload-faculty.txt). The generator did not retry. The service responded to the post-burst health check.
- **Client retry.** Chromium scanned the projected QR with a virtual camera offline. On reconnect the test injected a 503. The browser retried the identical signed evidence, received 202 and then 200 on lookup. The faculty saw Pending verification because timing was unconfirmed.
- **Database queue full.** With the pending capacity set to zero, the transaction returned 503, created no inbox entry and left the roster unchanged.
- **Worker interruption.** The integration test injected an exception after the worker wrote its decision but before the audit write. The transaction rolled back. Two workers then competed for the saved duplicate request after session closure. Exactly one result and one audit event committed with the original arrival time. This simulates a transaction failure. It does not simulate disk loss or database failover.
- **Redis unavailable.** With an unreachable cache address, [100 submissions and 100 receipt checks](no-cache-100.json) completed. API logs confirmed fallback to local quotas and uncached counts. Distributed rate limiting is weaker during this condition.

## Release decision

Suitable for further pilot evaluation. A production capacity commitment still needs independently generated traffic across hosts, TLS and proxy limits, peak login and registration, live phone retry traffic during verification, multiple simultaneous institutions, sustained load and infrastructure failure drills. In particular, campus login can hit the existing 15-per-minute address limit. Rehearse QR expiry under poor connectivity and test real devices. The proposed latency and availability objectives in [design](../design.md) remain unproven. No 100,000-student burst or external deployment took place.

See the [test procedure](../../tests/load/README.md) and [recovery and sizing notes](../operations.md).
