import { Export } from "./exchange";
import { useState } from "react";
import {
  CalendarDays,
  Users,
  ChartNoAxesCombined,
  ClipboardCheck,
  ChevronRight,
  Database,
  Network,
  CodeXml,
  Layers3,
  MapPin,
  Clock3,
  ArrowRight,
  ScanLine,
  Plus,
  BookOpen,
  ChevronDown,
} from "lucide-react";
export const day = (d: any) =>
  new Date(d).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
export const clock = (s: string) => {
  const [h, m] = s.split(":").map(Number);
  return (
    (h % 12 || 12) +
    ":" +
    String(m).padStart(2, "0") +
    (h >= 12 ? " PM" : " AM")
  );
};
export function pct(rows: any[]) {
  let n = rows.reduce((a, b) => a + b.total, 0);
  return n
    ? Math.round((100 * rows.reduce((a, b) => a + b.attended, 0)) / n)
    : 0;
}
export function active(s: any) {
  return s.state === "Open" && new Date(s.ends).getTime() > Date.now();
}
export function state(s: any) {
  return (
    s.status ||
    (active(s)
      ? "Live"
      : s.state === "Final"
        ? "Completed"
        : s.state === "Open"
          ? "Expired"
          : s.state)
  );
}
export function Badge({ s }: { s: string }) {
  return <span className={"badge " + s.split(" ")[0]}>{s}</span>;
}
function Trend({ sessions }: { sessions: any[] }) {
  const [range, set] = useState(7);
  const dates = Array.from({ length: range }, (_, i) => {
    let d = new Date();
    d.setDate(d.getDate() + i - range);
    return d;
  });
  const values = dates.map((d) => {
    const rows = sessions.filter((s) => day(s.started) === day(d));
    return rows.length ? pct(rows) : null;
  });
  const coords = values
    .map((v, i) => [(i * 380) / (range - 1), 160 - (v || 0) * 1.6])
    .filter((_, i) => values[i] != null);
  const path = coords
    .map(([x, y], i) => {
      if (!i) return "M" + x + " " + y;
      let [a, b] = coords[i - 1],
        m = (x + a) / 2;
      return " C" + m + " " + b + " " + m + " " + y + " " + x + " " + y;
    })
    .join("");
  return (
    <section className="panel trend">
      <div className="line">
        <h2>Attendance trend</h2>
        <select
          aria-label="Trend period"
          value={range}
          onChange={(e) => set(+e.target.value)}
        >
          <option value="7">Last 7 days</option>
          <option value="14">Last 14 days</option>
          <option value="28">Last 28 days</option>
        </select>
      </div>
      <div className="charthead">
        <strong>
          {pct(
            sessions.filter((s) =>
              dates.some((d) => day(d) === day(s.started)),
            ),
          )}
          %
        </strong>{" "}
        Average attendance
      </div>
      {coords.length ? (
        <div className="chart">
          {[100, 75, 50, 25, 0].map((n) => (
            <div className="gridline" style={{ top: 100 - n + "%" }} key={n}>
              <span>{n}%</span>
            </div>
          ))}
          <svg viewBox="0 0 380 160" preserveAspectRatio="none">
            <defs>
              <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
                <stop stopColor="var(--accent)" stopOpacity=".32" />
                <stop offset="1" stopColor="var(--accent)" stopOpacity=".01" />
              </linearGradient>
            </defs>
            <path d={path + " V160 H" + coords[0][0] + "Z"} fill="url(#fill)" />
            <path
              d={path}
              stroke="var(--accent)"
              fill="none"
              strokeWidth="3"
              vectorEffect="non-scaling-stroke"
            />
            {coords.map(([x, y]) => (
              <circle
                key={x}
                cx={x}
                cy={y}
                r="4.3"
                stroke="var(--accent)"
                strokeWidth="2.6"
                fill="white"
              >
                <title>{Math.round((160 - y) / 1.6)}%</title>
              </circle>
            ))}
          </svg>
          {dates.map(
            (d, i) =>
              i % (range / 7) === 0 && (
                <span
                  className="xlabel"
                  style={{ left: (100 * i) / (range - 1) + "%" }}
                  key={i}
                >
                  {range === 7
                    ? d.toLocaleDateString("en-US", { weekday: "short" })
                    : day(d).split(",")[0]}
                </span>
              ),
          )}
        </div>
      ) : (
        <p>No completed sessions in this period.</p>
      )}
    </section>
  );
}
export function Schedule({ data, start, open, starting }: any) {
  const { courses, user, sessions } = data;
  return (
    <div>
      {courses.map((c: any, i: number) => {
        let Icon = [CodeXml, Database, Network, Layers3][i % 4];
        let current = sessions.find(
          (s: any) => s.course === c.id && (active(s) || (s.state === "Paused" && Date.parse(s.ends)>Date.now())),
        );
        return (
          <div className="course" key={c.id}>
            <div className={"tile tone" + (i % 4)}>
              <Icon />
            </div>
            <div className="grow">
              <b>{c.subject}</b>
              <small>
                {c.code} · Section {c.section}
              </small>
              <small>
                <Clock3 />
                {clock(c.slot)} <MapPin />
                {c.room}
              </small>
            </div>
            {user.role === "faculty" ? (
              current ? (
                <button className="primary" onClick={() => open(current.id)}>
                  View session
                </button>
              ) : (
                <button className="outline" disabled={!!starting} onClick={() => start(c)}>
                  Start <ChevronRight size={15} />
                </button>
              )
            ) : current ? (
              <Badge s="Live" />
            ) : (
              <span>{c.duration} min</span>
            )}
          </div>
        );
      })}
      {!courses.length && <p>No classes assigned yet.</p>}
    </div>
  );
}
export function History({ data, open, limit }: any) {
  const [q, set] = useState(""),
    [filter, choose] = useState("");
  const rows = data.sessions
    .filter(
      (s: any) =>
        (s.subject + s.code + day(s.started) + state(s))
          .toLowerCase()
          .includes(q.toLowerCase()) &&
        (!filter || state(s) === filter),
    )
    .slice(0, limit || 300);
  const student = data.user.role === "student";
  return (
    <>
      {!limit && (
        <div className="tools">
          <input
            placeholder="Search subject, code or date"
            value={q}
            onChange={(e) => set(e.target.value)}
          />
          <select aria-label="Status" onChange={(e) => choose(e.target.value)}>
            <option value="">All statuses</option>
            {Array.from(new Set<string>(data.sessions.map(state))).map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
          <Export rows={rows} />
        </div>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Subject</th>
              <th>Date</th>
              <th>Classroom</th>
              {!student && <th>Attendance</th>}
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((s: any) => (
              <tr key={s.id} onClick={() => open(s.id)}>
                <td>
                  <b>{s.subject}</b>{" "}
                  <small>
                    {s.code} · {s.kind}
                  </small>
                </td>
                <td>{day(s.started)}</td>
                <td>{s.room}</td>
                {!student && (
                  <td>
                    <b>
                      {s.attended}/{s.total}
                    </b>{" "}
                    · {pct([s])}%
                  </td>
                )}
                <td>
                  <Badge s={state(s)} />
                </td>
                <td>
                  <button aria-label={"View " + s.subject}>
                    <ChevronRight size={17} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!rows.length && <p>No matching sessions.</p>}
    </>
  );
}
export default function Dashboard({ data, go, start, open, scan, starting }: any) {
  const { sessions, courses, user } = data,
    student = user.role === "student";
  const done = sessions.filter((s: any) => s.state === "Final"),
    pending = sessions.reduce((a: number, b: any) => a + b.pending, 0);
  if(user.role!=="admin"){
    const now=new Date(), time=now.getHours()*60+now.getMinutes();
    const live=sessions.find((s:any)=>(active(s)||s.state==="Paused") && Date.parse(s.ends)>Date.now());
    const featured=live?courses.find((c:any)=>c.id===live.course):
      courses.find((c:any)=>{
        const [h,m]=c.slot.split(":").map(Number);
        return h*60+m+c.duration>time && !sessions.some((s:any)=>s.course===c.id && day(s.started)===day(now));
      }) || courses[0];
    return <>
      <div className="hero"><div>
        <h1>{student?"Hi, "+user.name.split(" ")[0]:featured?.subject || "No classes assigned"}</h1>
        <p>{student?"Scan the QR displayed by your instructor.":featured?
          [featured.code,"Section "+featured.section,featured.room,clock(featured.slot)].join(" · "):
          "Contact your university administrator to set up your schedule."}</p>
        {student?<button className="primary" onClick={scan}><ScanLine/>Scan QR code</button>:
        featured && <button className="primary" disabled={!!starting} onClick={()=>live?open(live.id):start(featured)}>
          <Plus/>{starting?"Starting…":live?"View session":"Start attendance"}
        </button>}
      </div></div>
      <small className="privacy"><MapPin/>Location is checked once when you {student?"scan":"start attendance"}. Uncertain scans go to your administrator.</small>
      <div className="split">
        <section className="panel">
          <div className="line"><h2>Class schedule</h2><small>{courses.length} classes</small></div>
          <Schedule {...{data,start,open,starting}}/>
        </section>
        <section className="panel">
          <div className="line"><h2>{student?"My attendance":"Recent sessions"}</h2>
            <button className="link" onClick={()=>go("Sessions")}>History <ArrowRight/></button></div>
          {student && done.length>0 && <button className="course jump" onClick={()=>go("Reports")}>
            <div className="grow"><b>{pct(done)}% attendance</b><small>{user.policy.minimum}% required · {pct(done)<user.policy.minimum?"See recovery plan":"View by subject"}</small></div><ChevronRight/></button>}
          {sessions.slice(0,student?3:4).map((s:any)=>
            <button className="course jump" key={s.id} onClick={()=>open(s.id)}>
              <div className="grow"><b>{s.subject}</b><small>{day(s.started)}{student?(s.correction?" · Correction "+s.correction.toLowerCase():""):" · "+s.attended+"/"+s.total+" attended"}</small></div>
              <Badge s={state(s)}/><ChevronRight/>
            </button>)}
          {!sessions.length && <p>No attendance sessions yet.</p>}
        </section>
      </div>
    </>
  }
  const stats = [
    [CalendarDays, "Today's classes", courses.length, "Academics"],
    [ClipboardCheck, "Sessions held", done.length, "Sessions"],
    [ChartNoAxesCombined, "Avg. attendance", pct(done) + "%", "Reports"],
    [Users, "Pending reviews", pending, "Reviews"],
  ];
  return (
    <>
      <div className="stats">
        {stats.map(([Icon, title, value, target]: any, i: number) => (
          <button className="stat" key={title} onClick={() => go(target)}>
            <span className={"tile tone" + i}>
              <Icon />
            </span>
            <div>
              <small>{title}</small>
              <strong>{value}</strong>
            </div>
          </button>
        ))}
      </div>
      <div className="split">
        <section className="panel">
          <h2>University management</h2>
          {[
            ["People","Manage accounts","Add members or import a list"],
            ["Academics","Classes & enrollment","Assign teachers, rooms and student rosters"],
            ["Policy","Attendance rules",user.policy.minutes+" min per session · QR rotates every "+user.policy.seconds+"s"],
            ["Reviews","Review queue","Resolve flagged scans and correction requests"],
          ].map(([target,title,detail])=>
            <button key={target} className="course jump" onClick={()=>go(target)}>
              <div className="grow"><b>{title}</b><small>{detail}</small></div><ChevronRight/>
            </button>)}
        </section>
        <Trend sessions={done} />
      </div>
      <section className="panel">
        <div className="line">
          <h2>Recent sessions</h2>
          <button className="link" onClick={() => go("Sessions")}>
            View all <ArrowRight />
          </button>
        </div>
        <History {...{ data, open }} limit={5} />
      </section>
    </>
  );
}
