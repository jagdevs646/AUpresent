import math, base64
from uuid import UUID
from functools import lru_cache
from pydantic import BaseModel, Field
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives import hashes
from .core import signer, require, unseal


class Fix(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy: float = Field(gt=0, le=100000)
    at: float = Field(gt=0, allow_inf_nan=False)


class Submission(BaseModel):
    key: str = Field(max_length=150)
    data: str = Field(max_length=4096)
    signature: str = Field(max_length=120)
    offline: bool = False


class Evidence(BaseModel):
    token: str
    student: UUID
    id: UUID
    fix: Fix | None = None
    scanned: float


def challenge(m):
    now = m["server"].timestamp()
    step = m["policy"]["seconds"]
    start = (
        int(m["started"].timestamp())
        + int((now - m["started"].timestamp()) // step) * step
    )
    if now >= start + step:
        start += step
    end = min(start + step, m["ends"].timestamp())
    body = f"v1.{m['org'].hex}.{m['id'].hex}.{start}.{int(end)}"
    # Deterministic signature is also a rotating challenge unique to this slot.
    return {
        "token": body + "." + base64.b64encode(signer.sign(body.encode())).decode(),
        "expires": end,
    }


def locate(a, b, radius, started, now):
    if not a or not b:
        return "Unavailable"
    if (
        abs(a["at"] - started) > 60
        or abs(b.at - now) > 30
        or max(a["accuracy"], b.accuracy) > radius / 2
    ):
        return "Uncertain"
    lat, lon, x, y = map(math.radians, [a["lat"], a["lon"], b.lat, b.lon])
    dist = 12742000 * math.asin(
        min(
            1,
            math.sqrt(
                math.sin((lat - x) / 2) ** 2
                + math.cos(lat) * math.cos(x) * math.sin((lon - y) / 2) ** 2
            ),
        )
    )
    error = a["accuracy"] + b.accuracy
    if dist - error > radius:
        return "Distance mismatch"
    return "Within radius" if dist + error <= radius else "Uncertain"


def proof(b):
    try:
        raw = base64.b64decode(b.signature, validate=True)
        key = base64.b64decode(b.key, validate=True)
        if len(raw) != 64 or len(key) != 65 or base64.b64encode(key).decode() != b.key:
            raise ValueError()
        public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), key)
        public.verify(
            encode_dss_signature(
                int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")
            ),
            b.data.encode(),
            ec.ECDSA(hashes.SHA256()),
        )
    except Exception:
        require(False, "Invalid installation signature", 400)


@lru_cache(maxsize=4096)
def signed_slot(token):
    try:
        body, sig = token.rsplit(".", 1)
        signer.public_key().verify(base64.b64decode(sig, validate=True), body.encode())
        version, org, mid, issued, exp = body.split(".")
        if version != "v1":
            raise ValueError()
        return UUID(org), UUID(mid), int(issued), int(exp)
    except Exception:
        require(False, "Invalid QR signature", 400)


def evidence(b, student, tenant):
    proof(b)
    try:
        ev = Evidence.model_validate_json(b.data)
    except ValueError:
        require(False, "Device evidence invalid", 400)
    require(ev.student == student)
    org, mid, issued, expires = signed_slot(ev.token)
    require(org == tenant)
    return ev, mid, issued, expires


def check_window(m, now, issued, expires, offline):
    end = m["ends"].timestamp()
    require(
        issued <= now and m["state"] != "Final",
        "Finalized or premature submission",
        409,
    )
    if offline:
        require(
            now <= end + m["policy"]["sync"] * 60,
            "Sync deadline passed. Request a correction.",
            409,
        )
    else:
        require(
            m["state"] == "Open" and now <= end and now <= expires + 1,
            "Expired or closed. Scan a current code.",
            409,
        )


def assess(m, ev, b, now, dev, shared):
    p = m["policy"]
    location = locate(
        unseal(m["fix"]) if m["fix"] else None,
        ev.fix,
        p["radius"],
        m["started"].timestamp(),
        now,
    )
    device = (
        "Shared installation"
        if shared
        else "Trusted"
        if dev["trusted"]
        else "New device"
    )
    reasons = []
    if device != "Trusted":
        reasons.append(device)
    if location != "Within radius":
        reasons.append("Location — " + location)
    if b.offline:
        reasons.append("Offline timing unconfirmed")
    if shared or location == "Distance mismatch" or not dev["trusted"]:
        status = "Flagged"
    elif reasons:
        status = "Pending verification"
    elif now - m["started"].timestamp() > p["late"] * 60:
        status = "Late"
    else:
        status = "Present"
    return status, device, location, reasons
