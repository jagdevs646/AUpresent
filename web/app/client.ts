export async function api(path: string, data?: unknown) {
  const res = await fetch(
    "/api/" + path,
    data === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Rollcall": "1" },
          body: JSON.stringify(data),
        },
  );
  const value = await res.json().catch(() => null);
  if (!res.ok)
    throw new Error(value?.detail || "Service unavailable. Please retry.");
  return value;
}
export function locate(): Promise<any> {
  return new Promise((resolve) =>
    navigator.geolocation
      ? navigator.geolocation.getCurrentPosition(
          (p) =>
            resolve({
              lat: p.coords.latitude,
              lon: p.coords.longitude,
              accuracy: p.coords.accuracy,
              at: p.timestamp / 1000,
            }),
          () => resolve(null),
          { enableHighAccuracy: true, maximumAge: 10000, timeout: 4500 },
        )
      : resolve(null),
  );
}
const enc = new TextEncoder();
function b64(data: ArrayBuffer) {
  return btoa(String.fromCharCode(...new Uint8Array(data)));
}
async function store(key: string, value?: any): Promise<any> {
  const db = await new Promise<IDBDatabase>((ok, no) => {
    let r = indexedDB.open("rollcall", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("vault");
    r.onsuccess = () => ok(r.result);
    r.onerror = () => no(r.error);
  });
  return new Promise((ok, no) => {
    const tx = db.transaction("vault", "readwrite"),
      s = tx.objectStore("vault"),
      r =
        value === undefined
          ? s.get(key)
          : value === null
            ? s.delete(key)
            : s.put(value, key);
    tx.oncomplete = () => {
      db.close();
      ok(r.result);
    };
    tx.onabort = () => no(tx.error);
  });
}
async function keys() {
  let k = await store("keys");
  if (!k) {
    const pair = await crypto.subtle.generateKey(
      { name: "ECDSA", namedCurve: "P-256" },
      false,
      ["sign", "verify"],
    );
    k = {
      priv: pair.privateKey,
      key: b64(await crypto.subtle.exportKey("raw", pair.publicKey)),
      aes: await crypto.subtle.generateKey(
        { name: "AES-GCM", length: 256 },
        false,
        ["encrypt", "decrypt"],
      ),
    };
    await store("keys", k);
  }
  return k;
}
export async function register(id: string) {
  const { key, priv } = await keys();
  const data = JSON.stringify({ register: id });
  const signature = b64(
    await crypto.subtle.sign(
      { name: "ECDSA", hash: "SHA-256" },
      priv,
      enc.encode(data),
    ),
  );
  const { trusted } = await api("register", { key, data, signature });
  await store("registered" + id, key);
  return trusted;
}
export async function saveScan(id: string, token: string, fix: any) {
  const k = await keys();
  if ((await store("registered" + id)) !== k.key)
    throw Error("Register online before scanning");
  const uid = crypto.randomUUID(),
    data = JSON.stringify({
      student: id,
      id: uid,
      token,
      fix,
      scanned: Date.now() / 1000,
    });
  const signature = b64(
    await crypto.subtle.sign(
      { name: "ECDSA", hash: "SHA-256" },
      k.priv,
      enc.encode(data),
    ),
  );
  const body = { key: k.key, data, signature };
  const iv = crypto.getRandomValues(new Uint8Array(12)),
    cipher = await crypto.subtle.encrypt(
      { name: "AES-GCM", iv },
      k.aes,
      enc.encode(JSON.stringify(body)),
    );
  await store("scan" + id + uid, { iv, cipher });
  return sync(id, uid);
}
export async function sync(
  id: string,
  live?: string,
  received?: (record: any) => void,
) {
  return navigator.locks.request("sync" + id, async () => {
    const db = await new Promise<IDBDatabase>((ok, no) => {
      const r = indexedDB.open("rollcall", 1);
      r.onupgradeneeded = () => r.result.createObjectStore("vault");
      r.onsuccess = () => ok(r.result);
      r.onerror = () => no(r.error);
    });
    const names = await new Promise<any[]>((ok, no) => {
      const r = db.transaction("vault").objectStore("vault").getAllKeys();
      r.onsuccess = () => ok(r.result);
      r.onerror = () => no(r.error);
    });
    db.close();
    const messages = [];
    for (const name of names.filter((n) => n.startsWith("scan" + id))) {
      const { iv, cipher, queued } = await store(name);
      const body = JSON.parse(
        new TextDecoder().decode(
          await crypto.subtle.decrypt(
            { name: "AES-GCM", iv },
            (await keys()).aes,
            cipher,
          ),
        ),
      );
      try {
        const res = await fetch(queued ? "/api/receipt" : "/api/submit", {
          signal: AbortSignal.timeout(35000),
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Rollcall": "1" },
          body: JSON.stringify(
            queued
              ? { id: JSON.parse(body.data).id }
              : {
                  ...body,
                  offline: name !== "scan" + id + live,
                },
          ),
        });
        if (
          res.status >= 500 ||
          [401, 429].includes(res.status) ||
          (queued && !res.ok)
        )
          throw Error();
        const result = await res.json();
        messages.push(result.status || result.detail);
        // Keep the encrypted payload until an authoritative result is returned.
        if (res.status === 202) {
          if (!queued) await store(name, { iv, cipher, queued: true });
        } else {
          if (result.record) received?.(result.record);
          await store(name, null);
        }
      } catch {
        messages.push(queued ? "Processing" : "Pending synchronization");
      }
    }
    return messages.join(" · ");
  });
}
