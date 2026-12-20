import { ImportPeople } from "./exchange";
import { useState } from "react";
import { api } from "./client";
export function Form({ title, fields, submit, button = "Save" }: any) {
  const [busy, set] = useState(false),
    [err, error] = useState("");
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        const f = e.currentTarget;
        set(true);
        error("");
        try {
          await submit(Object.fromEntries(new FormData(f)));
          if (!("seconds" in fields)) f.reset();
        } catch (e: any) {
          error(e.message);
        } finally {
          set(false);
        }
      }}
    >
      <h2>{title}</h2>
      <div className="fields">
        {Object.entries(fields).map(([key, opt]: any) => (
          <label key={key}>
            {({code:title?.includes("sign in")?"Institution code":"Code", identifier:"Assigned ID",otp:"Authenticator code",zone:"Time zone",starts:"Start date",ends:"End date",kind:"Session type"} as Record<string,string>)[key] || key.replaceAll("_"," ")}
            {key==="identifiers"?<textarea name={key} required rows={4} placeholder="Paste student IDs separated by commas or line breaks"/>:Array.isArray(opt) ? (
              <select
                required
                name={key}
                defaultValue={
                  ["kind","operation"].includes(key) ? opt[0] : ""
                }
              >
                <option value="">Select…</option>
                {opt.map((v: any) => (
                  <option key={v.id || v} value={v.id || v}>
                    {v.subject ? v.subject+" · "+v.code+" · "+v.section : v.name ? v.name+" · "+v.identifier : v}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type={
                  ["starts","ends"].includes(key) ? "date" : key === "password"
                    ? "password"
                    : key === "slot"
                      ? "time"
                      : key === "email"
                        ? "email"
                        : typeof opt === "number"
                          ? "number"
                          : "text"
                }
                required
                name={key}
                defaultValue={opt}
              />
            )}
          </label>
        ))}
      </div>
      {err && <p role="alert">{err}</p>}
      <button disabled={busy} className="primary">
        {busy ? "Saving…" : button}
      </button>
    </form>
  );
}
export function Admin({ data, page, refresh, notify }: any) {
  const [reset, choose] = useState<any>();
  const { members, user, courses, schools, leads, devices } = data;
  async function save(path: string, b: any = {}) {
    const res = await api(path, b);
    await refresh();
    notify("Saved");
    if (res?.secret)
      alert(
        "Add this secret to the administrator’s authenticator now. It is shown only once. " +
          res.secret,
      );
  }
  const member = { name: "", identifier: "", password: "" };
  const list = (title: string, items: any[], label: any, action?: any) => (
    <section className="panel">
      <h2>{title}</h2>
      {items.map((x, i) => (
        <div key={i} className="course">
          <div className="grow">{label(x)}</div>
          {action && (
            <button
              className="outline"
              onClick={() => action(x).catch((e: any) => notify(e.message))}
            >
              {x.active || x.trusted ? "Disable" : "Enable"}
            </button>
          )}
        </div>
      ))}
      {!items.length && <p>No entries yet.</p>}
    </section>
  );
  if (page === "Universities")
    return (
      <>
        {list(
          "Universities",
          schools,
          (x) => x.name + " · " + x.code + " · " + x.plan,
          (x) => save("schools/" + x.id),
        )}
        <section className="panel">
          <Form
            title="Register institution and administrator"
            fields={{ university: "", code: "", ...member }}
            submit={(b: any) => save("schools", { ...b, role: "admin" })}
          />
        </section>
        {list("Demo requests", leads, (x) => x.institution + " · " + x.email)}
      </>
    );
  if (page === "Devices")
    return list(
      "Registered installations",
      devices,
      (x) => (
        <>
          {x.name} · {x.key.slice(-12)} ·{" "}
          {x.trusted ? "Trusted" : "Review required"}
        </>
      ),
      user.role === "admin"
        ? (x: any) => save("trust/" + x.member, { key: x.key })
        : null,
    );
  if (page === "Policy")
    return (
      <section className="panel">
        <p>
          QR rotation in seconds, radius in meters, minimum attendance in
          percent. Recording, sync and late windows use minutes. Changes apply
          to future sessions.
        </p>
        <Form
          key={JSON.stringify(user.policy)} title="Attendance policy"
          fields={user.policy}
          submit={(b: any) => save("policy", b)}
        />
      </section>
    );
  if (page === "People")
    return (
      <>
        <section className="panel">
          <Form
            title="Add university member"
            fields={{ ...member, role: ["student", "faculty"] }}
            submit={(b: any) => save("members", b)}
          />
        </section>
        <ImportPeople {...{ refresh, notify }} />
        {reset && (
          <div className="modal">
            <section className="panel">
              <Form
                title={"Set password for " + reset.name}
                fields={{ password: "" }}
                submit={async (b: any) => {
                  await save("password/" + reset.id, b);
                  choose(null);
                }}
              />
              <button className="tools link" onClick={() => choose(null)}>
                Cancel
              </button>
            </section>
          </div>
        )}
        {list(
          "People",
          members.filter((m: any) => m.role !== "admin"),
          (x) => (
            <>
              {x.name} · {x.identifier} · {x.role}{" "}
              <button className="link" onClick={() => choose(x)}>
                Set password
              </button>
            </>
          ),
          (x) => save("members/" + x.id),
        )}
      </>
    );
  return (
    <>
      <section className="panel">
        <Form
          title="Create daily class"
          fields={{
            teacher: members.filter((m: any) => m.role === "faculty"),
            subject: "",
            code: "",
            section: "",
            campus: "",
            department: "",
            room: "",
            slot: "09:00",
            duration: 60,
            kind:["Lecture","Tutorial","Practical","Laboratory","Seminar","Workshop","Examination","Guest lecture","Other"],
          }}
          submit={(b: any) => save("courses", b)}
        />
      </section>
      <section className="panel">
        <p>Changes apply to future sessions. An unknown ID cancels the whole update.</p>
        <Form title="Manage enrollment" button="Update roster"
          fields={{course:courses,operation:["Enroll","Remove"],identifiers:""}}
          submit={async (b:any)=>{
            const identifiers=Array.from(new Set(b.identifiers.split(/[,\n]/).map((v:string)=>v.trim()).filter(Boolean)));
            if(!identifiers.length || identifiers.length>500) throw Error("Enter between 1 and 500 student IDs.");
            const c=courses.find((v:any)=>v.id===b.course);
            if(b.operation==="Remove"&&!confirm("Remove "+identifiers.length+" student(s) from "+c.subject+" · "+c.section+"?"))throw Error("No changes made.");
            const result=await api("roster/"+b.course,{identifiers,operation:b.operation});
            await refresh();
            notify(result.changed+" updated · "+result.unchanged+" unchanged");
          }}
        />
      </section>
      <section className="panel">
        <Form title="Add semester" button="Save semester"
          fields={{name:"",starts:"",ends:"",zone:Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"}}
          submit={(b:any)=>save("semesters",b)}/>
        <p>History includes both dates in this time zone. Choose a unique name, such as Autumn 2026.</p>
        {data.semesters?.map((t:any)=><div className="course" key={t.id}>
          <div className="grow"><b>{t.name}</b><small>{t.starts} – {t.ends} · {t.zone}</small></div>
        </div>)}
      </section>
      {list(
        "Classes",
        courses,
        (x) => x.subject + " · " + x.section + " · " + x.kind + " · " + x.room + " · " + x.slot.slice(0,5) + " · " + x.size + " enrolled",
      )}
    </>
  );
}
