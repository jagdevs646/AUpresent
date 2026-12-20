"use client";
import { useEffect, useState, useRef } from "react";
import {
  LayoutGrid,
  CalendarDays,
  ClipboardList,
  ChartColumn,
  ShieldAlert,
  Settings,
  LifeBuoy,
  Building2,
  Bell,
  ChevronDown,
  Menu,
  X,
  LogOut,
  GraduationCap,
  ScanLine,
  Users,
  BookOpen,
  Smartphone,
  ScrollText,
  Check,
  Calendar,
  PanelLeft,
  ArrowRight,
} from "lucide-react";
import Dashboard, { Schedule, History, pct, day } from "./dashboard";
import { SemesterHistory } from "./attendance";
import { Scanner, Live } from "./live";
import { Form, Admin } from "./admin";
import { api, register, sync, locate } from "./client";
const icons: any = {
  Dashboard: LayoutGrid,
  Schedule: CalendarDays,
  Sessions: ClipboardList,
  Reviews: ShieldAlert,
  Reports: ChartColumn,
  People: Users,
  Academics: BookOpen,
  Policy: Settings,
  Universities: Building2,
  Devices: Smartphone,
  "Audit log": ScrollText,
  Settings,
  Help: LifeBuoy,
};
const roles: any = {
  faculty: "Faculty",
  student: "Student",
  admin: "University admin",
  console: "Platform admin",
};
const nav: any = {
  faculty: ["Dashboard","Sessions"],
  student: ["Dashboard","Sessions"],
  admin: [
    "Dashboard",
    "People",
    "Academics",
    "Sessions",
    "Reviews",
    "Reports",
    "Devices",
    "Policy",
    "Audit log",
  ],
  console: ["Universities"],
};
const samples: any = {
  faculty: "cs101",
  student: "2026001",
  admin: "admin",
  console: "owner",
};
function logo() {
  return (
    <div className="logo">
      <svg width="35" height="36" viewBox="0 0 36 36" fill="none">
        <rect width="36" height="36" rx="11" fill="var(--accent)" />
        <path
          d="m7 17 8 8L29 10"
          stroke="white"
          strokeWidth="4.3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="m8 10 6 6 5-5"
          stroke="#ffffffaa"
          strokeWidth="3.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      Rollcall
    </div>
  );
}
function Site({ login }: any) {
  const copy: any = {
    Features:
      "Rotating classroom QR codes, a live roster and reviewable attendance history help faculty spend less time on roll call.",
    "How it works":
      "Start a session. Students scan a signed challenge. The server checks eligibility and evidence. Administrators review uncertain cases.",
    Universities:
      "Manage teaching assignments, daily classes, enrollment and institution-specific attendance thresholds.",
    Security:
      "Short-lived codes, signed submissions and device checks help identify unusual activity. Browser location can be inaccurate or manipulated. A flag requires human review.",
    Pricing: "Request a quote for your institution or a per-student plan.",
    About:
      "Rollcall helps teaching teams manage classroom attendance and give students a way to question their records.",
    Privacy:
      "This development demo stores account details, device public keys and attendance evidence. Location is requested only during attendance. Use simulated data. Demo request details are visible to platform administrators.",
    Terms:
      "For evaluation with fictional data only. Do not use this development instance for grading or disciplinary decisions.",
  };
  const [page, set] = useState(""),
    [sent, done] = useState(false);
  return (
    <main className="site">
      <div className="line">
        {logo()}
        <button className="outline" onClick={login}>
          Sign in
        </button>
      </div>
      <div className="hero">
        <div>
          <h1>Attendance for higher education</h1>
          <p>Start a class, scan a code and review attendance together.</p>
          <button className="primary" onClick={() => set("Request a demo")}>
            Request a demo <ArrowRight />
          </button>
        </div>
      </div>
      <div className="tools">
        {[...Object.keys(copy), "Contact", "Request a demo"].map((p) => (
          <button key={p} className="link" onClick={() => set(p)}>
            {p}
          </button>
        ))}
      </div>
      <section className="panel">
        <h2>{page || "Features"}</h2>
        {copy[page || "Features"] ? (
          <p>{copy[page || "Features"]}</p>
        ) : sent ? (
          <p>Request received.</p>
        ) : (
          <Form
            fields={{ institution: "", email: "" }}
            button="Submit request"
            submit={async (b: any) => {
              await api("leads", b);
              done(true);
            }}
          />
        )}
      </section>
    </main>
  );
}
export default function Page() {
  const [data, set] = useState<any>(),
    [page, change] = useState(""),
    [menu, toggle] = useState(false),
    [popup, pop] = useState(""),
    [err, msg] = useState(""),
    [demo, sample] = useState(false),
    [modal, show] = useState<any>(),
    [session, view] = useState(""),
    [events, log] = useState<any[]>([]),
    [ready, mark] = useState(false);
  const [portal, setPortal] = useState("student");
  const [starting, setStarting] = useState("");
  const sequence = useRef(0);
  async function refresh(target = page) {
    const serial = ++sequence.current;
    const d = await api("home?view="+encodeURIComponent(target));
    if (serial === sequence.current) set(d);
    return d;
  }
  function enter(d: any) {
    set(d);
    setPortal(d.user.role);
    change(nav[d.user.role][0]);
    pop("");
    msg("");
    view("");
  }
  async function login(b: any) {
    await api("login", b.sample ? b : {...b, portal});
    enter(await refresh("Dashboard"));
  }
  function example(role: string) {
    return login({
      sample: true,
      identifier: samples[role],
      code: role === "console" ? "platform" : "westbridge",
    }).catch((e) => msg(e.message));
  }
  useEffect(() => {
    (async () => {
      const config = await api("config");
      sample(config.demo);
      const host = location.hostname.split(".")[0];
      const requested = new URLSearchParams(location.search).get("role") || host;
      if (Object.hasOwn(roles, requested)) setPortal(requested);
      if (
        location.pathname === "/welcome" ||
        (!config.demo &&
          location.pathname === "/" &&
          !Object.keys(roles).includes(host)) ||
        host === "www" ||
        location.hostname === process.env.NEXT_PUBLIC_DOMAIN
      ) {
        change("Website");
        return;
      }
      if (location.pathname === "/login") {
        change("Login");
        return;
      }
      try {
        enter(await refresh("Dashboard"));
      } catch {
        if (config.demo && !Object.keys(roles).includes(host))
          await example("faculty");
        else change("Login");
      }
    })().catch((e) => {
      msg(e.message);
      change("Login");
    });
  }, []);
  const u = data?.user;
  useEffect(() => {
    if (page !== "Dashboard" || !["faculty","student"].includes(u?.role)) return;
    let disposed = false, loading = false;
    let timer: ReturnType<typeof setTimeout>;
    const update = async () => {
      if (disposed || loading || document.hidden) return;
      clearTimeout(timer);
      loading = true;
      try {
        const today = await api("today");
        if (!disposed) set((old:any) => old?.user?.id === u.id ? {...old,today} : old);
      } catch {
        if (!disposed) timer = setTimeout(update, 15000);
      } finally { loading = false; }
    };
    timer = setTimeout(update, Math.min(data.today?.refresh_seconds ?? 1, 60)*1000+150);
    document.addEventListener("visibilitychange",update);
    window.addEventListener("online",update);
    return () => {
      disposed = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", update);
      window.removeEventListener("online",update);
    };
  }, [page, u?.id, data?.today]);

  useEffect(() => {
    if (u?.role !== "student") return;
    let alive = true;
    const retry = () =>
      sync(u.id, undefined, (record) => {
        if (alive)
          set((old: any) =>
            old?.user?.id === u.id
              ? {
                  ...old,
                  sessions: [
                    record,
                    ...old.sessions.filter((s: any) => s.id !== record.id),
                  ]
                    .sort(
                      (a, b) => Date.parse(b.started) - Date.parse(a.started),
                    )
                    .slice(0, 300),
                }
              : old,
          );
      })
        .then((r) => {
          if (alive && r) {
            msg(r);
          }
        })
        .catch((e) => msg(e.message));
    register(u.id)
      .then((trusted) => {
        if (!alive) return;
        mark(true);
        if (!trusted)
          msg(
            "New installation. Ask your administrator to confirm this device.",
          );
        retry();
      })
      .catch(() =>
        msg(
          "Registration unavailable. Use HTTPS or ask for manual attendance.",
        ),
      );
    const timer = setInterval(retry, 4500 + Math.random() * 2500);
    window.addEventListener("online", retry);
    return () => {
      alive = false;
      clearInterval(timer);
      window.removeEventListener("online", retry);
      mark(false);
    };
  }, [u?.id]);
  function go(p: string) {
    change(p);
    toggle(false);
    pop("");
    view("");
    show(null);
    msg("");
    if (u && !["Website","Login","Help","Settings","Audit log"].includes(p)) refresh(p).catch((e) => msg(e.message));
    if (p === "Audit log")
      api("audit")
        .then(log)
        .catch((e) => msg(e.message));
  }
  const toast = err && (
    <div className="notice" role="status">
      {err}
      <button onClick={() => msg("")}>
        <X size={17} />
      </button>
    </div>
  );
  if (page === "Website") return <Site login={() => change("Login")} />;
  if (!data || page === "Login")
    return (
      <main className={"login theme-"+portal}>
        {logo()}
        {toast}
        {page && (
          <section className="panel">
            <div className="role-picker" aria-label="Select portal">
              {["student","faculty","admin","console"].map(r=>
                <button key={r} aria-pressed={portal===r} onClick={()=>{setPortal(r);msg("");}}>
                  {r==="admin"?"Admin":r==="console"?"Platform":roles[r]}
                </button>
              )}
            </div>
            <Form key={portal}
              title={roles[portal]+" sign in"}
              fields={{ code: "", identifier: "", password: "", ...(["admin","console"].includes(portal)?{otp:""}:{}) }}
              button="Sign in"
              submit={login}
            />
            <p>
              {["admin","console"].includes(portal)
                ? "Enter your institution code, assigned ID and authenticator code."
                : "Use your institution code and assigned ID."}
            </p>
            {demo && (
              <>
                <h2>Explore sample accounts</h2>
                <div className="tools">
                  {Object.keys(samples).map((r) => (
                    <button
                      key={r}
                      className="outline"
                      onClick={() => example(r)}
                    >
                      {roles[r]}
                    </button>
                  ))}
                </div>
              </>
            )}
            <button className="link" onClick={() => change("Website")}>
              About Rollcall
            </button>
          </section>
        )}
      </main>
    );
  const student = u.role === "student",
    simple = student || u.role==="faculty",
    pending = data.sessions?.filter((s: any) => s.pending) || [];
  const open = (id: string) => {
    if (student) show({ correct: data.sessions.find((s: any) => s.id === id) });
    else {
      view(id);
      change("Sessions");
      window.scrollTo(0, 0);
    }
  };
  const start = async (c:any, headcount:number|null) => {
    if(starting) return;
    setStarting(c.id);
    msg("");
    try {
      const fix = await locate();
      const id = await api("start",{course:c.id,fix,headcount,scheduled_for:c.scheduled_for,revision:c.revision});
      show(null);
      open(id);
    }
    catch (error:any) {
      msg(error.message);
      refresh("Dashboard").catch(()=>{});
    } finally { setStarting(""); }
  };
  const scan = () =>
    ready
      ? show({ scan: true })
      : msg(
          "Device registration required. Connect and reload, or request manual attendance.",
        );
  const navbutton = (p: string) => {
    const Icon = icons[p];
    return (
      <button
        key={p}
        className={page === p ? "chosen" : ""}
        onClick={() => go(p)}
      >
        <Icon />
        {p === "Reviews" ? "Review queue" : simple ? (p==="Dashboard"?"Today":"History") : p}
        {p === "Reviews" && pending.length > 0 && <em>{pending.length}</em>}
      </button>
    );
  };
  const profile = (
    <>
      <div className="avatar">
        {u.name === "Amelia Chen" ? (
          <img alt="" src="/amelia.jpg" />
        ) : (
          u.name[0]
        )}
      </div>
      <div>
        <b>{u.name === "Amelia Chen" ? "Dr. Amelia Chen" : u.name}</b>
        <small>{roles[u.role]}</small>
      </div>
    </>
  );
  const logout = async () => {
    setPortal(u.role);
    await api("logout", {});
    sequence.current++;
    set(null);
    go("Login");
  };
  return (
    <div className={(simple?"shell simple":"shell")+" theme-"+u.role} onClick={() => popup && pop("")}>
      {menu && <div className="shade" onClick={() => toggle(false)} />}
      {!simple && <aside className={menu ? "visible" : ""}>
        {logo()}
        <nav>
          <label>Workspace</label>
          {nav[u.role].map(navbutton)}
          <hr />
          <label>General</label>
          {navbutton("Settings")}
          {navbutton("Help")}
        </nav>
        <div className="bottom">
          {demo && (
            <button
              className="sandbox"
              onClick={(e) => {
                e.stopPropagation();
                toggle(false);
                pop("profile");
              }}
            >
              <span /> Demo workspace <ChevronDown size={15} />
            </button>
          )}
          <button className="logout" onClick={logout}>
            <LogOut />
            Sign out
          </button>
        </div>
      </aside>}
      <div className="work">
        <header>
          {simple?<>{logo()}<nav>{nav[u.role].map(navbutton)}</nav></>:<button
            className="mobile"
            aria-label="Menu"
            onClick={() => toggle(true)}
          >
            <Menu />
          </button>}
          <div className="institution">
            <GraduationCap />
            {u.university}
          </div>
          <div className="grow" />
          {u.role==="admin" && <button
            className="bell"
            aria-label="Notifications"
            onClick={(e) => {
              e.stopPropagation();
              pop(popup === "alerts" ? "" : "alerts");
            }}
          >
            <Bell />
            {pending.length > 0 && <i />}
          </button>}
          <button
            className="profile"
            onClick={(e) => {
              e.stopPropagation();
              pop(popup === "profile" ? "" : "profile");
            }}
          >
            {profile}
            <ChevronDown size={16} />
          </button>
          {popup && (
            <div className="popover">
              {popup === "alerts" ? (
                <>
                  <b>Notifications</b>
                  <p>
                    {pending.length
                      ? pending.length + " sessions awaiting review"
                      : "You’re all caught up."}
                  </p>
                  {!!pending.length && (
                    <button onClick={() => go("Reviews")}>Review queue</button>
                  )}
                </>
              ) : (
                <>
                  <b>{u.name}</b>
                  {simple && <>
                    <small>{u.university}</small>
                    <button onClick={()=>go("Reports")}>Attendance by subject</button>
                    {student && <button onClick={()=>go("Devices")}>My devices</button>}
                    <button onClick={()=>go("Help")}>Help</button>
                  </>}
                  <button onClick={() => go("Settings")}>
                    Account settings
                  </button>
                  {demo &&
                    Object.keys(roles).map((r) => (
                      <button key={r} onClick={() => example(r)}>
                        Demo · {roles[r]}
                      </button>
                    ))}
                  <button onClick={logout}>Sign out</button>
                </>
              )}
            </div>
          )}
        </header>
        <main>
          <div className="title line">
            <h1>
              {session
                ? "Attendance session"
                : page === "Reviews"
                  ? "Review queue"
                  : simple && page==="Dashboard" ? "Today" : simple && page==="Sessions"?"Attendance history":page}
            </h1>
            <span>
              <CalendarDays />
              {(data.today ? new Date(data.today.date+"T12:00:00") : new Date()).toLocaleDateString("en-US", {
                weekday: "long",
                month: "long",
                day: "numeric",
                year: "numeric",
              })}
            </span>
          </div>
          {toast}
          {session ? (
            <Live id={session} user={u} back={() => go("Sessions")} />
          ) : page === "Dashboard" ? (
            <Dashboard {...{ data, go, start, open, scan, starting }} />
          ) : page === "Schedule" ? (
            <section className="panel">
              <h2>Today's classes</h2>
              <Schedule {...{ data, start, open }} />
            </section>
          ) : student && page==="Sessions" ? (
            <SemesterHistory key={u.id} data={data} onSelect={(row:any)=>show({correct:row})}/>
          ) : ["Sessions", "Reviews"].includes(page) ? (
            <section className="panel">
              <History
                data={
                  page === "Reviews" ? { ...data, sessions: pending } : data
                }
                open={open}
              />
            </section>
          ) : page === "Reports" ? (
            <section className="panel">
              <h2>Finalized attendance by subject</h2>
              {data.courses.map((c: any) => {
                const rows = data.sessions.filter(
                    (s: any) => s.course === c.id && s.state === "Final",
                  ),
                  n = rows.reduce((a: number, b: any) => a + b.attended, 0),
                  min = u.policy.minimum;
                return (
                  <div key={c.id} className="course">
                    <div className="grow">
                      <b>{c.subject}</b>
                      <small>
                        {rows.length} sessions · {min}% minimum
                      </small>
                      {student && pct(rows) < min && rows.length > 0 && (
                        <p>
                          {min === 100
                            ? "Speak with your faculty advisor."
                            : "Attend the next " +
                              Math.ceil(
                                (rows.length * min - 100 * n) / (100 - min),
                              ) +
                              " classes to reach the minimum."}
                        </p>
                      )}
                    </div>
                    <strong>{rows.length ? pct(rows) + "%" : "—"}</strong>
                  </div>
                );
              })}
              <History {...{ data, open }} />
            </section>
          ) : page === "Settings" ? (
            <section className="panel">
              <h2>{u.name}</h2>
              <p>
                {u.identifier} · {u.university} · {roles[u.role]}
              </p>
              <button className="outline" onClick={logout}>
                Sign out on all devices
              </button>
            </section>
          ) : page === "Help" ? (
            <section className="panel">
              <h2>Attendance support</h2>
              <p>
                Start or scan a class from Today. Location is requested once per check.
                Contact your university administrator for manual review if you cannot scan.
                To request a correction, open a session in History and submit your reason.
              </p>
              <button className="link" onClick={() => go("Website")}>
                Visit Rollcall
              </button>
            </section>
          ) : page === "Audit log" ? (
            <section className="panel">
              {events.map((e) => (
                <p key={e.seq}>
                  {day(e.created)} · {e.action}
                  <small>{e.details}</small>
                </p>
              ))}
            </section>
          ) : (
            <Admin {...{ data, page, refresh, notify: msg }} />
          )}
        </main>
      </div>
      {modal?.scan ? (
        <Scanner
          close={() => show(null)}
          id={u.id}
          notify={(s: string) => {
            show(null);
            msg(s);
          }}
        />
      ) : (
        modal && (
          <div className="modal">
            <section className="panel">
              <div className="line">
                <h2>{modal.correct.subject}</h2>
                <button aria-label="Close" onClick={() => show(null)}>
                  <X />
                </button>
              </div>
              {modal.correct ? (
                <>
                  <p>
                    {day(modal.correct.started)} · {modal.correct.status}
                  </p>
                  {modal.correct.correction || (
                    <Form
                      fields={{ reason: "" }}
                      button="Request correction"
                      submit={async (b: any) => {
                        await api("correct/" + modal.correct.id, {
                          ...b,
                          action: "Request",
                        });
                        await refresh();
                        show(null);
                        msg("Correction requested");
                      }}
                    />
                  )}
                </>
              ) : null}
            </section>
          </div>
        )
      )}
    </div>
  );
}
