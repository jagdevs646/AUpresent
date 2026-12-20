import { useState } from "react";
import { CalendarDays, Clock3, Plus, Trash2 } from "lucide-react";
import { Form } from "./admin";
import { clock } from "./dashboard";

type Period = { days: number[]; slot: string; duration: number };
const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const initial = (): Period => ({
  days: [1, 2, 3, 4, 5],
  slot: "09:00",
  duration: 60,
});
function times(course: any): Period[] {
  if (!course) return [initial()];
  return (
    course.periods ?? [
      {
        days: [1, 2, 3, 4, 5, 6, 7],
        slot: course.slot,
        duration: course.duration,
      },
    ]
  );
}

function PeriodEditor({ course, terms, save, close, children }: any) {
  const [periods, setPeriods] = useState<Period[]>(() => times(course));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  function update(i: number, patch: Partial<Period>) {
    setPeriods(
      periods.map((p, index) => (index === i ? { ...p, ...patch } : p)),
    );
  }
  return (
    <form
      className="schedule-editor"
      onSubmit={async (event) => {
        event.preventDefault();
        if (busy) return;
        const form = event.currentTarget;
        const { semester, ...fields } = Object.fromEntries(new FormData(form));
        if (periods.some((p) => !p.days.length))
          return setError("Select at least one weekday for every period.");
        if (!course && !periods.length)
          return setError("Add a teaching period.");
        setError("");
        setBusy(true);
        try {
          const plan = { periods, semester: semester || null };
          if (course) {
            await save("timetable/" + course.id, {
              ...plan,
              revision: course.revision,
            });
            close();
          } else {
            await save("courses", { ...plan, ...fields });
            form.reset();
            setPeriods([initial()]);
          }
        } catch (e: any) {
          setError(e.message);
        } finally {
          setBusy(false);
        }
      }}
    >
      {children}
      <label>
        Semester
        <select name="semester" defaultValue={course?.semester ?? ""}>
          <option value="">Every week · no end date</option>
          {terms.map((t: any) => (
            <option value={t.id} key={t.id}>
              {t.name} · {t.starts} – {t.ends}
            </option>
          ))}
        </select>
      </label>
      {periods.map((p, i) => (
        <div className="period-edit" key={i}>
          <div>
            <small>Teaching days</small>
            <div
              className="weekday"
              role="group"
              aria-label={"Weekdays for period " + (i + 1)}
            >
              {weekdays.map((day, j) => (
                <button
                  key={day}
                  type="button"
                  aria-pressed={p.days.includes(j + 1)}
                  onClick={() =>
                    update(i, {
                      days: p.days.includes(j + 1)
                        ? p.days.filter((d) => d !== j + 1)
                        : [...p.days, j + 1].sort(),
                    })
                  }
                >
                  {day}
                </button>
              ))}
            </div>
          </div>
          <label>
            Start time
            <input
              required
              type="time"
              value={p.slot.slice(0, 5)}
              onChange={(e) => update(i, { slot: e.target.value })}
            />
          </label>
          <label>
            Minutes
            <input
              required
              type="number"
              min={1}
              max={360}
              value={p.duration || ""}
              onChange={(e) => update(i, { duration: Number(e.target.value) })}
            />
          </label>
          <button
            type="button"
            className="link"
            aria-label={"Remove period " + (i + 1)}
            onClick={() =>
              setPeriods(periods.filter((_, index) => i !== index))
            }
          >
            <Trash2 />
          </button>
        </div>
      ))}
      {course && !periods.length && (
        <p>
          Saving without any periods pauses this class. Existing records stay
          available.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="tools">
        <button
          type="button"
          className="link"
          disabled={periods.length >= 32}
          onClick={() => setPeriods([...periods, initial()])}
        >
          <Plus />
          Add period
        </button>
        {course && (
          <button type="button" className="outline" onClick={close}>
            Cancel
          </button>
        )}
        <button className="primary" disabled={busy}>
          {busy
            ? "Saving…"
            : !course
              ? "Create class"
              : periods.length
                ? "Save timetable"
                : "Pause class"}
        </button>
      </div>
    </form>
  );
}

export function Timetable({ data, save }: any) {
  const { courses, semesters, members, today } = data;
  const [edit, choose] = useState("");
  const teachers = members.filter((m: any) => m.role === "faculty");
  const fields = (
    <div className="fields">
      <label>
        Faculty
        <select required name="teacher" defaultValue="">
          <option value="">Select faculty…</option>
          {teachers
            .filter((t: any) => t.active)
            .map((t: any) => (
              <option key={t.id} value={t.id}>
                {t.name} · {t.identifier}
              </option>
            ))}
        </select>
      </label>
      {["subject", "code", "section", "campus", "department", "room"].map(
        (k) => (
          <label key={k}>
            {k}
            <input required name={k} />
          </label>
        ),
      )}
      <label>
        Session type
        <select name="kind">
          {[
            "Lecture",
            "Tutorial",
            "Practical",
            "Laboratory",
            "Seminar",
            "Workshop",
            "Examination",
            "Guest lecture",
            "Other",
          ].map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
      </label>
    </div>
  );
  return (
    <>
      <section className="panel">
        <div className="line">
          <h2>Weekly timetable</h2>
          <small>
            <Clock3 /> {today.zone}
          </small>
        </div>
        {!courses.length && (
          <p>Create a class below to publish your first timetable.</p>
        )}
        {courses.map((c: any) => (
          <div key={c.id} className="assignment">
            <div className="course">
              <span className="tile tone0">
                <CalendarDays />
              </span>
              <div className="grow">
                <b>
                  {c.subject} · {c.code} · Section {c.section}
                </b>
                <small>
                  {teachers.find((t: any) => t.id === c.teacher)?.name} ·{" "}
                  {c.room} · {c.kind} · {c.size} enrolled
                </small>
                {c.semester && (
                  <small>
                    {semesters.find((t: any) => t.id === c.semester)?.name} ·{" "}
                    {c.starts} – {c.ends}
                  </small>
                )}
                {times(c).map((p, i) => (
                  <small key={i}>
                    {p.days.length === 7
                      ? "Daily"
                      : p.days.map((d) => weekdays[d - 1]).join(", ")}{" "}
                    · {clock(p.slot)} · {p.duration} min
                  </small>
                ))}
                {!times(c).length && <small>Paused</small>}
              </div>
              <button
                className="outline"
                onClick={() => choose(edit === c.id ? "" : c.id)}
              >
                {edit === c.id ? "Hide" : "Edit timetable"}
              </button>
            </div>
            {edit === c.id && (
              <PeriodEditor
                course={c}
                terms={semesters}
                save={save}
                close={() => choose("")}
              />
            )}
          </div>
        ))}
      </section>
      <section className="panel">
        <h2>Create class</h2>
        <PeriodEditor terms={semesters} save={save}>
          {fields}
        </PeriodEditor>
      </section>
      <section className="panel">
        <Form
          title="University timetable clock"
          key={today.zone}
          fields={{ zone: today.zone }}
          button="Save time zone"
          submit={(b: any) => save("timetable-zone", b)}
        />
        <p>
          Use a time zone such as Asia/Kolkata. All teaching times follow this
          clock, even when devices use another time zone.
        </p>
      </section>
    </>
  );
}
