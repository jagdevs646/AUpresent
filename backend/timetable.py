"""Resolve weekly classes using institution wall time and server instants."""

from datetime import date, datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, model_validator
from uuid import UUID

from .core import require


class Period(BaseModel):
    days: list[int] = Field(min_length=1, max_length=7)
    slot: time
    duration: int = Field(ge=1, le=360)

    @model_validator(mode="after")
    def validate_period(self):
        if len(set(self.days)) != len(self.days) or not set(self.days) <= set(
            range(1, 8)
        ):
            raise ValueError("Choose distinct weekdays")
        if (
            self.slot.tzinfo
            or self.slot.second
            or self.slot.microsecond
            or minutes(self.slot) + self.duration > 1440
        ):
            raise ValueError("Use whole minutes within one teaching day")
        return self


class Timetable(BaseModel):
    periods: list[Period] = Field(max_length=32)
    semester: UUID | None = None
    revision: int = Field(ge=1)


def minutes(t):
    return t.hour * 60 + t.minute


def periods(course):
    if course["periods"] is not None:
        return course["periods"]
    return [
        dict(
            days=list(range(1, 8)),
            slot=course["slot"].isoformat(),
            duration=course["duration"],
        )
    ]


def check_zone(name):
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        require(False, "Choose a valid time zone such as Asia/Kolkata", 422)


def validate(c, teacher, periods_in, semester, course=None):
    # Serialize edits across different courses for the same teacher.
    require(
        c.execute(
            "select id from members where id=%s and role='faculty' and active for update",
            (teacher,),
        ).fetchone()
    )
    first, last = date.min, date.max
    if semester:
        term = c.execute(
            "select starts,ends from semesters where id=%s", (semester,)
        ).fetchone()
        require(term)
        first, last = term["starts"], term["ends"]
    others = c.execute(
        """select o.id,o.slot,o.duration,o.periods,o.subject,s.starts,s.ends
        from offerings o left join semesters s on s.id=o.semester
        where o.teacher=%s and o.id is distinct from %s""",
        (teacher, course),
    ).fetchall()
    existing = []
    for other in others:
        begin = max(first, other["starts"] or date.min)
        end = min(last, other["ends"] or date.max)
        if begin > end:
            continue
        days = {
            (begin.weekday() + d) % 7 + 1 for d in range(min(7, (end - begin).days + 1))
        }
        for p in periods(other):
            start = minutes(time.fromisoformat(p["slot"]))
            existing.append(
                (
                    days.intersection(p["days"]),
                    start,
                    start + p["duration"],
                    other["subject"],
                )
            )
    for p in periods_in:
        start = minutes(p.slot)
        end = start + p.duration
        for days, a, b, name in existing:
            require(
                not (days.intersection(p.days) and start < b and end > a),
                f"Teaching time overlaps {name}. Choose another time.",
                409,
            )
        existing.append((set(p.days), start, end, "another period in this class"))


def occurrence(course, period, day, zone):
    if day.isoweekday() not in period["days"]:
        return
    if course.get("starts") and not course["starts"] <= day <= course["ends"]:
        return
    wall = datetime.combine(day, time.fromisoformat(period["slot"]))
    start = wall.replace(tzinfo=zone).astimezone(timezone.utc)
    # Skip nonexistent local start times during a spring-forward transition.
    if start.astimezone(zone).replace(tzinfo=None) != wall:
        return
    finish = wall + timedelta(minutes=period["duration"])
    end = finish.replace(tzinfo=zone).astimezone(timezone.utc)
    return dict(
        id=course["id"],
        subject=course["subject"],
        code=course["code"],
        section=course["section"],
        room=course["room"],
        kind=course["kind"],
        revision=course["revision"],
        slot=period["slot"][:5],
        until=finish.strftime("%H:%M"),
        duration=period["duration"],
        scheduled_for=start,
        finish=end,
        date=day,
    )


def schedule(c, u, courses):
    stamp = c.execute(
        "select clock_timestamp() as instant,timetable_zone from institutions where id=%s",
        (u["org"],),
    ).fetchone()
    now = stamp["instant"]
    zone = check_zone(stamp["timetable_zone"])
    today = now.astimezone(zone).date()
    tomorrow = today + timedelta(days=1)
    refresh = datetime.combine(tomorrow, time(), zone).astimezone(timezone.utc)
    tracking = {}
    if u["role"] == "faculty":
        meetings = c.execute(
            """select m.id,m.course,m.state,m.started,m.ends,m.scheduled_for from meetings m
            join offerings o on o.id=m.course where o.teacher=%s and (m.scheduled_for >= %s
            or (m.state in ('Open','Paused') and m.ends>%s))""",
            (u["id"], datetime.combine(today, time(), zone), now),
        ).fetchall()
        tracking = {(m["course"], m["scheduled_for"]): m for m in meetings}
    rows = []
    upcoming = []
    for course in courses:
        for p in periods(course):
            row = occurrence(course, p, today, zone)
            if row:
                start, end = row["scheduled_for"], row["finish"]
                row["phase"] = (
                    "Upcoming" if now < start else "Now" if now < end else "Ended"
                )
                if now < end:
                    refresh = min(refresh, start if now < start else end)
                meeting = tracking.get((course["id"], start))
                if meeting:
                    row["meeting"] = meeting["id"]
                    row["phase"] = "Recorded"
                    if meeting["state"] in ("Open", "Paused") and meeting["ends"] > now:
                        row["phase"] = (
                            "Live" if meeting["state"] == "Open" else "Paused"
                        )
                        refresh = min(refresh, meeting["ends"])
                rows.append(row)
                if start > now:
                    upcoming.append(row)
                    continue
            first = max(tomorrow, course.get("starts") or tomorrow)
            if course.get("ends") and first > course["ends"]:
                continue
            offset = min((d - first.isoweekday()) % 7 for d in p["days"])
            future = occurrence(course, p, first + timedelta(days=offset), zone)
            if future:
                upcoming.append(future)
    # An admin can move a period or reopen an older register. Keep access
    # to those live sessions even when their original slot is off the timetable.
    attached = {r["meeting"] for r in rows if "meeting" in r}
    by_course = {course["id"]: course for course in courses}
    for m in tracking.values():
        course = by_course.get(m["course"])
        if (
            not course
            or m["id"] in attached
            or m["ends"] <= now
            or m["state"] not in ("Open", "Paused")
        ):
            continue
        refresh = min(refresh, m["ends"])
        rows.append(
            dict(
                id=course["id"],
                subject=course["subject"],
                code=course["code"],
                section=course["section"],
                room=course["room"],
                kind=course["kind"],
                scheduled_for=m["scheduled_for"] or m["started"],
                meeting=m["id"],
                slot=m["started"].astimezone(zone).strftime("%H:%M"),
                until=m["ends"].astimezone(zone).strftime("%H:%M"),
                phase="Paused" if m["state"] == "Paused" else "Live",
            )
        )
    rows.sort(key=lambda r: r["scheduled_for"])
    return dict(
        zone=zone.key,
        date=today,
        rows=rows,
        next=min(upcoming, key=lambda r: r["scheduled_for"], default=None),
        refresh_seconds=max(1, (refresh - now).total_seconds()),
    )
