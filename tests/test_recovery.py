"""Fault injection with an isolated database and no running worker."""

import asyncio
import base64
import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import asyncpg
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from backend import drain, intake
from backend.core import digest, seal
from backend.traffic import Traffic
from backend.verification import Submission, challenge


def test_crash_retry_and_saturation(monkeypatch):
    assert os.environ["DATABASE_URL"].endswith("/rollcall_test")
    asyncio.run(recovery(monkeypatch))


async def recovery(monkeypatch):
    dsn = os.environ["DATABASE_URL"]
    org, mid, student, faculty, course = [uuid4() for _ in range(5)]
    token = digest(secrets.token_urlsafe())
    key = ec.generate_private_key(ec.SECP256R1())
    public = base64.b64encode(
        key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
    ).decode()
    at = datetime.now(UTC)
    fix = {"lat": 45, "lon": 10, "accuracy": 4, "at": at.timestamp()}
    async with asyncpg.create_pool(dsn, min_size=1, max_size=2) as db:
        async with db.acquire() as c, c.transaction():
            await c.execute(
                "insert into institutions(id,code,name) values($1,$2,'Recovery')",
                org,
                org.hex,
            )
            await intake.tenant(c, org)
            await c.executemany(
                "insert into members(org,id,name,role,identifier,password) values($1,$2,$3,$3,$3,'disabled')",
                [(org, student, "student"), (org, faculty, "faculty")],
            )
            await c.execute(
                "insert into logins values($1,$2,$3,now()+interval '1 hour')",
                token,
                org,
                student,
            )
            await c.execute(
                "insert into devices(org,member,key,trusted) values($1,$2,$3,true)",
                org,
                student,
                public,
            )
            await c.execute(
                """insert into offerings(id,org,teacher,subject,code,room,section,department,campus,slot,duration)
                            values($1,$2,$3,'Math','M','1','1','A','B','12:00',60)""",
                course,
                org,
                faculty,
            )
            await c.execute(
                """insert into meetings(id,org,course,started,ends,policy,fix)
                        select $1,id,$2,$3,$4,policy,$5 from institutions where id=$6""",
                mid,
                course,
                at,
                at + timedelta(minutes=5),
                seal(fix),
                org,
            )
            await c.execute(
                "insert into records(org,meeting,student) values($1,$2,$3)",
                org,
                mid,
                student,
            )
        qr = challenge(
            {
                "org": org,
                "id": mid,
                "started": at,
                "ends": at + timedelta(minutes=5),
                "server": at,
                "policy": {"seconds": 5},
            }
        )
        receipt = uuid4()
        payload = json.dumps(
            {
                "student": str(student),
                "token": qr["token"],
                "fix": fix,
                "scanned": 1,
                "id": str(receipt),
            }
        )
        pair = decode_dss_signature(
            key.sign(payload.encode(), ec.ECDSA(hashes.SHA256()))
        )
        sig = base64.b64encode(b"".join(i.to_bytes(32, "big") for i in pair)).decode()
        body = Submission(data=payload, key=public, signature=sig)

        def entry():
            return intake.Entry(token, at, body)

        state = SimpleNamespace(intake=db, traffic=Traffic(org.hex))
        try:
            with monkeypatch.context() as patch:
                patch.setattr(intake, "MAX_PENDING", 0)
                assert (await intake.accept(state, [entry()]))[0][0] == 503
            async with db.acquire() as c, c.transaction():
                await intake.tenant(c, org)
                assert not await c.fetchval("select count(*) from attendance_inbox")
                assert await c.fetchval("select status from records") == "Unmarked"
            assert [r[0] for r in await intake.accept(state, [entry(), entry()])] == [
                202,
                202,
            ]
        finally:
            await state.traffic.redis.aclose()

    # All connections from admission are gone. Crash after the worker has moved
    # the evidence and marked the student, but before its audit write commits.
    async def crash(*args):
        raise RuntimeError("simulated worker failure")

    async with (
        asyncpg.create_pool(dsn, min_size=1, max_size=2) as restarted,
        restarted.acquire() as c,
    ):
        with monkeypatch.context() as patch:
            patch.setattr(drain, "journal", crash)
            with pytest.raises(RuntimeError, match="simulated"):
                await drain.drain_batch(c, org)
        async with c.transaction():
            await intake.tenant(c, org)
            assert await c.fetchval("select status from records") == "Processing"
            assert await c.fetchval("select count(*) from attendance_inbox") == 1
            assert await c.fetchval("select count(*) from submissions") == 0
            assert (
                await c.fetchval("select pending from queue_depth where org=$1", org)
                == 1
            )
            await c.execute("update meetings set state='Closed'")
        async with restarted.acquire() as other:
            assert (
                sum(
                    await asyncio.gather(
                        drain.drain_batch(c, org), drain.drain_batch(other, org)
                    )
                )
                == 1
            )
        async with c.transaction():
            await intake.tenant(c, org)
            assert await c.fetchval("select status from records") == "Present"
            assert await c.fetchval("select count(*) from attendance_inbox") == 0
            assert await c.fetchval("select count(*) from events") == 1
            assert await c.fetchval("select received from submissions") == at
            assert (
                await c.fetchval("select pending from queue_depth where org=$1", org)
                == 0
            )
