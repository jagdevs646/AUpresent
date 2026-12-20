from functools import cache
import time, base64, os, json, uuid
from concurrent.futures import ThreadPoolExecutor
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives import serialization, hashes
import httpx

API = "http://127.0.0.1:8120"
from backend.core import pool, scope

assert os.environ["DATABASE_URL"].endswith("/rollcall_test")


def fix(lat=45, acc=5):
    return dict(lat=lat, lon=10, accuracy=acc, at=time.time())


def b64(data):
    return base64.b64encode(data).decode()


# Reuse each sample login so this suite stays within the actual per-IP limit.
@cache
def client(identifier, code="westbridge"):
    cl = httpx.Client(base_url=API, trust_env=False, headers={"x-rollcall": "1"})
    assert cl.post(
        "/api/login", json=dict(identifier=identifier, code=code, sample=True)
    ).is_success
    return cl


def signing(s, key):
    pub = b64(
        key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
    )

    student = s.get("/api/home").json()["user"]["id"]

    reg = json.dumps({"register": student}, separators=(",", ":"))
    rs = decode_dss_signature(key.sign(reg.encode(), ec.ECDSA(hashes.SHA256())))
    msg = dict(
        key=pub, data=reg, signature=b64(b"".join(i.to_bytes(32, "big") for i in rs))
    )
    assert s.post("/api/register", json={**msg, "data": reg + " "}).status_code == 400
    assert s.post("/api/register", json=msg).is_success

    def sign(token, loc=None):
        data = json.dumps(
            dict(student=student, id=str(uuid.uuid4()), scanned=1, fix=loc, token=token)
        )
        pair = decode_dss_signature(key.sign(data.encode(), ec.ECDSA(hashes.SHA256())))
        return dict(
            data=data,
            key=pub,
            signature=b64(b"".join(i.to_bytes(32, "big") for i in pair)),
        )

    return sign


def simultaneous_fixture(home):
    # Exercise simultaneous independent QR windows in the isolated worker tests.
    with pool.connection() as c:
        scope(c,home["user"]["org"])
        c.execute("""update offerings set slot=date_trunc('hour',now() at time zone 'UTC')::time
                     where teacher=%s""",(home["user"]["id"],))


