import { useState } from "react";
import { api } from "./client";

function download(file: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(file);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
export function Export({ rows }: any) {
  const [format, set] = useState("csv"),
    [error, msg] = useState("");
  async function save() {
    msg("");
    try {
      const result = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Rollcall": "1" },
        body: JSON.stringify({ ids: rows.map((s: any) => s.id), format }),
      });
      if (!result.ok)
        throw Error("Export failed. Refresh the report and try again.");
      download(await result.blob(), "attendance." + format);
    } catch (e: any) {
      msg(e.message);
    }
  }
  return (
    <>
      <select
        value={format}
        aria-label="Export format"
        onChange={(e) => set(e.target.value)}
      >
        <option value="csv">CSV</option>
        <option value="xlsx">Excel</option>
        <option value="pdf">PDF</option>
      </select>
      <button className="outline" disabled={!rows.length} onClick={save}>
        Export
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
export function ImportPeople({ refresh, notify }: any) {
  const [upload, file] = useState<any>(),
    [result, show] = useState<any>(),
    [error, msg] = useState(""),
    [busy, set] = useState(false);
  async function submit(data: any, commit = false) {
    set(true);
    msg("");
    try {
      const r = await api("import", { ...data, commit });
      if (r.saved) {
        await refresh();
        notify("Imported " + r.count + " disabled accounts");
        file(null);
        show(null);
      } else show(r);
    } catch (e: any) {
      msg(e.message);
    } finally {
      set(false);
    }
  }
  return (
    <section className="panel">
      <h2>Import university members</h2>
      <p>
        Choose a CSV or XLSX file with text columns <b>identifier,name,role</b>.
        Use student or faculty. Up to 200 rows and 45 KiB. Set passwords and
        enable imported accounts individually.
      </p>
      <input
        type="file"
        accept=".csv,.xlsx"
        disabled={busy}
        onChange={async (e) => {
          const f = e.target.files?.[0];
          show(null);
          file(null);
          msg("");
          e.target.value = "";
          if (!f) return;
          if (f.size > 46080) {
            msg("Split this file into smaller batches.");
            return;
          }
          const data = {
            format: f.name.split(".").pop()?.toLowerCase(),
            data: btoa(
              String.fromCharCode(...new Uint8Array(await f.arrayBuffer())),
            ),
          };
          file(data);
          submit(data);
        }}
      />
      {busy && <p>Processing…</p>}
      {error && <p role="alert">{error}</p>}
      {result && (
        <>
          <p>
            {result.count} valid · {result.errors.length} errors
          </p>
          {result.errors.length ? (
            <>
              <p role="alert">
                {result.errors
                  .slice(0, 5)
                  .map(([n, e]: any) => "Row " + n + " — " + e)
                  .join(" · ")}
              </p>
              <button
                className="outline"
                onClick={() =>
                  download(
                    new Blob([
                      "Row,Issue\n" +
                        result.errors
                          .map(([n, e]: any) => n + ',"' + e + '"')
                          .join("\n"),
                    ]),
                    "errors.csv",
                  )
                }
              >
                Download errors
              </button>
            </>
          ) : (
            <>
              <p>{result.preview.map((r: any) => r.join(" · ")).join(" / ")}</p>
              <button
                disabled={busy}
                className="primary"
                onClick={() => submit(upload, true)}
              >
                Import {result.count} accounts
              </button>
            </>
          )}
        </>
      )}
    </section>
  );
}
