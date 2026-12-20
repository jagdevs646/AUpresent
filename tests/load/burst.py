"""Bounded local benchmark of Rollcall. Only supports the disposable test database."""

import base64
import collections
import json
import os
import secrets
import selectors
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import httpx
import psycopg
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from psycopg.rows import dict_row

from backend.core import digest, scope
from backend.check_audit import check

dir = Path(sys.argv[1])
N = int(sys.argv[2])
if (
    not 0 < N <= 10000
    or not dir.name.startswith("rollcall_load_")
    or not os.environ["DATABASE_URL"].endswith("/" + dir.name)
):
    raise ValueError("Local test only")
address = ("127.0.0.1", 3115)
base = "http://127.0.0.1:3115"
clock = time.monotonic


def b64(data):
    return base64.b64encode(data).decode()


def fixture(c):
    org = c.execute(
        "insert into institutions(code,name) values('westbridge','Benchmark University') returning id"
    ).fetchone()["id"]
    scope(c, org)
    f = c.execute(
        "insert into members(org,name,identifier,password,role) values(%s,'Load Test','cs101','disabled','faculty') returning id",
        (org,),
    ).fetchone()["id"]
    course = c.execute(
        "insert into offerings(org,teacher,subject,code,room,section,department,campus,slot,duration) values(%s,%s,'Benchmark','CS','301','A','Test','Local',date_trunc('hour',now() at time zone 'UTC')::time,60) returning id",
        (org, f),
    ).fetchone()["id"]
    students = []
    for i in range(N):
        key = ec.generate_private_key(ec.SECP256R1())
        pub = b64(
            key.public_key().public_bytes(
                serialization.Encoding.X962,
                serialization.PublicFormat.UncompressedPoint,
            )
        )
        students.append(
            (uuid.uuid4(), key, pub, secrets.token_urlsafe(40), uuid.uuid4())
        )
    # Simulate students already signed in, enrolled and registered. No academic records inserted here.
    with c.cursor() as cur:
        cur.execute(
            "create temp table batch(uid uuid, label text, identifier text, pub text, token text) on commit drop"
        )
        with cur.copy("copy batch from stdin") as cp:
            for i, (uid, _, pub, cookie, _) in enumerate(students):
                cp.write_row((uid, f"Student {i}", f"S{i:05}", pub, digest(cookie)))
        cur.execute(
            "insert into members(id,org,name,identifier,password,role) select uid,%s,label,identifier,'disabled','student' from batch",
            (org,),
        )
        cur.execute(
            "insert into enrollment(org,course,student) select %s,%s,uid from batch",
            (org, course),
        )
        cur.execute(
            "insert into devices(org,member,key,trusted) select %s,uid,pub,true from batch",
            (org,),
        )
        cur.execute(
            "insert into logins(token,org,member,expires) select token,%s,uid,now()+interval '10 minutes' from batch",
            (org,),
        )
    c.commit()
    return org, students


def packet(student, token, at):
    uid, key, pub, cookie, sid = student
    data = json.dumps(
        {
            "student": str(uid),
            "id": str(sid),
            "token": token,
            "scanned": at,
            "fix": {"lat": 45, "lon": 10, "accuracy": 4, "at": at},
        },
        separators=(",", ":"),
    )
    rs = decode_dss_signature(key.sign(data.encode(), ec.ECDSA(hashes.SHA256())))
    sig = b64(b"".join(v.to_bytes(32, "big") for v in rs))
    body = json.dumps(
        {"key": pub, "data": data, "signature": sig, "offline": False}
    ).encode()
    return (
        f"POST /api/submit HTTP/1.1\r\nHost: 127.0.0.1:3115\r\nCookie: session={cookie}\r\nX-Rollcall: 1\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
        + body
    )


def percentiles(nums):
    nums = sorted(nums)
    return (
        {
            k: round(nums[int((len(nums) - 1) * p)], 2)
            for k, p in [("p50", 0.5), ("p95", 0.95), ("p99", 0.99), ("max", 1)]
        }
        if nums
        else {}
    )


def monitor(done, start, checks):
    with httpx.Client(base_url=base, timeout=3, trust_env=False) as client:
        while not done.wait(1):
            t = clock()
            try:
                code = client.get("/api/config").status_code
            except httpx.HTTPError as e:
                code = type(e).__name__
            checks.append([round(t - start, 2), code, round((clock() - t) * 1000, 1)])


def burst(sockets, packets):
    poll = selectors.DefaultSelector()
    results = collections.Counter()
    latencies = []
    checks = []
    sent = 0
    start = clock()
    started = time.time()
    done = threading.Event()
    thread = threading.Thread(target=monitor, args=(done, start, checks))
    thread.start()
    for sock, body in zip(sockets, packets):
        try:
            sock.sendall(body)
            sent += 1
            poll.register(sock, selectors.EVENT_READ, bytearray())
        except OSError as e:
            results[type(e).__name__] += 1
            sock.close()
    finished = time.time()
    print("Sent", sent, "in", round(finished - started, 3), "seconds", file=sys.stderr)
    while poll.get_map() and clock() - start < 90:
        for reg, _ in poll.select(0.25):
            sock = reg.fileobj
            try:
                chunk = sock.recv(8192)
                if chunk:
                    reg.data.extend(chunk)
                    continue
                head, _, body = bytes(reg.data).partition(b"\r\n\r\n")
                status = (
                    head.split(b" ", 2)[1].decode()
                    if head.startswith(b"HTTP/")
                    else "no response"
                )
                if b"chunked" in head.lower():
                    body = body.split(b"\r\n")[1]
                try:
                    data = json.loads(body)
                    detail = data.get("status") or data.get("detail")
                except (ValueError, AttributeError):
                    detail = "other"
                result = f"{status} {detail}"
                latencies.append((clock() - start) * 1000)
            except OSError as e:
                result = type(e).__name__
            results[result] += 1
            poll.unregister(sock)
            sock.close()
    elapsed = clock() - start
    for reg in list(poll.get_map().values()):
        results["timeout"] += 1
        reg.fileobj.close()
    poll.close()
    done.set()
    thread.join()
    return {
        "sent": sent,
        "send_span_ms": round((finished - started) * 1000, 2),
        "first_send": started,
        "last_send": finished,
        "seconds": round(elapsed, 2),
        "responses": dict(results),
        "completed_response_ms_from_release": percentiles(latencies),
        "health_probes": checks,
    }


