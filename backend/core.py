import secrets
import os, hashlib, base64, hmac, time, json
from dotenv import load_dotenv
from psycopg_pool import ConnectionPool
from psycopg.rows import dict_row
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from argon2 import PasswordHasher
from fastapi import HTTPException

load_dotenv()
hosted = os.getenv("ROLLCALL_FUNCTION") == "1"
demo = not hosted and os.getenv("DEMO") == "1"


def derive(label):
    return hmac.digest(bytes.fromhex(os.environ["SECRET"]), label.encode(), "sha256")


box = Fernet(base64.urlsafe_b64encode(derive("evidence")))
signer = Ed25519PrivateKey.from_private_bytes(derive("qr-v1"))
hasher = PasswordHasher()
pool = ConnectionPool(
    os.getenv(
        "DATABASE_URL",
        f"postgresql://rollcall:{os.getenv('APP_PASSWORD')}@127.0.0.1:55432/postgres",
    ),
    kwargs={"row_factory": dict_row, **({"prepare_threshold": None} if hosted else {})},
    min_size=0 if hosted else 2,
    max_size=4 if hosted else 12,
    timeout=10 if hosted else 3,
    check=ConnectionPool.check_connection if hosted else None,
    open=False,
)


def require(ok, message="Access denied", code=403):
    if not ok:
        raise HTTPException(code, message)


def scope(c, org):
    c.execute("select set_config('app.org',%s,true)", (str(org),))


def audit(c, u, action, *details):
    org = u["org"]
    c.execute("select pg_advisory_xact_lock(hashtext(%s))", (str(org),))
    prev = c.execute("select mac from events order by seq desc limit 1").fetchone()
    data, digest = audit_entry(prev and prev["mac"], org, u.get("id"), action, details)
    c.execute(
        "insert into events(org,actor,action,details,mac) values(%s,%s,%s,%s,%s)",
        (org, u.get("id"), action, data, digest),
    )


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def seal(value):
    return box.encrypt(json.dumps(value, default=str).encode())


def unseal(value):
    return json.loads(box.decrypt(value))


def audit_entry(prev, org, actor, action, details):
    data = json.dumps([time.time_ns(), *details], default=str)
    encoded = json.dumps([prev, str(org), str(actor), action, data]).encode()
    return data, hmac.digest(derive("audit"), encoded, "sha256").hex()
