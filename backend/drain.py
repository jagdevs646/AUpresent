"""Crash recovery requires no lease timer: all writes and removal share the row lock."""

import asyncio
from collections import Counter
import json
import logging
import random

from cryptography.fernet import InvalidToken

from .core import digest, unseal
from .intake import BATCH, journal, tenant
from .verification import Evidence, Submission, assess

logger = logging.getLogger(__name__)


def evaluate(row, body):
    try:
        if body is None:
            raise ValueError("Invalid evidence")
        ev = Evidence.model_validate_json(body.data)
        if ev.student != row["student"] or ev.id != row["id"]:
            raise ValueError("Evidence mismatch")
        if not row["enabled"] or row["trusted"] is None:
            return (
                "Pending verification",
                "Unavailable",
                "Uncertain",
                ["Account or device changed"],
                body.offline,
            )
        decision = assess(
            dict(row, policy=json.loads(row["policy"])),
            ev,
            body,
            row["received"].timestamp(),
            row,
            row["shared"],
        )
        return (*decision, body.offline)
    except (InvalidToken, ValueError):
        # Quarantine damaged data for review instead of poisoning the entire batch.
        logger.error("Unreadable encrypted receipt %s", row["id"])
        return (
            "Pending verification",
            "Unavailable",
            "Uncertain",
            ["Evidence integrity check failed"],
            True,
        )


async def drain_batch(c, org):
    async with c.transaction():
        await tenant(c, org)
        rows = await c.fetch(
            """
          with batch as materialized (
            select * from attendance_inbox order by received,student limit $1
            for update skip locked
          )
          select q.*,m.policy,m.fix,m.started,(i.active and p.active) enabled
          from batch q join meetings m on m.id=q.meeting join members p on p.id=q.student
          join institutions i on i.id=q.org
        """,
            BATCH,
        )
        if not rows:
            return 0
        members = [r["student"] for r in rows]
        devices = {
            (d["member"], d["fingerprint"]): d
            for d in await c.fetch(
                """
            select d.member,d.key as fingerprint,d.trusted,
              exists(select 1 from devices peer where peer.key=d.key and peer.member<>d.member) as shared
            from unnest($1::uuid[]) u(uid) cross join lateral (select * from devices where member=u.uid offset 0) d""",
                members,
            )
        }
        events = []
        updates = []
        for r in rows:
            try:
                body = Submission.model_validate(unseal(r["evidence"]))
                key = body.key
            except (InvalidToken, ValueError, KeyError):
                key = ""
                body = None
            device = devices.get(
                (r["student"], key), {"trusted": None, "shared": False}
            )
            status, trust, loc, reasons, offline = evaluate(dict(r, **device), body)
            updates.append(
                (
                    r["meeting"],
                    r["student"],
                    status,
                    trust,
                    loc,
                    ", ".join(reasons),
                    offline,
                )
            )
            events.append(
                (
                    r["student"],
                    "Submission",
                    [r["meeting"], r["id"], status, reasons, digest(key)],
                )
            )
        # Match the lock order used by admissions and administrator decisions.
        # Only accepted transitions need a counter change.
        deltas = Counter(mid for mid, _, status, *_ in updates if status in ("Present", "Late"))
        if deltas:
            await c.fetch(
                "select id from meetings where id=any($1::uuid[]) order by id for no key update",
                list(deltas),
            )
        # The receipt and final record must commit together with every audit link.
        changed = await c.fetchval(
            """
          with decisions as (
             select * from unnest($1::uuid[],$2::uuid[],$3::text[],$4::text[],$5::text[],$6::text[],$7::boolean[])
              as t(meeting,student,status,device,location,risk,offline)),
          moved as (
             delete from attendance_inbox q using decisions d
              where q.meeting=d.meeting and q.student=d.student returning q.*,d.status,d.offline),
          saved as (
             insert into submissions(org,id,meeting,student,received,evidence,offline,result)
              select org,id,meeting,student,received,evidence,offline,status from moved returning student,meeting,id),
          marked as (
             update records r set status=d.status,device=d.device,location=d.location,risk=d.risk,updated=clock_timestamp()
              from decisions d join saved s using(student,meeting)
              where r.meeting=d.meeting and r.student=d.student and r.receipt_id=s.id and r.status='Processing'
              returning r.student)
          select count(*) from marked""",
            *zip(*updates),
        )
        if changed != len(rows):
            raise RuntimeError("Receipt reservation count mismatch")
        for mid, delta in deltas.items():
            closed = await c.fetchrow(
                "select * from apply_attendance_delta($1,$2)", mid, delta
            )
            if closed:
                events.append((None, "Attendance auto-closed", [
                    mid, closed["accepted"], closed["target"]
                ]))
        await c.execute(
            "update queue_depth set pending=pending-$2,last_served=clock_timestamp() where org=$1",
            org,
            changed,
        )
        await journal(c, org, events)
        return changed


async def worker(db):
    failures = 0
    while True:
        try:
            async with db.acquire() as c:
                tenants = await c.fetch(
                    "select org from queue_depth where pending>0 order by last_served"
                )
            worked = 0
            for t in tenants:
                try:
                    async with db.acquire() as c:
                        worked += await drain_batch(c, t["org"])
                except Exception:
                    logger.exception("Batch rolled back. Retaining pending receipts")
            failures = 0
            await asyncio.sleep(0 if worked else (0.5 if tenants else 0.1))
        except Exception:
            failures += 1
            logger.exception("Attendance worker will retry")
            await asyncio.sleep(min(15, 2 ** min(failures, 4)) + random.random())