def test_flows():
    pool.open()
    f = client("cs101")
    h = client("cs101", "hill")
    s = client("2026001")
    other = client("2026001", "hill")
    t = client("2026002")
    key = ec.generate_private_key(ec.SECP256R1())
    sign = signing(s, key)
    foreign = signing(other, key)
    home = f.get("/api/home").json()
    simultaneous_fixture(home)
    courses = home["courses"]
    admin = client("admin")
    roster = "/api/roster/" + courses[0]["id"]
    body = dict(identifiers=["2026001", "2026001", "2026002"], operation="Remove")
    assert f.post(roster, json=body).status_code == 403
    assert s.post(roster, json=body).status_code == 403
    foreign_course = h.get("/api/home").json()["courses"][0]["id"]
    assert admin.post("/api/roster/" + foreign_course, json=body).status_code == 403
    assert admin.post(roster, json={**body, "identifiers":["2026001","unknown"]}).status_code == 422
    assert admin.post(roster, json=body).json()["changed"] == 2
    assert admin.post(roster, json=body).json()["changed"] == 0
    assert admin.post(roster, json={**body,"operation":"Enroll"}).json()["changed"] == 2
    assert f.post("/api/policy", json=home["user"]["policy"]).status_code == 403
    with ThreadPoolExecutor(4) as workers:
        ids = list(workers.map(lambda _: f.post("/api/start", json=dict(
            course=courses[0]["id"], fix=fix(), kind="Other", minutes=175
        )).json(), range(4)))
    assert len(set(ids)) == 1
    session = "/api/session/" + ids[0]
    active = f.get(session).json()
    assert active["kind"] == "Lecture" and active["policy"]["seconds"] == 5
    from datetime import datetime
    length = datetime.fromisoformat(active["ends"]) - datetime.fromisoformat(active["started"])
    assert abs(length.total_seconds() - 60 * home["user"]["policy"]["minutes"]) < 1
    assert f.post(session, json=dict(action="Extend")).status_code == 403
    assert set(active["rows"][0]) == {"name","identifier","student","status"}

    def start(n):
        b = dict(course=courses[n]["id"], minutes=5, fix=fix(), headcount=1 if n else None)
        assert h.post("/api/start", json=b).status_code == 403
        assert s.post("/api/start", json=b).status_code == 403
        path = "/api/session/" + f.post("/api/start", json=b).json()
        assert h.get(path).status_code == 403
        assert s.get(path).status_code == 403
        return path, f.get(path).json()["qr"]["token"]

    for invalid in [0, -1, 1.5, True, "2"]:
        assert f.post("/api/start", json=dict(course=courses[1]["id"], headcount=invalid)).status_code == 422
    path, token = start(0)

    def send(body, cl=s):
        for attempt in range(15):
            response = cl.post("/api/submit", json=body)
            if response.status_code != 202:
                return response
            assert response.json() == {"status": "Processing"}
            time.sleep(0.1)
        raise AssertionError("Worker did not drain")

    assert send(foreign(token, fix()), other).status_code == 403
    assert send(sign("x" + token, fix())).status_code == 400
    body = sign(token, fix())
    assert send({**body, "data": body["data"] + " "}).status_code == 400
    with ThreadPoolExecutor(8) as workers:
        assert all(
            r.json()["status"] == "Present" for r in workers.map(send, [body] * 12)
        )
    assert send(sign(token, fix())).status_code == 409
    assert sum(r["status"] == "Present" for r in f.get(path).json()["rows"]) == 1
    path2, token2 = start(1)
    assert send(sign(token2, fix(46))).json()["status"] == "Flagged"
    path3, token3 = start(2)
    assert send(sign(token3, fix(acc=900))).json()["status"] == "Pending verification"
    assert f.get(path2).json()["accepted_count"] == 0
    assert f.get(path3).json()["state"] == "Open"
    assert f.get(path).json()["accepted_count"] == 1
    assert f.get(path).json()["expected_count"] is None
    assert f.get(path).json()["state"] == "Open"
    path4, token4 = start(3)
    time.sleep(6.1)
    offline = sign(token4, fix())
    assert send(offline).status_code == 409
    assert f.post(path4, json=dict(action="Close")).is_success
    offline["offline"] = True
    for _ in range(2):
        assert send(offline).json()["status"] == "Pending verification"
    denied = dict(action="Manually approved", student=s.get("/api/home").json()["user"]["id"], reason="Test")
    assert f.post(path4, json=denied).status_code == 403
    correction = "/api/correct/" + path4.split("/")[-1]
    assert s.post(correction, json=dict(action="Request", reason="Private note")).is_success
    assert "Private note" not in f.get(path4).text
    assert admin.get(path4).json()["rows"][0]["reason"] == "Private note"
    assert admin.get("/api/home?view=Reviews").json()["sessions"][0]["id"] == path4.split("/")[-1]
    assert admin.post(
        path4,
        json=dict(
            action="Manually approved",
            student=s.get("/api/home").json()["user"]["id"],
            reason="In person",
        ),
    ).is_success
    assert f.post(path4, json=dict(action="Finalize")).status_code == 403
    assert admin.post(path4, json=dict(action="Finalize")).status_code == 409
    # Manual approval counts exactly once. A flagged scan alone cannot close a session.
    assert admin.post(path2, json=denied).is_success
    closed = f.get(path2).json()
    assert closed["state"] == "Closed" and closed["auto_closed"] and not closed["qr"]
    assert admin.post(path2, json=denied).is_success
    assert f.get(path2).json()["accepted_count"] == 1

    # A smaller target and a blank target both close from the worker, without UI polling.
    for course in courses:
        assert admin.post("/api/timetable/"+course["id"],json=dict(periods=[],revision=1)).is_success
    lesson = dict(teacher=home["user"]["id"],subject="Seminar",code="AT1",
                  room="A",section="A",campus="Main",department="CS",slot=time.strftime("%H:00",time.gmtime()),duration=60)
    assert admin.post("/api/courses", json=lesson).is_success
    cid = next(x["id"] for x in f.get("/api/home").json()["courses"] if x["code"] == "AT1")
    enroll_path = "/api/roster/" + cid
    pair = dict(operation="Enroll", identifiers=["2026001","2026002"])
    assert admin.post(enroll_path, json=pair).is_success
    for target in (1, None):
        if target is None:
            assert admin.post("/api/timetable/"+cid,json=dict(periods=[],revision=1)).is_success
            cid = admin.post("/api/courses", json={**lesson,"code":"AT2"}).json()
            assert admin.post("/api/roster/"+cid,json=dict(operation="Enroll",identifiers=["2026001"])).is_success
        session_id = f.post("/api/start", json=dict(course=cid, headcount=target, fix=fix())).json()
        url = "/api/session/" + session_id
        m = f.get(url).json()
        assert m["roster_size"] == (2 if target else 1)
        assert m["expected_count"] == target
        packet = sign(m["qr"]["token"], fix())
        assert send(packet).json()["status"] == "Present"
        assert send(packet).json()["status"] == "Present"
        m = f.get(url).json()
        assert m["state"] == "Closed" and m["auto_closed"] and m["qr"] is None
        assert m["accepted_count"] == 1

    from datetime import timedelta, timezone
    today = datetime.now(timezone.utc).date()
    term = dict(name="Current term", starts=str(today-timedelta(days=35)), ends=str(today), zone="UTC")
    assert f.post("/api/semesters", json=term).status_code == 403
    assert admin.post("/api/semesters", json={**term,"zone":"Invalid/Zone"}).status_code == 422
    sid = admin.post("/api/semesters", json=term).json()
    history = "/api/semesters/" + sid
    assert other.get(history).status_code == 403
    assert f.get(history).status_code == 403
    own = s.get(history).json()
    assert any(r["state"]=="Final" for r in own)
    assert any(r["id"]==session_id and r["status"]=="Present" for r in own)
    assert all(r["id"]!=session_id for r in t.get(history).json())
    shared = signing(t, key)
    assert send(shared(token4), t).status_code == 409
    assert (
        send(shared(f.get(path).json()["qr"]["token"], fix()), t).json()["status"]
        == "Flagged"
    )
    with pool.connection() as c:
        scope(c, home["user"]["org"])
        assert (
            c.execute("select count(distinct org) as n from members").fetchone()["n"]
            == 1
        )
        assert c.execute("select details from events where action='Review'").fetchone()


