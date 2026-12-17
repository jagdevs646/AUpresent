from fastapi import FastAPI, Request, Response, Depends
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import asyncio
import os
from datetime import datetime, timezone
import asyncpg
from fastapi import Query
from fastapi.concurrency import run_in_threadpool
from psycopg_pool import PoolTimeout
from .intake import accept, Entry, authenticate_batch
from .drain import worker
from .traffic import Traffic
from .hosted import prepare, progress
from psycopg.errors import UniqueViolation, ForeignKeyViolation
from uuid import UUID
from pydantic import BaseModel, Field
from argon2.exceptions import VerifyMismatchError
import pyotp
from .core import (
    pool,
    demo,
    hosted,
    time,
    scope,
    hasher,
    secrets,
    require,
    digest,
    derive,
    unseal,
    seal,
    audit,
    HTTPException,
)
from .verification import Fix, challenge, Submission, proof


@asynccontextmanager
async def lifespan(app):
    if hosted:
        yield
        return
    pool.open()
    state = app.state
    state.slots = asyncio.Semaphore(10)
    state.admissions = asyncio.Semaphore(12)
    state.traffic = Traffic(derive("traffic:" + pool.conninfo).hex()[:24])
    state.intake = await asyncpg.create_pool(
        pool.conninfo, min_size=2, max_size=6, command_timeout=10
    )
    state.background = await asyncpg.create_pool(
        pool.conninfo, min_size=1, max_size=2, command_timeout=15
    )
    task = asyncio.create_task(worker(state.background))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await state.background.close()
        await state.intake.close()
        await state.traffic.redis.aclose()
        pool.close()


app = FastAPI(title="Rollcall", lifespan=lifespan)


@app.middleware("http")
async def guard(req: Request, call):
    path = req.url.path
    private = path == "/internal/intake"
    if req.method != "GET" and req.headers.get("x-rollcall") != "1":
        return JSONResponse({"detail": "Client header required"}, 403)
    maximum = 1048576 if private else 65536
    size = req.headers.get("content-length", "0")
    if not size.isdecimal() or len(size) > 10 or int(size) > maximum:
        return JSONResponse({"detail": "Too large"}, 413)
    if req.method == "POST":
        if len(await req.body()) > maximum:
            return JSONResponse({"detail": "Too large"}, 413)
        req.state.arrival = datetime.now(timezone.utc)
    if hosted:
        await prepare(app.state)
    # Never put a lecture hall's attendance submissions in one IP bucket.
    if not private:
        ip = req.client.host if req.client else "unknown"
        if hosted:
            ip = req.headers.get("x-vercel-forwarded-for", ip).split(",")[0]
        token = digest(req.cookies.get("session", ""))
        if path in ("/api/login", "/api/leads"):
            key, cap = "login:" + ip, 15
        elif path == "/api/submit":
            key, cap = "submit:" + ip, 30000
        elif path == "/api/config":
            key, cap = "config:" + ip, 3000
        else:
            key, cap = "general:" + token, 3000
        if (await app.state.traffic.counts([key]))[0] > cap:
            return JSONResponse(
                {"detail": "Slow down and retry shortly"},
                429,
                headers={"Retry-After": "5"},
            )
    res = await call(req)
    res.headers["Cache-Control"] = "no-store"
    res.headers["X-Content-Type-Options"] = "nosniff"
    return res


@app.exception_handler(UniqueViolation)
@app.exception_handler(ForeignKeyViolation)
def conflict(req, exc):
    return JSONResponse({"detail": "Conflicting or unknown record"}, 409)


@app.exception_handler(422)
def invalid(req, exc):
    return JSONResponse({"detail": "Check all fields and try again"}, 422)


from fastapi.exceptions import RequestValidationError

app.add_exception_handler(RequestValidationError, invalid)


async def slot():
    # Acquire a permit without occupying an AnyIO worker. Release after auth teardown.
    async with app.state.slots:
        yield


@app.exception_handler(PoolTimeout)
@app.exception_handler(asyncpg.PostgresConnectionError)
@app.exception_handler(TimeoutError)
def unavailable(req, exc):
    return JSONResponse(
        {"detail": "Service busy. Retry the same request."},
        503,
        headers={"Retry-After": "3"},
    )


def auth(request: Request, permit=Depends(slot)):
    with pool.connection() as c:
        token = digest(request.cookies.get("session", ""))
        l = c.execute(
            "select * from logins where token=%s and expires>now()", (token,)
        ).fetchone()
        require(l, "Sign in to continue", 401)
        scope(c, l["org"])
        u = c.execute(
            "select m.id,m.org,m.name,m.identifier,m.role,i.name as university,i.code,i.policy from members m join institutions i on i.id=m.org where m.id=%s and m.active and i.active",
            (l["member"],),
        ).fetchone()
        require(u, "Account unavailable", 401)
        yield c, u


