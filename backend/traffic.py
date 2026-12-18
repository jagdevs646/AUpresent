"""Distributed limits and short-lived aggregate caching. No cached authorization."""

import json
import logging
import os
import time
from collections import OrderedDict

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

COUNT = """
local out={}
for i,key in ipairs(KEYS) do
  local n=redis.call("INCR",key)
  if n==1 then redis.call("EXPIRE",key,61) end
  out[i]=n
end
return out
"""


class Traffic:
    def __init__(self, namespace):
        self.prefix = namespace + ":"
        self.redis = Redis.from_url(
            os.getenv("REDIS_URL", "redis://127.0.0.1:56379/0"),
            socket_timeout=0.5,
            socket_connect_timeout=0.3,
            retry=Retry(NoBackoff(), 0),
        )
        self.until = 0
        self.local = OrderedDict()

    async def call(self, fn, *args, **kw):
        if time.monotonic() < self.until:
            return None
        try:
            return await fn(*args, **kw)
        except RedisError:
            self.until = time.monotonic() + 5
            logger.warning(
                "Redis unavailable. Local limits, uncached reads for five seconds"
            )
            return None

    async def counts(self, keys):
        if not keys:
            return []
        keys = [f"{self.prefix}{int(time.time() // 60)}:{k}" for k in keys]
        counts = await self.call(self.redis.eval, COUNT, len(keys), *keys)
        if counts is not None:
            return counts
        result = []
        for key in keys:
            self.local[key] = self.local.get(key, 0) + 1
            result.append(self.local[key])
            if len(self.local) > 50000:
                self.local.popitem(last=False)
        return result

    async def summary(self, db, org, mid):
        key = f"{self.prefix}counts:{org}:{mid}"
        raw = await self.call(self.redis.get, key)
        if raw:
            return json.loads(raw)
        async with db.acquire() as c, c.transaction():
            await c.execute("select set_config('app.org',$1,true)", str(org))
            rows = await c.fetch(
                "select status,count(*) as n from records where meeting=$1 group by status",
                mid,
            )
        data = {r["status"]: r["n"] for r in rows}
        await self.call(self.redis.set, key, json.dumps(data), px=400)
        return data
