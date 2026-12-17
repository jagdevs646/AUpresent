"""Validate each local chain. Compare output against independently stored heads."""

import hmac, json
from .core import pool, derive, scope


def check(c, org):
    scope(c, org)
    head = None
    for row in c.execute("select * from events order by seq"):
        encoded = json.dumps(
            [head, str(org), str(row["actor"]), row["action"], row["details"]]
        ).encode()
        expected = hmac.digest(derive("audit"), encoded, "sha256").hex()
        if not hmac.compare_digest(row["mac"], expected):
            raise ValueError(f"Invalid audit event {row['seq']}")
        head = expected
    return head


if __name__ == "__main__":
    with pool, pool.connection() as c:
        for i in c.execute("select id,code from institutions").fetchall():
            print(i["code"], check(c, i["id"]))
