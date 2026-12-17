"""Batch authentication and durable, bounded admission. One transaction per tenant."""

import hmac
import json
import os
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import asyncpg
from fastapi import HTTPException

from .core import audit_entry, digest, require, seal
from .verification import Submission, check_window, evidence

MAX_PENDING = int(os.getenv("MAX_PENDING", "25000"))
BATCH = 100
PROCESSING = {"status": "Processing"}


@dataclass
class Entry:
    token: str
    received: datetime
    body: Submission | None
    address: str = ""
    result: tuple | None = None
    org: UUID | None = None
    student: UUID | None = None
    meeting: UUID | None = None
    receipt: UUID | None = None
    issued: int = 0
    expires: int = 0
    lookup: UUID | None = None

    def fail(self, code, detail):
        self.result = (code, {"detail": detail})


def authenticate_batch(raw, signature):
    # Only the trusted HTTP front end can supply arrival times or session hashes.
    secret = os.environ.get("INGRESS_KEY")
    require(
        secret
        and signature.isascii()
        and hmac.compare_digest(
            hmac.digest(secret.encode(), raw, "sha256").hex(), signature
        )
    )
    rows = json.loads(raw)
    require(0 < len(rows) <= BATCH)
    now = time.time()
    entries = []
    for token, stamp, body, address, lookup in rows:
        at = stamp / 1000
        require(now - 60 <= at <= now + 1, "Stale ingress request", 503)
        received = datetime.fromtimestamp(at, UTC)
        try:
            if lookup:
                entries.append(
                    Entry(
                        token, received, None, address, lookup=UUID(str(body.get("id")))
                    )
                )
                continue
            entries.append(
                Entry(token, received, Submission.model_validate(body), address)
            )
        except (ValueError, AttributeError):
            entry = Entry(token, received, None, address)
            entry.fail(422, "Malformed scan")
            entries.append(entry)
    return entries


async def tenant(c, org):
    await c.execute("select set_config('app.org',$1,true)", str(org))


async def journal(c, org, events):
    if not events:
        return
    await c.execute("select pg_advisory_xact_lock(hashtext($1))", str(org))
    head = await c.fetchval("select mac from events order by seq desc limit 1")
    rows = []
    for actor, action, details in events:
        data, head = audit_entry(head, org, actor, action, details)
        rows.append((actor, action, data, head))
    await c.execute(
        """insert into events(org,actor,action,details,mac)
        select $1,* from unnest($2::uuid[],$3::text[],$4::text[],$5::text[])""",
        org,
        *zip(*rows),
    )


async def accept(state, entries):
    async with state.intake.acquire(timeout=3) as c:
        sessions = {
            r["token"]: r
            for r in await c.fetch(
                """
        select token,org,member from logins where token=any($1::text[]) and expires>now()
        """,
                [e.token for e in entries],
            )
        }
    groups = defaultdict(list)
    addresses = [e for e in entries if e.address]
    for e, n in zip(
        addresses,
        await state.traffic.counts(
            [("lookup:" if e.lookup else "submit:") + e.address for e in addresses]
        ),
    ):
        if n > 30000:
            e.fail(429, "Network limit reached. Retry shortly.")
    for e in entries:
        if e.result:
            continue
        login = sessions.get(e.token)
        if not login:
            e.fail(401, "Sign in to continue")
            continue
        e.org = login["org"]
        e.student = login["member"]
        groups[login["org"]].append(e)
    for org, group in groups.items():
        try:
            reads = [e for e in group if e.lookup]
            if reads:
                await lookup_receipts(state, org, reads)
            writes = [e for e in group if not e.lookup]
            if writes:
                await reserve(state, org, writes)
        except (asyncpg.UniqueViolationError, asyncpg.DeadlockDetectedError):
            # Concurrent duplicates can span sessions. Retry safely with the same UUID.
            for e in group:
                e.fail(503, "Concurrent update. Retry the same scan.")
        except HTTPException as exc:
            for e in group:
                e.fail(exc.status_code, exc.detail)
    return [e.result for e in entries]