def test_onboarding():
    import pyotp, secrets

    pool.open()
    owner = client("owner", "platform")
    public = httpx.Client(base_url=API, trust_env=False, headers={"x-rollcall": "1"})
    assert public.get("/api/home").status_code == 401
    details = {
        "name": "Test Admin",
        "identifier": "admin",
        "password": secrets.token_hex(18),
        "role": "admin",
        "code": "demo-u",
        "university": "Test University",
    }
    result = owner.post("/api/schools", json=details)
    assert result.status_code == 200, result.text
    assert public.post("/api/login", json=details).status_code == 401
    details["otp"] = pyotp.TOTP(result.json()["secret"]).now()
    assert public.post("/api/login", json=details).is_success
    assert not public.get("/api/home").json()["sessions"]
    assert (
        public.post("/api/members", json={**details, "role": "console"}).status_code
        == 403
    )
    for role in ["student", "faculty"]:
        assert public.post(
            "/api/members", json={**details, "role": role, "identifier": role}
        ).is_success
    members = {m["role"]: m["id"] for m in public.get("/api/home").json()["members"]}
    course = dict(
        teacher=members["faculty"],
        subject="Math",
        code="MT",
        room="1",
        campus="North",
        section="A",
        department="Science",
        slot="14:00",
        duration=50,
    )
    assert public.post("/api/courses", json=course).is_success
    course_id = public.get("/api/home").json()["courses"][0]["id"]
    path = "/api/enroll/" + course_id + "/" + members["student"]
    assert public.post(path).is_success
    assert public.post(path).status_code == 409
    console = owner.get("/api/home").json()
    assert "members" not in console
    org = next(i["id"] for i in console["schools"] if i["code"] == "demo-u")
    assert owner.post("/api/schools/" + org).is_success
    assert public.get("/api/home").status_code == 401