class Login(BaseModel):
    code: str = Field(max_length=60)
    identifier: str = Field(max_length=100)
    password: str = Field(default="", max_length=256)
    otp: str = ""
    sample: bool = False


@app.get("/api/config")
def config():
    return {"demo": demo}


@app.post("/api/login")
def login(body: Login, response: Response):
    with pool.connection() as c:
        i = c.execute(
            "select id from institutions where code=%s and active", (body.code,)
        ).fetchone()
        require(i, "Check sign-in details", 401)
        scope(c, i["id"])
        m = c.execute(
            "select * from members where identifier=%s and active", (body.identifier,)
        ).fetchone()
        valid = False
        if m:
            if (
                demo
                and body.sample
                and (body.code, body.identifier)
                in {
                    (o, a)
                    for o in ("westbridge", "hill")
                    for a in ("cs101", "admin", "2026001", "2026002")
                }
                | {("platform", "owner")}
            ):
                valid = True
            elif not body.sample:
                try:
                    valid = hasher.verify(m["password"], body.password) and (
                        m["role"] not in ["admin", "console"]
                        or (m["mfa"] and pyotp.TOTP(unseal(m["mfa"])).verify(body.otp))
                    )
                except VerifyMismatchError:
                    pass
        if not valid:
            audit(c, m or {"org": i["id"]}, "Sign-in failed")
            c.commit()
            raise HTTPException(401, "Check sign-in details")
        token = secrets.token_urlsafe(40)
        c.execute(
            "insert into logins values(%s,%s,%s,now()+interval '8 hours')",
            (digest(token), m["org"], m["id"]),
        )
        audit(c, m, "Signed in")
        response.set_cookie(
            "session",
            token,
            max_age=28800,
            secure=not demo,
            httponly=True,
            samesite="strict",
        )
        return m["role"]


@app.post("/api/logout")
def logout(response: Response, db=Depends(auth)):
    c, u = db
    c.execute("delete from logins where member=%s", (u["id"],))
    response.delete_cookie("session")
    audit(c, u, "Signed out all sessions")


class Lead(BaseModel):
    email: str = Field(pattern=r"^[^@ ]+@[^@ ]+\.[^@ ]+$", max_length=200)
    institution: str = Field(min_length=2, max_length=120)


@app.post("/api/leads")
def lead(b: Lead):
    with pool.connection() as c:
        c.execute(
            "insert into leads(email,institution) values(%s,%s)",
            (b.email, b.institution),
        )


@app.get("/api/home")
def home(db=Depends(auth)):
    c, u = db
    if u["role"] == "console":
        return dict(
            user=u,
            schools=c.execute(
                "select id,code,name,active,plan from institutions where code!='platform' order by name"
            ).fetchall(),
            leads=c.execute(
                "select * from leads order by created desc limit 50"
            ).fetchall(),
        )
    args = (u["role"], u["id"], u["role"], u["id"])
    courses = c.execute(
        """select o.*,(select count(*) from enrollment e where e.course=o.id) as size from offerings o
 where (%s!='faculty' or teacher=%s) and (%s!='student' or exists(select from enrollment where course=o.id and student=%s)) order by slot""",
        args,
    ).fetchall()
    sessions = c.execute(
        """select m.id,m.course,m.started,m.ends,m.state,m.kind,o.subject,o.code,o.room,
 count(*) as total,count(*) filter(where r.status in ('Present','Late','Manually approved')) as attended,
 count(*) filter(where r.status in ('Processing','Pending verification','Flagged') or x.state='Requested') as pending,
 count(*) filter(where r.status='Late') as late,
 case when %s='student' then min(r.status) end as status,min(x.state) as correction
 from meetings m join offerings o on o.id=m.course join records r on r.meeting=m.id left join corrections x using(meeting,student)
 where (%s!='faculty' or o.teacher=%s) and (%s!='student' or r.student=%s)
 group by m.id,o.id order by m.started desc limit 300""",
        (u["role"], *args),
    ).fetchall()
    for s in sessions:
        if s["status"] == "Unmarked" and s["state"] == "Final":
            s["status"] = "Absent"
    members = (
        c.execute(
            "select id,name,identifier,role,active from members order by name"
        ).fetchall()
        if u["role"] == "admin"
        else []
    )
    devices = c.execute(
        "select d.member,m.name,d.key,d.trusted,d.created from devices d join members m on d.member=m.id where %s='admin' or member=%s",
        (u["role"], u["id"]),
    ).fetchall()
    return dict(
        user=u, courses=courses, sessions=sessions, members=members, devices=devices
    )


