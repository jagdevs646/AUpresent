import jsQR from "jsqr";
import { useEffect, useState, useRef } from "react";
import { QRCodeSVG } from "qrcode.react";
import { Maximize, Minimize, X } from "lucide-react";
import { api, locate, saveScan } from "./client";
import { Badge } from "./dashboard";
export function Scanner({ close, notify, id }: any) {
  const video = useRef<HTMLVideoElement>(null);
  const [info, set] = useState(
    "Allow camera and location access for this scan.",
  );
  useEffect(() => {
    let stopped = false,
      stream: MediaStream,
      frame: number;
    async function run() {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
      });
      if (stopped) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const v = video.current!;
      v.srcObject = stream;
      await v.play();
      const canvas = document.createElement("canvas"),
        ctx = canvas.getContext("2d", { willReadFrequently: true })!;
      let fix = locate();
      function read() {
        if (stopped) return;
        if (v.videoWidth) {
          let w = (canvas.width = v.videoWidth),
            h = (canvas.height = v.videoHeight);
          ctx.drawImage(v, 0, 0);
          const found = jsQR(ctx.getImageData(0, 0, w, h).data, w, h);
          if (found?.data.startsWith("v1.")) {
            stream.getTracks().forEach((t) => t.stop());
            set("Saving signed scan…");
            fix
              .then((f) => saveScan(id, found.data, f))
              .then(notify)
              .catch((e) => set(e.message));
            return;
          }
        }
        frame = requestAnimationFrame(read);
      }
      read();
    }
    run().catch(() =>
      set(
        "Camera unavailable. Check browser permissions and HTTPS, or ask your administrator for a manual review.",
      ),
    );
    return () => {
      stopped = true;
      cancelAnimationFrame(frame);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, []);
  return (
    <div className="modal">
      <section className="panel">
        <div className="line">
          <h2>Scan attendance QR</h2>
          <button onClick={close}>
            <X />
          </button>
        </div>
        <video muted playsInline ref={video} />
        <p>{info}</p>
      </section>
    </div>
  );
}
export function Live({ id, back, user }: any) {
  const admin = user.role === "admin";
  const [list, showList] = useState(admin);
  const [m, set] = useState<any>(),
    [now, tick] = useState(0),
    [err, error] = useState(""),
    [project, show] = useState(false),
    [offset, move] = useState(0),
    [q, search] = useState(""),
    [review, select] = useState<any>();
  const generation = useRef(0);
  const clock = useRef({ server: 0, local: 0 });
  const [offline, setOffline] = useState(false);
  async function update() {
    const serial = ++generation.current;
    try {
      const params = new URLSearchParams({
        offset: String(offset),
        search: q,
        limit: project || !list ? "0" : "50",
      });
      const data = await api("session/" + id + "?" + params);
      if (serial !== generation.current) return;
      const server = Date.parse(data.server);
      if (!clock.current.server) error("");
      clock.current = {server, local: performance.now()};
      setOffline(false);
      set(data);
      tick(server);
      return data.qr ? data.qr.expires * 1000 - server : 0;
    } catch (e: any) {
      if (serial !== generation.current) return;
      setOffline(true);
      if (!clock.current.server) error(e.message);
    }
  }
  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      const remaining = document.hidden ? 0 : await update();
      const delay = remaining && remaining > 0 ? Math.min(1200, remaining + 12) : 1200;
      if (!stopped) timer = setTimeout(refresh, delay);
    }
    timer = setTimeout(refresh, q ? 180 : 0);
    function advance() {
      const {server, local} = clock.current;
      if (server) tick(server + performance.now() - local);
    }
    document.addEventListener("visibilitychange", advance);
    const second = setInterval(advance, 150);
    return () => {
      stopped = true;
      generation.current++;
      clearTimeout(timer);
      clearInterval(second);
      document.removeEventListener("visibilitychange", advance);
    };
  }, [id, q, offset, project, list]);
  async function act(action: string, student?: string) {
    const reason =
      student || action === "Reopen"
        ? prompt("Enter a reason for the audit log")
        : "Session control";
    if (!reason?.trim()) return;
    try {
      await api("session/" + id, { action, student, reason });
      select(null);
      error("");
      await update();
    } catch (e: any) {
      error(e.message);
    }
  }
  if (!m)
    return (
      <section className="panel">
        <button onClick={back}>← Sessions</button>
        <p>{err || "Loading session…"}</p>
      </section>
    );
  const count = (...states: string[]) =>
    states.reduce((n, status) => n + (m.counts[status] || 0), 0);
  const total = (Object.values(m.counts) as number[]).reduce(
      (n, v) => n + v,
      0,
    ),
    verified = count("Present", "Late"),
    accepted = m.roster_size ? m.accepted_count : verified + count("Manually approved"),
    target = Math.min(m.expected_count ?? total, m.roster_size ?? total),
    submitted = total - count("Unmarked"),
    left = Math.max(0, Math.ceil((Date.parse(m.ends) - now) / 1000));
  const seconds = m.qr && !offline && left ? Math.max(0, m.qr.expires - now / 1000) : 0;
  const actions: any = {
    Open: ["Pause", "Extend", "Close"],
    Paused: ["Resume", "Close"],
    Closed: ["Reopen", "Finalize"],
    Final: [],
  };
  return (
    <section className={"panel live " + (project ? "project" : "")}>
      <div className="line">
        {!project && (
          <button className="link" onClick={back}>
            ← Sessions
          </button>
        )}
        {!admin && <button
          className="outline"
          onClick={() => {
            if (project)
              document.fullscreenElement && document.exitFullscreen();
            else document.documentElement.requestFullscreen?.().catch(() => {});
            show(!project);
          }}
        >
          {project ? <Minimize /> : <Maximize />}
          {project ? "Exit projection" : "Project QR"}
        </button>}
      </div>
      <center>
        <h1>{m.subject}</h1>
        {m.code} · Section {m.section} · {m.room} · {m.kind}
        {admin?<p>{m.state} · {new Date(m.started).toLocaleString()}</p>:<div className="qr">
          <div className="qr-frame">
            {seconds > 0 ? (
              <QRCodeSVG value={m.qr.token} size={320} marginSize={4} fgColor="#17233b" />
            ) : (
              <strong>{offline ? "Reconnecting…" : m.state !== "Open" ? m.state :
                left ? "Refreshing…" : "Window expired"}</strong>
            )}
          </div>
          <div className="qr-timer" aria-live="off">
            <i style={{ transform: "scaleX("+Math.min(1, seconds / m.policy.seconds)+")" }} />
            <span>Refresh in {Math.ceil(seconds)}s</span>
            <span>{Math.floor(left/60)}:{String(left%60).padStart(2,"0")} remaining</span>
          </div>
        </div>}
        {m.auto_closed && m.state==="Closed" ? (
          <p className="saved" role="status">Attendance saved · Closed automatically at the target of {target}</p>
        ) : ["Open","Paused"].includes(m.state) && left>0 && (
          <div className="count-progress">
            <b>{accepted} of {target} confirmed</b>
            <progress value={accepted} max={target || 1} aria-label="Confirmed attendance"/>
            <small>Closes automatically at {target} or when time runs out</small>
          </div>
        )}
        {!m.located && (
          <p>Faculty location unavailable. Scans require review.</p>
        )}
        <div className="summary">
          {Object.entries({
            Enrolled: total,
            Submitted: submitted,
            Verified: verified,
            Processing: count("Processing"),
            Pending: count("Pending verification"),
            Flagged: count("Flagged"),
            Unmarked: count("Unmarked"),
            Manual: count("Manually approved"),
            Late: count("Late"),
            Absent: count("Absent"),
            Completion: Math.round((100 * accepted) / (total || 1)) + "%",
          }).map(([k, v]) => (
            <div key={k}>
              <strong>{v}</strong>
              {k}
            </div>
          ))}
        </div>
        {!project && (
          <div className="tools">
            {!admin && <button className="outline" onClick={()=>showList(!list)}>{list?"Hide roster":"View roster"}</button>}
            {actions[m.state].filter((a:string)=>admin || ["Pause","Resume","Close"].includes(a)).map((a: string) => (
              <button key={a} className="outline" onClick={() => act(a)}>
                {a}
                {a === "Extend" ? " 5 min" : ""}
              </button>
            ))}
          </div>
        )}
      </center>
      {!project && err && <p role="alert">{err}</p>}
      {!project && list && (
        <>
          <input
            value={q}
            maxLength={120}
            onChange={(e) => {
              move(0);
              search(e.target.value);
            }}
            placeholder={admin?"Search by name, ID, status, device or location":"Search by name, ID or status"}
          />
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Student",
                    "Attendance",
                    ...(admin?["Device","Location","Review"]:[]),
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {m.rows.map((r: any) => (
                  <tr key={r.student}>
                    <td>
                      {r.name}
                      <small>{r.identifier}</small>
                    </td>
                    <td>
                      <Badge s={r.status} />
                    </td>
                    {admin && <><td>{r.device || "—"}</td>
                    <td>{r.location || "—"}</td>
                    <td>
                      {r.status === "Processing" ? (
                        "Awaiting result"
                      ) : m.state !== "Final" ||
                        r.correction === "Requested" ? (
                        <button className="link" onClick={() => select(r)}>
                          {r.correction === "Requested"
                            ? "Correction"
                            : "Review"}
                        </button>
                      ) : (
                        r.correction || "—"
                      )}
                    </td></>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="line">
            <button
              className="outline"
              disabled={!offset}
              onClick={() => move(Math.max(0, offset - 50))}
            >
              Previous
            </button>
            {m.rows.length
              ? offset + 1 + "–" + (offset + m.rows.length)
              : "No matches"}
            <button
              className="outline"
              disabled={!m.more}
              onClick={() => move(offset + 50)}
            >
              Next
            </button>
          </div>
          {review && (
            <div className="modal">
              <section className="panel">
                <div className="line">
                  <h2>{review.name}</h2>
                  <button onClick={() => select(null)}>
                    <X />
                  </button>
                </div>
                <p>{review.risk || review.status}</p>
                <p>{review.reason}</p>
                <div className="tools">
                  {[
                    "Manually approved",
                    "Excused",
                    review.correction === "Requested"
                      ? "Decline correction"
                      : "Rejected",
                  ].map((a) => (
                    <button
                      key={a}
                      className="outline"
                      onClick={() => act(a, review.student)}
                    >
                      {a}
                    </button>
                  ))}
                </div>
              </section>
            </div>
          )}
        </>
      )}
    </section>
  );
}
