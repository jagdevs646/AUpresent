"""Request-driven processing for platforms that freeze idle processes."""

import asyncio
import logging
import secrets
import time

import asyncpg

from .core import derive, pool
from .drain import drain_batch
from .intake import tenant

logger = logging.getLogger(__name__)
_start = asyncio.Lock()


class PostgresTraffic:
    """Shared counters for the hosted pilot without a separate Redis service."""

    def __init__(self, db):
        self.db = db

    async def counts(self, keys):
        if not keys:
            return []
        minute = int(time.time() // 60)
        async with self.db.acquire(timeout=8) as conn:
            if secrets.randbelow(32) == 0:
                await conn.execute(
                    """delete from request_limits where key_hash in
                       (select key_hash from request_limits where minute < $1 limit 256)
                       and minute < $1""",
                    minute - 2,
                )
            # The public Vercel handler admits only one request at a time per call.
            return [
                await conn.fetchval(
                    """insert into request_limits values ($1,$2,1)
                       on conflict (key_hash) do update set minute=$2,
                       attempts=case when request_limits.minute=$2
                         then request_limits.attempts+1 else 1 end
                       returning attempts""",
                    derive("quota:" + key).hex(),
                    minute,
                )
                for key in keys
            ]

    async def summary(self, db, org, mid):
        async with db.acquire(timeout=8) as conn, conn.transaction():
            await tenant(conn, org)
            counts = await conn.fetch(
                "select status,count(*) from records where meeting=$1 group by status",
                mid,
            )
            return dict(counts)


async def prepare(state):
    async with _start:
        if getattr(state, "traffic", None) is not None:
            return
        pool.open()
        state.slots = asyncio.Semaphore(3)
        state.admissions = asyncio.Semaphore(4)
        state.intake = await asyncpg.create_pool(
            pool.conninfo,
            min_size=0,
            max_size=4,
            command_timeout=15,
            timeout=10,
            statement_cache_size=0,
        )
        state.background = state.intake
        state.traffic = PostgresTraffic(state.intake)


async def progress(state, org):
    # After durable admission. A subsequent receipt lookup or authorized faculty
    # poll can resume an interrupted transaction, even on another instance.
    try:
        async with state.background.acquire(timeout=8) as conn:
            await drain_batch(conn, org)
    except Exception:
        logger.exception("Scan remains queued for a later request")