with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as c:
    org, students = fixture(c)
    sockets = []
    for i in range(N):
        sockets.append(socket.create_connection(address, timeout=10))
    print("Preconnected", len(sockets), file=sys.stderr)
    faculty = subprocess.Popen(
        ["node", "tests/load/faculty.cjs"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        info = json.loads(faculty.stdout.readline())
        qr = info.pop("qr")
        exp = int(qr.split(".")[4])
        at = time.time()
        packets = [packet(s, qr, at) for s in students]
        info.update(burst(sockets, packets))
        info["qr_seconds_left_at_last_send"] = round(exp - info["last_send"], 3)
        info["students"] = N
        info["signed_before_dispatch_ms"] = round((info["first_send"] - at) * 1000, 2)
        scope(c, org)
        while (
            time.time() - info["first_send"] < 90
            and c.execute("select count(*) n from attendance_inbox").fetchone()["n"]
        ):
            time.sleep(0.1)
        info["pending"] = c.execute(
            "select count(*) n from attendance_inbox"
        ).fetchone()["n"]
        info["timing"] = c.execute(
            """select
          max(extract(epoch from received))::float8-%s as last_ingress_seconds,
          max(extract(epoch from updated))::float8-%s as last_record_seconds,
          percentile_cont(.95) within group (order by extract(epoch from updated-received)) as p95_processing_seconds
          from submissions join records using(org,student,meeting)""",
            (info["first_send"], info["first_send"]),
        ).fetchone()
        info["records"] = {
            r["status"]: r["n"]
            for r in c.execute("select status,count(*) n from records group by status")
        }
        info["database"] = c.execute(
            "select count(*) as submissions,count(distinct student) as distinct_students from submissions"
        ).fetchone()
        info["audit"] = {
            r["action"]: r["n"]
            for r in c.execute("select action,count(*) n from events group by action")
        }
        try:
            info["http_after_burst"] = httpx.get(
                base + "/api/config", timeout=10, trust_env=False
            ).status_code
        except httpx.HTTPError as e:
            info["http_after_burst"] = type(e).__name__
        info["audit_head"] = check(c, org)
        if os.getenv("CHECK_RECEIPTS") == "1":
            # Ask for final statuses separately, through the same public route as web/mobile.
            lookups = []
            for _, _, _, cookie, sid in students:
                payload = json.dumps({"id": str(sid)}).encode()
                lookups.append(
                    f"POST /api/receipt HTTP/1.1\r\nHost: 127.0.0.1:3115\r\nCookie: session={cookie}\r\nX-Rollcall: 1\r\nContent-Type: application/json\r\nContent-Length: {len(payload)}\r\nConnection: close\r\n\r\n".encode()
                    + payload
                )
            info["receipt_reads"] = burst(
                [socket.create_connection(address, timeout=10) for _ in students],
                lookups,
            )
        print(json.dumps(info, indent=2))
        time.sleep(2)

    finally:
        faculty.stdin.close()
        faculty.wait(timeout=25)

# Always preserve diagnostic measurements. Fail a regression run if any scan
# was refused, lost or duplicated, or if the public health endpoint stalled.
if faculty.returncode:
    raise SystemExit("Faculty browser failed")
if os.getenv("EXPECT_BUSY") == "1":
    admitted = info["responses"].get("202 Processing", 0)
    if (
        not 0 < admitted < N
        or info["responses"].get("503 Temporarily busy. Retry the same scan.")
        != N - admitted
        or info["records"] != {"Present": admitted, "Unmarked": N - admitted}
        or info["pending"]
        or info["audit"].get("Submission") != admitted
        or info["database"] != {"submissions": admitted, "distinct_students": admitted}
        or info["http_after_burst"] != 200
    ):
        raise SystemExit("Overload protection failed. Inspect the JSON report.")
    sys.exit(0)
if (
    info["responses"] != {"202 Processing": N}
    or info["records"] != {"Present": N}
    or info["database"] != {"submissions": N, "distinct_students": N}
    or info["pending"]
    or info["audit"].get("Submission") != N
    or info["http_after_burst"] != 200
    or any(code != 200 for _, code, _ in info["health_probes"])
):
    raise SystemExit("Submission or health check failed. Inspect the JSON report.")
reads = info.get("receipt_reads")
if reads and (
    reads["responses"] != {"200 Present": N}
    or any(code != 200 for _, code, _ in reads["health_probes"])
):
    raise SystemExit("Receipt or health check failed. Inspect the JSON report.")
