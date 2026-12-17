from backend.verification import locate, Fix
from datetime import datetime, timezone, timedelta
from backend.verification import challenge
from uuid import uuid4


def test_location_uncertainty():
    a = dict(lat=50.0, lon=4.0, at=300.0, accuracy=4.0)
    b = Fix(**a)
    assert locate(a, b, 80, 300, 300) == "Within radius"
    assert locate(a, b, 80, 300, 360) == "Uncertain"
    assert locate(a, b, 80, 100, 300) == "Uncertain"
    assert locate(None, b, 80, 300, 300) == "Unavailable"
    assert (
        locate(a, b.model_copy(update={"lat": 51.0}), 80, 300, 300)
        == "Distance mismatch"
    )


def test_rotation():
    start = datetime.now(timezone.utc).replace(microsecond=0)
    m = dict(
        id=uuid4(),
        org=uuid4(),
        policy={"seconds": 5},
        started=start,
        ends=start + timedelta(minutes=3),
        server=start,
    )
    first = challenge(m)
    m["server"] += timedelta(seconds=4)
    assert challenge(m) == first
    m["server"] += timedelta(seconds=1)
    assert challenge(m)["token"] != first["token"]
    assert challenge(m)["expires"] == first["expires"] + 5
