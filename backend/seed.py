from .core import demo, pool, scope, hasher, secrets


def seed():
    assert demo
    with pool, pool.connection() as c:
        for code, name in [
            ("westbridge", "Westbridge University"),
            ("hill", "Hill College"),
            ("platform", "Rollcall"),
        ]:
            row = c.execute(
                "insert into institutions(code,name) values(%s,%s) on conflict do nothing returning id",
                (code, name),
            ).fetchone()
            if not row:
                continue
            org = row["id"]
            scope(c, org)
            password = hasher.hash(secrets.token_hex(32))

            def person(identifier, name, role):
                return c.execute(
                    "insert into members(org,identifier,name,role,password) values(%s,%s,%s,%s,%s) returning id",
                    (org, identifier, name, role, password),
                ).fetchone()["id"]

            if code == "platform":
                person("owner", "Alex Morgan", "console")
                continue
            faculty = person("cs101", "Amelia Chen", "faculty")
            person("admin", "Jordan Reed", "admin")
            students = [
                person(
                    str(2026001 + i),
                    [
                        "Noah",
                        "Sofia",
                        "Oliver",
                        "Maya",
                        "Leo",
                        "Amara",
                        "Ethan",
                        "Zoe",
                        "Kai",
                        "Ava",
                        "Liam",
                        "Chloe",
                    ][i % 12]
                    + " "
                    + ["Patel", "Walker", "Kim", "Ali", "Garcia", "Davis"][i // 12],
                    "student",
                )
                for i in range(64)
            ]
            # Always include one current period in the local, fictional demo.
            hour = c.execute(
                "select extract(hour from now() at time zone 'UTC')::int as hour"
            ).fetchone()["hour"]
            for j, (subject, number, room, size) in enumerate(
                [
                    ("Data Structures", "CS 201", "Room 302", 48),
                    ("Database Systems", "CS 305", "Lab 204", 36),
                    ("Computer Networks", "CS 310", "Room 105", 52),
                    ("Operating Systems", "CS 302", "Hall B", 42),
                ]
            ):
                slot = f"{(hour + j * 2) % 24:02}:00"
                course = c.execute(
                    "insert into offerings(org,teacher,subject,code,room,section,department,campus,slot,duration) values(%s,%s,%s,%s,%s,%s,'Computer Science','Main Campus',%s,60) returning id",
                    (org, faculty, subject, number, room, chr(65 + j), slot),
                ).fetchone()["id"]
                with c.cursor() as cur:
                    cur.executemany(
                        "insert into enrollment values(%s,%s,%s)",
                        [(org, course, s) for s in students[:size]],
                    )
                for day in range(1, 29):
                    if (day + j) % 2:
                        continue
                    meeting = c.execute(
                        """insert into meetings(org,course,started,ends,state,policy)
     select id,%s,current_date-%s+%s::time,current_date-%s+%s::time+interval '10 minutes','Final',policy from institutions where id=%s returning id""",
                        (course, day, slot, day, slot, org),
                    ).fetchone()["id"]
                    c.execute(
                        """insert into records(org,meeting,student,status) select org,%s,student,case when row_number() over(order by student)<=%s then 'Absent' when row_number() over(order by student)<=%s then 'Late' else 'Present' end from enrollment where course=%s""",
                        (meeting, 2 + (day * 3 + j) % 7, 4 + (day * 3 + j) % 7, course),
                    )


if __name__ == "__main__":
    seed()