class Policy(BaseModel):
    seconds: int = Field(ge=5, le=60)
    radius: int = Field(ge=5, le=500)
    minutes: int = Field(ge=1, le=180)
    sync: int = Field(ge=0, le=1440)
    minimum: int = Field(ge=1, le=100)
    late: int = Field(ge=1, le=180)


@app.post("/api/policy")
def policy(b: Policy, db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin")
    c.execute(
        "update institutions set policy=%s where id=%s", (b.model_dump_json(), u["org"])
    )
    audit(c, u, "Policy updated", u["policy"], b.model_dump())


class Account(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    identifier: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=12, max_length=128)
    role: str


class School(Account):
    code: str = Field(pattern="^[a-z0-9-]{2,32}$")
    university: str = Field(min_length=2, max_length=120)


def account(c, org, b, role, mfa=None):
    return c.execute(
        "insert into members(org,name,identifier,password,role,mfa) values(%s,%s,%s,%s,%s,%s) returning id",
        (org, b.name, b.identifier, hasher.hash(b.password), role, mfa),
    ).fetchone()["id"]


@app.post("/api/schools")
def onboard(b: School, db=Depends(auth)):
    c, u = db
    require(u["role"] == "console")
    org = c.execute(
        "insert into institutions(name,code) values(%s,%s) returning id",
        (b.university, b.code),
    ).fetchone()["id"]
    audit(c, u, "Institution created", org)
    scope(c, org)
    secret = pyotp.random_base32()
    account(c, org, b, "admin", seal(secret))
    return {"secret": secret}


@app.post("/api/schools/{id}")
def toggle(id: UUID, db=Depends(auth)):
    c, u = db
    require(u["role"] == "console" and id != u["org"])
    c.execute("update institutions set active=not active where id=%s", (id,))
    c.execute("delete from logins where org=%s", (id,))
    audit(c, u, "Changed subscription status", id)


@app.post("/api/members")
def add(b: Account, db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin" and b.role in ("faculty", "student"))
    audit(c, u, "Member created", account(c, u["org"], b, b.role))


@app.post("/api/members/{id}")
def toggle_member(id: UUID, db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin")
    require(
        c.execute(
            "update members set active=not active where id=%s and role in ('faculty','student') returning id",
            (id,),
        ).fetchone()
    )
    c.execute("delete from logins where member=%s", (id,))
    audit(c, u, "Changed member status", id)


from datetime import time as Slot


class Course(BaseModel):
    teacher: UUID
    subject: str
    code: str
    room: str
    campus: str
    section: str
    department: str
    slot: Slot
    duration: int = Field(ge=1, le=360)


def member(c, id, role):
    require(
        c.execute(
            "select id from members where id=%s and role=%s and active", (id, role)
        ).fetchone()
    )


@app.post("/api/courses")
def course(b: Course, db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin")
    member(c, b.teacher, "faculty")
    c.execute(
        "insert into offerings(org,teacher,subject,code,room,campus,section,department,slot,duration) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (u["org"], *b.model_dump().values()),
    )
    audit(c, u, "Offering created", b.code)


@app.post("/api/enroll/{course}/{student}")
def enroll(course: UUID, student: UUID, db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin")
    member(c, student, "student")
    c.execute("insert into enrollment values(%s,%s,%s)", (u["org"], course, student))
    audit(c, u, "Enrolled", course, student)


class Start(BaseModel):
    course: UUID
    fix: Fix | None = None
    kind: str = Field(default="Lecture", max_length=50)
    minutes: int = Field(ge=1, le=180)


@app.post("/api/start")
def start(b: Start, db=Depends(auth)):
    c, u = db
    require(
        u["role"] == "faculty"
        and c.execute(
            "select id from offerings where id=%s and teacher=%s", (b.course, u["id"])
        ).fetchone()
    )
    c.execute(
        "update meetings set state='Closed' where course=%s and state in ('Open','Paused') and ends<=now()",
        (b.course,),
    )
    mid = c.execute(
        """insert into meetings(org,course,ends,policy,fix,kind) select id,%s,clock_timestamp()+%s*interval '1 minute',policy,%s,%s from institutions where id=%s returning id""",
        (
            b.course,
            b.minutes,
            seal(b.fix.model_dump()) if b.fix else None,
            b.kind,
            u["org"],
        ),
    ).fetchone()["id"]
    require(
        c.execute(
            "insert into records(org,meeting,student) select e.org,%s,student from enrollment e join members m on m.id=e.student where e.course=%s and active",
            (mid, b.course),
        ).rowcount,
        "Enroll students before starting",
        409,
    )
    audit(c, u, "Session started", mid)
    return mid


def meeting(c, u, id, lock=False):
    require(u["role"] in ("admin", "faculty"))
    m = c.execute(
        """select m.*,o.subject,o.room,o.code,o.section,clock_timestamp() as server from meetings m join offerings o on o.id=m.course where m.id=%s and (%s='admin' or teacher=%s)"""
        + (" for update of m" if lock else ""),
        (id, u["role"], u["id"]),
    ).fetchone()
    require(m)
    return m


def page(c, u, id, offset, limit, search):
    m = meeting(c, u, id)
    m["located"] = bool(m.pop("fix"))
    rows = []
    if limit:
        rows = c.execute(
            """select r.*,p.name,p.identifier,x.reason,x.state as correction
          from records r join members p on p.id=r.student left join corrections x using(meeting,student)
          where meeting=%s and (%s='' or strpos(lower(concat_ws(' ',p.name,p.identifier,p.id,r.status,r.risk,r.device,r.location)),lower(%s))>0)
          order by p.identifier limit %s offset %s""",
            (id, search, search, limit + 1, offset),
        ).fetchall()
    return dict(
        **m,
        rows=rows[:limit],
        more=len(rows) > limit,
        qr=challenge(m)
        if m["state"] == "Open" and m["ends"] > m["server"] and u["role"] == "faculty"
        else None,
    )


@app.get("/api/session/{id}")
async def roster(
    id: UUID,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=0, le=100),
    search: str = Query("", max_length=120),
    db=Depends(auth),
):
    c, u = db
    data = await run_in_threadpool(page, c, u, id, offset, limit, search)
    if hosted:
        await progress(app.state, u["org"])
    data["counts"] = await app.state.traffic.summary(app.state.background, u["org"], id)
    return data


class Action(BaseModel):
    action: str
    reason: str = Field(default="", max_length=500)
    student: UUID | None = None


@app.post("/api/session/{id}")
def change(id: UUID, b: Action, db=Depends(auth)):
    c, u = db
    m = meeting(c, u, id, True)
    a = b.action
    state = m["state"]
    if b.student:
        require(
            a in ("Manually approved", "Rejected", "Excused", "Decline correction")
            and b.reason.strip()
        )
        r = c.execute(
            "select status from records where meeting=%s and student=%s for update",
            (id, b.student),
        ).fetchone()
        require(r)
        require(
            r["status"] != "Processing", "Wait for this scan to finish processing", 409
        )
        corrected = c.execute(
            "update corrections set state=%s where meeting=%s and student=%s and state='Requested'",
            ("Declined" if a == "Decline correction" else "Resolved", id, b.student),
        ).rowcount
        require(
            (state != "Final" and a != "Decline correction") or corrected,
            "Finalized records require an open correction",
            409,
        )
        if a != "Decline correction":
            c.execute(
                "update records set status=%s,updated=now() where meeting=%s and student=%s",
                (a, id, b.student),
            )
        audit(c, u, "Review", id, b.student, r["status"], a, b.reason)
        return
    require(
        a
        in {
            "Open": ["Pause", "Extend", "Close"],
            "Paused": ["Resume", "Close"],
            "Closed": ["Reopen", "Finalize"],
            "Final": [],
        }[state],
        "Invalid transition",
        409,
    )
    if a == "Reopen":
        require(b.reason.strip(), "Reason required", 422)
    if a == "Finalize":
        require(
            (m["server"] - m["ends"]).total_seconds() >= m["policy"]["sync"] * 60,
            "Offline synchronization window is still open",
            409,
        )
        require(
            not c.execute(
                "select 1 from records where meeting=%s and status in ('Processing','Pending verification','Flagged')",
                (id,),
            ).fetchone(),
            "Resolve all reviews first",
            409,
        )
        c.execute(
            "update records set status='Absent',updated=now() where meeting=%s and status='Unmarked'",
            (id,),
        )
    target = {
        "Pause": "Paused",
        "Extend": "Open",
        "Resume": "Open",
        "Close": "Closed",
        "Reopen": "Open",
        "Finalize": "Final",
    }[a]
    c.execute(
        """update meetings set state=%s,ends=case when %s='Close' then least(ends,now()) when %s in ('Extend','Reopen') then greatest(ends,now())+interval '5 minutes' else ends end where id=%s""",
        (target, a, a, id),
    )
    audit(c, u, a, id, state, target, b.reason)


@app.post("/api/correct/{id}")
def correct(id: UUID, b: Action, db=Depends(auth)):
    c, u = db
    require(u["role"] == "student" and b.reason.strip())
    c.execute(
        "insert into corrections(org,meeting,student,reason) values(%s,%s,%s,%s)",
        (u["org"], id, u["id"], b.reason),
    )
    audit(c, u, "Correction requested", id)


class Device(BaseModel):
    key: str = Field(max_length=150)


@app.post("/api/register")
def register(b: Submission, db=Depends(auth)):
    c, u = db
    proof(b)
    import json

    require(b.data == json.dumps({"register": str(u["id"])}, separators=(",", ":")))
    require(u["role"] == "student")
    c.execute("select id from members where id=%s for update", (u["id"],))
    first = not c.execute(
        "select 1 from devices where member=%s", (u["id"],)
    ).fetchone()
    if c.execute(
        "insert into devices(org,member,key,trusted) values(%s,%s,%s,%s) on conflict do nothing",
        (u["org"], u["id"], b.key, first),
    ).rowcount:
        audit(c, u, "Installation registered", digest(b.key), first)
    return c.execute(
        "select trusted from devices where member=%s and key=%s", (u["id"], b.key)
    ).fetchone()


@app.post("/api/trust/{id}")
def trust(id: UUID, b: Device, db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin")
    require(
        c.execute(
            "update devices set trusted=not trusted where member=%s and key=%s",
            (id, b.key),
        ).rowcount
    )
    audit(c, u, "Device trust changed", id, digest(b.key))


@app.post("/internal/intake", include_in_schema=False)
async def batch(request: Request):
    entries = authenticate_batch(
        await request.body(), request.headers.get("x-ingress", "")
    )
    async with app.state.admissions:
        return await accept(app.state, entries)


class Receipt(BaseModel):
    id: UUID


@app.post("/api/receipt")
async def receipt(b: Receipt, request: Request, response: Response):
    entry = Entry(
        digest(request.cookies.get("session", "")),
        request.state.arrival,
        None,
        lookup=b.id,
    )
    async with app.state.admissions:
        ((response.status_code, result),) = await accept(app.state, [entry])
        if hosted and response.status_code == 202:
            await progress(app.state, entry.org)
    return result


@app.post("/api/submit")
async def submit(b: Submission, request: Request):
    entry = Entry(digest(request.cookies.get("session", "")), request.state.arrival, b)
    async with app.state.admissions:
        ((code, result),) = await accept(app.state, [entry])
        if hosted and code == 202:
            await progress(app.state, entry.org)
    return JSONResponse(result, status_code=code)


@app.get("/api/audit")
def events(db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin")
    return c.execute(
        "select seq,actor,action,details,created,mac from events order by seq desc limit 200"
    ).fetchall()


from .exchange import Upload, Export, render, read_upload, validate


@app.post("/api/import")
def bulk(b: Upload, db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin")
    rows = read_upload(b)
    identifiers = [r[0].strip() for r in rows if r and isinstance(r[0], str)]
    clean, errors = validate(
        rows,
        {
            m["identifier"]
            for m in c.execute(
                "select identifier from members where identifier=any(%s)",
                (identifiers,),
            )
        },
    )
    if b.commit and not errors:
        # No initial password is shared or issued. Admin must set one for each account.
        disabled = hasher.hash(secrets.token_urlsafe(48))
        with c.cursor() as cur:
            cur.executemany(
                "insert into members(org,identifier,name,role,password,active) values(%s,%s,%s,%s,%s,false)",
                [(u["org"], *r, disabled) for r in clean],
            )
        audit(c, u, "Imported disabled accounts", [r[0] for r in clean])
    return dict(
        count=len(clean),
        errors=errors,
        preview=clean[:5],
        saved=b.commit and not errors,
    )


class Reset(BaseModel):
    password: str = Field(min_length=12, max_length=128)


@app.post("/api/password/{id}")
def reset(id: UUID, b: Reset, db=Depends(auth)):
    c, u = db
    require(u["role"] == "admin")
    require(
        c.execute(
            "update members set password=%s where id=%s and role in ('student','faculty')",
            (hasher.hash(b.password), id),
        ).rowcount
    )
    c.execute("delete from logins where member=%s", (id,))
    audit(c, u, "Password reset", id)


@app.post("/api/export")
def export(b: Export, db=Depends(auth)):
    c, u = db
    require(u["role"] != "console")
    allowed = set(b.ids)
    rows = [s for s in home(db)["sessions"] if s["id"] in allowed]
    require(len(rows) == len(allowed))
    audit(c, u, "Attendance export", b.format, b.ids)
    return render(rows, b.format)