async def reserve(state, org, group):
    accepted = []
    errors = []
    user_limits = await state.traffic.counts([f"student:{e.student}" for e in group])
    for e, n in zip(group, user_limits):
        if n > 60:
            e.fail(429, "Too many attempts. Retry shortly.")
            continue
        try:
            ev, e.meeting, e.issued, e.expires = evidence(e.body, e.student, org)
            e.receipt = ev.id
            accepted.append(e)
        except HTTPException as ex:
            e.fail(ex.status_code, ex.detail)
            errors.append((e.student, "Submission refused", [ex.detail]))
    limits = await state.traffic.counts(
        [f"device:{org}:{digest(e.body.key)}" for e in accepted]
    )
    async with state.intake.acquire(timeout=3) as c, c.transaction():
        await tenant(c, org)
        # Lock in the same order as session controls: meeting first, roster second.
        meetings = {
            m["id"]: dict(m, policy=json.loads(m["policy"]))
            for m in await c.fetch(
                """
          select id,state,ends,policy from meetings where id=any($1::uuid[]) order by id for share
          """,
                list({e.meeting for e in accepted}),
            )
        }
        rows = await c.fetch(
            """
          with candidates as materialized (
            select distinct * from unnest($1::uuid[],$2::uuid[]) as v(meeting,student)
            order by meeting,student
          )
          select r.meeting,r.student,r.status,r.receipt_id from candidates v
          cross join lateral (
            select * from records where student=v.student and meeting=v.meeting for update
          ) r
          where (select p.active and p.role='student' from members p where p.id=v.student)
            and (select active from institutions where id=$3)
          """,
            [e.meeting for e in accepted],
            [e.student for e in accepted],
            org,
        )
        records = {(r["meeting"], r["student"]): dict(r) for r in rows}
        devices = {
            (r["member"], r["key"])
            for r in await c.fetch(
                """
          select d.* from unnest($1::uuid[]) as u(uid)
          cross join lateral (select member,key from devices where member=u.uid offset 0) d""",
                [e.student for e in accepted],
            )
        }
        existing = {
            (r["student"], r["receipt_id"]): r["meeting"]
            for r in await c.fetch(
                """
          select r.* from unnest($1::uuid[],$2::uuid[]) v(uid,id)
          cross join lateral (select student,receipt_id,meeting from records
            where student=v.uid and receipt_id=v.id limit 1) r""",
                [e.student for e in accepted],
                [e.receipt for e in accepted],
            )
        }
        queue = []
        for e, n in zip(accepted, limits):
            if n > 120:
                e.fail(429, "Device limit reached. Retry shortly.")
                continue
            try:
                r = records.get((e.meeting, e.student))
                require(r, "Not enrolled or account inactive")
                require(
                    (e.student, e.body.key) in devices,
                    "Register this installation first",
                )
                require(
                    existing.get((e.student, e.receipt), e.meeting) == e.meeting,
                    "Receipt conflict",
                    409,
                )
                if r["receipt_id"] == e.receipt:
                    e.result = (
                        202 if r["status"] == "Processing" else 200,
                        {"status": r["status"]},
                    )
                    continue
                require(r["status"] == "Unmarked", "Already recorded", 409)
                check_window(
                    meetings[e.meeting],
                    e.received.timestamp(),
                    e.issued,
                    e.expires,
                    e.body.offline,
                )
                queue.append(
                    (
                        e.meeting,
                        e.student,
                        e.receipt,
                        e.received,
                        seal(e.body.model_dump()),
                    )
                )
                existing[e.student, e.receipt] = e.meeting
                r.update(status="Processing", receipt_id=e.receipt)
                e.result = (202, PROCESSING)
            except HTTPException as ex:
                e.fail(ex.status_code, ex.detail)
                errors.append((e.student, "Submission refused", [ex.detail]))
        if queue:
            await c.execute(
                "insert into queue_depth(org,pending) values($1,0) on conflict do nothing",
                org,
            )
            await c.execute(
                """with inserted as (
                insert into attendance_inbox(org,meeting,student,id,received,evidence)
                select $1,* from unnest($2::uuid[],$3::uuid[],$4::uuid[],$5::timestamptz[],$6::bytea[])
                returning meeting,student,id)
                update records r set status='Processing',receipt_id=q.id,updated=now()
                from inserted q where r.meeting=q.meeting and r.student=q.student""",
                org,
                *zip(*queue),
            )
            require(
                await c.fetchval(
                    """update queue_depth set pending=pending+$2 where org=$1
                and pending+$2<=$3 returning true""",
                    org,
                    len(queue),
                    MAX_PENDING,
                ),
                "Queue full. Retry the same scan.",
                503,
            )
        await journal(c, org, errors)


async def lookup_receipts(state, org, rows):
    """No full home refresh or replay of location data when checking progress."""
    limits = await state.traffic.counts([f"receipt:{e.student}" for e in rows])
    async with state.intake.acquire(timeout=3) as c, c.transaction():
        await tenant(c, org)
        results = await c.fetch(
            """
           select r.student,r.receipt_id,r.meeting as id,r.status,m.course,m.started,m.ends,m.state,m.kind,
                  o.subject,o.code,o.room, 1 as total,
                  (r.status in ('Late','Present','Manually approved'))::int as attended,
                  (r.status in ('Processing','Flagged','Pending verification') or coalesce(x.state='Requested',false))::int as pending,
                  (r.status='Late')::int as late,x.state as correction
           from unnest($1::uuid[],$2::uuid[]) v(uid,receipt)
           cross join lateral (select * from records where student=v.uid and receipt_id=v.receipt limit 1) r
           join meetings m on m.id=r.meeting join offerings o on o.id=m.course
           left join corrections x on x.meeting=r.meeting and x.student=r.student
           where (select active and role='student' from members where id=v.uid)
             and (select active from institutions where id=$3)
           """,
            [e.student for e in rows],
            [e.lookup for e in rows],
            org,
        )
    by_student = {(r["student"], r["receipt_id"]): dict(r) for r in results}
    for entry, n in zip(rows, limits):
        record = by_student.get((entry.student, entry.lookup))
        if n > 120:
            entry.fail(429, "Retry shortly")
        elif not record:
            entry.fail(404, "Receipt unavailable")
        elif record["status"] == "Processing":
            entry.result = (202, PROCESSING)
        else:
            entry.result = (200, {"status": record["status"], "record": record})