def test_exchange():
    import io
    from openpyxl import Workbook, load_workbook

    pool.open()
    a = client("admin")
    book = Workbook()
    book.active.append(["identifier", "name", "role"])
    book.active.append(["S001", "Jane Smith", "student"])
    out = io.BytesIO()
    book.save(out)
    req = {"format": "xlsx", "data": b64(out.getvalue())}
    assert not a.post("/api/import", json=req).json()["saved"]
    req["commit"] = True
    assert a.post("/api/import", json=req).json()["saved"]
    assert a.post("/api/import", json=req).json()["errors"] == [[2, "Duplicate ID"]]
    home = a.get("/api/home").json()
    assert not next(m for m in home["members"] if m["identifier"] == "S001")["active"]
    for fmt in ["csv", "xlsx", "pdf"]:
        res = a.post(
            "/api/export", json=dict(ids=[home["sessions"][0]["id"]], format=fmt)
        )
        assert res.is_success
        if fmt == "xlsx":
            assert load_workbook(io.BytesIO(res.content)).active.max_row == 2
        elif fmt == "pdf":
            assert res.content.startswith(b"%PDF")
        else:
            assert b"Subject" in res.content
    assert (
        a.post(
            "/api/export", json=dict(ids=[str(uuid.uuid4())], format="csv")
        ).status_code
        == 403
    )


def test_pagination_and_receipt_privacy():
    f = client("cs101", "hill")
    data = f.get("/api/home").json()
    simultaneous_fixture(data)
    course = data["courses"][0]
    path = (
        "/api/session/"
        + f.post(
            "/api/start", json=dict(course=course["id"], minutes=5, fix=fix())
        ).json()
    )
    first = f.get(path + "?limit=10").json()
    second = f.get(path + "?limit=10&offset=10").json()
    assert len(first["rows"]) == 10 and first["more"]
    assert not {x["student"] for x in first["rows"]}.intersection(
        x["student"] for x in second["rows"]
    )
    assert len(f.get(path + "?search=2026001").json()["rows"]) == 1
    projection = f.get(path + "?limit=0").json()
    assert projection["rows"] == [] and projection["counts"] == {
        "Unmarked": course["size"]
    }
    s = client("2026002", "hill")
    sign = signing(s, ec.generate_private_key(ec.SECP256R1()))
    body = sign(f.get(path).json()["qr"]["token"], fix())
    assert s.post("/api/submit", json=body).status_code == 202
    lookup = {"id": json.loads(body["data"])["id"]}
    for _ in range(30):
        result = s.post("/api/receipt", json=lookup)
        if result.status_code == 200:
            break
        time.sleep(0.1)
    assert result.json()["record"]["status"] == "Present"
    assert f.post("/api/receipt", json=lookup).status_code == 404
    assert (
        client("2026001", "hill").post("/api/receipt", json=lookup).status_code == 404
    )
    assert (
        client("2026001", "westbridge").post("/api/receipt", json=lookup).status_code
        == 404
    )
    assert s.post("/internal/intake", json=[]).status_code == 403
    assert f.post(path, json={"action": "Close"}).is_success


