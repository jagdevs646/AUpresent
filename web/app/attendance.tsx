import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { api } from "./client";
import { Badge, day, pct } from "./dashboard";

type Term = { id: string; name: string; starts: string; ends: string; current_term: boolean };
export function SemesterHistory({data, onSelect}: any) {
  const terms: Term[] = data.semesters ?? [];
  const [selected, choose] = useState(terms.find(t => t.current_term)?.id ?? "");
  const [subject, selectSubject] = useState("");
  const [rows, setRows] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(!!selected);
  const [limit, more] = useState(25);
  const [retry, reload] = useState(0);
  useEffect(() => {
    let alive = true;
    setError("");
    setLoading(!!selected);
    if (selected) {
      api("semesters/" + selected)
        .then(result => { if (alive) setRows(result); })
        .catch(err => { if (alive) setError(err.message); })
        .finally(() => { if (alive) setLoading(false); });
    }
    return () => { alive = false; };
  }, [selected, retry, data]);
  const source: any[] = selected ? rows : data.sessions;
  const subjects = new Map<string, string>();
  for (const row of source) subjects.set(row.course, row.subject + " · " + row.code);
  const records = source.filter(row => !subject || row.course === subject);
  const final = records.filter(row => row.state === "Final");
  const attended = final.reduce((sum, row) => sum + row.attended, 0);
  const term = terms.find(t => t.id === selected);
  return (
    <section className="panel history-view">
      <div className="fields">
        <label>Semester
          <select value={selected} onChange={event => {
            choose(event.target.value); setRows([]); selectSubject(""); more(25);
          }}>
            <option value="">Recent classes (up to 300)</option>
            {terms.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
        <label>Subject
          <select value={subject} onChange={event => {selectSubject(event.target.value); more(25);}}>
            <option value="">All subjects</option>
            {[...subjects].map(([id, title]) => <option key={id} value={id}>{title}</option>)}
          </select>
        </label>
      </div>
      {term && <small>{term.starts} – {term.ends}</small>}
      {!terms.length && <small>Semester dates have not been added by your administrator yet.</small>}
      {loading ? <p>Loading attendance…</p> : error ? (
        <p role="alert">{error} <button className="link" onClick={() => reload(retry+1)}>Retry</button></p>
      ) : <>
        <div className="line term-total">
          <b>{final.length ? pct(final)+"%" : "—"}</b>
          <span>{attended} of {final.length} finalized classes attended</span>
        </div>
        {!records.length && <p>No classes in this period.</p>}
        {records.slice(0,limit).map(row => (
          <button key={row.id} className="course jump" onClick={() => onSelect(row)}>
            <div className="grow">
              <b>{row.subject}</b>
              <small>{row.class_date || day(row.started)} · {row.kind}</small>
              {row.correction && <small>Correction {row.correction.toLowerCase()}</small>}
            </div>
            <Badge s={row.status}/><ChevronRight/>
          </button>
        ))}
        {records.length>limit && <button className="outline" onClick={() => more(limit+25)}>Show more</button>}
      </>}
    </section>
  );
}
