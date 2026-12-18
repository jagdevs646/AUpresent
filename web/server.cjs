// HTTP fan-in for synchronized scans. No response is acknowledged from memory.
// Next handles pages and ordinary API rewrites. Internal messages never carry
// passwords, raw session cookies, or client-supplied arrival timestamps.
const http = require("node:http");
const { createHmac, createHash } = require("node:crypto");
const next = require("next");
const secret = process.env.INGRESS_KEY;
if (!secret || secret.length < 32)
  throw Error("Set INGRESS_KEY in both server processes");
const endpoint = new URL(
  "/internal/intake",
  process.env.API_ORIGIN || "http://127.0.0.1:8100",
);
const limit = Number(process.env.INTAKE_CAPACITY || 16000);
if (!Number.isSafeInteger(limit) || limit < 1)
  throw Error("INTAKE_CAPACITY must be a positive integer");
const parallel = 6,
  size = 100;
const queue = [];
let running = 0,
  outstanding = 0,
  timer;
const unavailable = [503, { detail: "Temporarily busy. Retry the same scan." }];
function respond(res, [code, value]) {
  if (res.destroyed || res.writableEnded) return;
  const headers = {
    "Content-Type": "application/json",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
  };
  if (code === 503 || code === 429) headers["Retry-After"] = "3";
  res.writeHead(code, headers);
  res.end(JSON.stringify(value));
}
async function send(batch) {
  const payload = JSON.stringify(batch.map((b) => b.row));
  const mac = createHmac("sha256", secret).update(payload).digest("hex");
  let results;
  try {
    const answer = await fetch(endpoint, {
      method: "POST",
      body: payload,
      signal: AbortSignal.timeout(20000),
      headers: {
        "Content-Type": "application/json",
        "X-Rollcall": "1",
        "X-Ingress": mac,
      },
      redirect: "error",
    });
    if (!answer.ok) throw Error("Intake HTTP " + answer.status);
    results = await answer.json();
    if (!Array.isArray(results) || results.length !== batch.length)
      throw Error("Invalid intake response");
  } catch (e) {
    results = null;
    console.error("Receipt batch unavailable", e.message);
  }
  outstanding -= batch.length;
  batch.forEach(({ res }, i) => respond(res, results?.[i] || unavailable));
}
function flush() {
  clearTimeout(timer);
  timer = null;
  while (queue.length && running < parallel) {
    running++;
    send(queue.splice(0, size)).finally(() => {
      running--;
      flush();
    });
  }
}
function submit(req, res) {
  if (req.headers["x-rollcall"] !== "1")
    return respond(res, [403, { detail: "Client header required" }]);
  const cookie = /(?:^|;\s*)session=([a-zA-Z0-9_-]{40,90})(?:;|$)/.exec(
    req.headers.cookie || "",
  );
  if (!cookie) return respond(res, [401, { detail: "Sign in to continue" }]);
  if (outstanding >= limit) return respond(res, unavailable);
  // Count actual requests, even when a timer flushes a partially filled batch.
  // Keep disconnected clients charged until their batch finishes.
  outstanding++;
  const chunks = [];
  let length = 0;
  req.on("data", (part) => {
    length += part.length;
    if (length <= 8192) chunks.push(part);
  });
  req.on("close", () => {
    if (!req.complete) outstanding--;
  });
  req.on("end", () => {
    const received = Date.now();
    if (length > 8192) {
      outstanding--;
      return respond(res, [413, { detail: "Too large" }]);
    }
    let body;
    try {
      body = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    } catch {
      outstanding--;
      return respond(res, [422, { detail: "Malformed scan" }]);
    }
    const token = createHash("sha256").update(cookie[1]).digest("hex");
    queue.push({
      row: [
        token,
        received,
        body,
        req.socket.remoteAddress,
        req.url.split("?")[0] === "/api/receipt",
      ],
      res,
    });
    if (queue.length >= size && running < parallel) flush();
    else if (!timer && running < parallel) timer = setTimeout(flush, 6);
  });
}
const app = next({ dev: false, dir: process.env.NEXT_DIR || __dirname });
const handle = app.getRequestHandler();
app.prepare().then(() => {
  const server = http.createServer(
    { requestTimeout: 65000, headersTimeout: 60000 },
    (req, res) => {
      if (
        req.method === "POST" &&
        ["/api/submit", "/api/receipt"].includes(req.url.split("?")[0])
      )
        return submit(req, res);
      return handle(req, res);
    },
  );
  server.listen(
    Number(process.env.PORT || 3000),
    process.env.BIND_HOST || "0.0.0.0",
  );
});