def test_admin_timetable():
    from datetime import datetime, timezone, timedelta
    from zoneinfo import ZoneInfo

    admin, teacher, student = (
        client("admin", "hill"),
        client("cs101", "hill"),
        client("2026001", "hill"),
    )
    other = client("admin")
    zone = "Asia/Kolkata"
    local = datetime.now(timezone.utc).astimezone(ZoneInfo(zone))
    weekday = local.isoweekday()
    hours = dict(days=[weekday], slot=local.strftime("%H:00"), duration=60)
    for denied in teacher, student:
        assert (
            denied.post("/api/timetable-zone", json={"zone": zone}).status_code == 403
        )
    assert (
        admin.post("/api/timetable-zone", json={"zone": "Unknown/Test"}).status_code
        == 422
    )
    assert admin.post("/api/timetable-zone", json={"zone": zone}).is_success
    courses = admin.get("/api/home").json()["courses"]
    for course in courses:
        assert admin.post(
            "/api/timetable/" + course["id"],
            json=dict(periods=[], revision=course["revision"]),
        ).is_success
    course = courses[-1]
    cid = course["id"]
    path = "/api/timetable/" + cid
    update = dict(periods=[hours], revision=2)
    for denied in teacher, student, other:
        assert denied.post(path, json=update).status_code == 403
    assert (
        admin.post(path, json={**update, "periods": [hours, hours]}).status_code == 409
    )
    assert (
        admin.post(
            path, json={**update, "periods": [{**hours, "days": [9]}]}
        ).status_code
        == 422
    )
    assert admin.post(path, json=update).is_success
    assert admin.post(path, json=update).status_code == 409
    assert (
        admin.post("/api/timetable/" + courses[0]["id"], json=update).status_code == 409
    )
    today = teacher.get("/api/today").json()
    assert today["date"] == str(local.date()) and today["zone"] == zone
    assert len(today["rows"]) == 1
    row = today["rows"][0]
    assert row["id"] == cid and row["phase"] == "Now"
    assert student.get("/api/today").json()["rows"] == [row]
    body = dict(
        course=cid, scheduled_for=row["scheduled_for"], revision=row["revision"]
    )
    assert teacher.post("/api/start", json={**body, "revision": 1}).status_code == 409
    assert (
        teacher.post(
            "/api/start", json={**body, "scheduled_for": str(local - timedelta(days=1))}
        ).status_code
        == 409
    )
    assert student.post("/api/start", json=body).status_code == 403
    assert (
        teacher.post("/api/start", json=dict(course=courses[0]["id"])).status_code
        == 409
    )
    assert admin.post(
        path, json=dict(periods=[{**hours, "days": [weekday % 7 + 1]}], revision=3)
    ).is_success
    plan = teacher.get("/api/today").json()
    assert not plan["rows"] and plan["next"]["date"] == str(
        local.date() + timedelta(days=1)
    )
    assert teacher.post("/api/start", json={"course": cid}).status_code == 409
    term = dict(
        name="Earlier",
        starts=str(local.date() - timedelta(days=30)),
        ends=str(local.date() - timedelta(days=1)),
        zone=zone,
    )
    semester = admin.post("/api/semesters", json=term).json()
    assert admin.post(
        path, json={**update, "semester": semester, "revision": 4}
    ).is_success
    assert not teacher.get("/api/today").json()["rows"]
    assert admin.post(path, json={**update, "revision": 5}).is_success
    mid = teacher.post("/api/start", json={**body, "revision": 6}).json()
    assert teacher.get("/api/today").json()["rows"][0]["meeting"] == mid
    assert admin.post(path, json=dict(periods=[], revision=6)).is_success
    assert teacher.get("/api/today").json()["rows"][0]["meeting"] == mid
    assert not student.get("/api/today").json()["rows"]
    assert admin.post(path, json={**update, "revision": 7}).is_success
    assert teacher.post("/api/session/" + mid, json={"action": "Close"}).is_success
    assert teacher.get("/api/today").json()["rows"][0]["phase"] == "Recorded"
    assert teacher.post("/api/start", json=dict(course=cid)).status_code == 409
