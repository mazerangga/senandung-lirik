// Senandung Bridge: background. Mengumpulkan laporan dari semua tab, memilih satu lagu (yang sedang
// diputar, lalu yang terbaru) dan mengirimnya ke Senandung di http://127.0.0.1:<port>.
const api = globalThis.browser ?? globalThis.chrome;

const DEFAULTS = { enabled: true, port: 47653 };
const FRESH_MS = 4000;          // laporan tab yang lebih tua dari ini dianggap basi
const RETRY_MS = 5000;          // jeda mencoba lagi setelah Senandung tidak terjangkau

const tabs = new Map();         // tabId -> { t, data }
let settings = { ...DEFAULTS };
let sentActive = false;         // Senandung sedang memegang lagu dari kita (perlu /stop saat berhenti)
let nextTry = 0;
let lastKey = "";
let lastSend = 0;
const status = { connected: false, artist: "", title: "", raw: "", site: "", error: "" };

const ready = (async () => {
  try {
    const got = await api.storage.local.get(DEFAULTS);
    settings = { ...DEFAULTS, ...got };
  } catch (_) { /* pakai bawaan */ }
})();

api.storage.onChanged.addListener((changes) => {
  for (const k of Object.keys(DEFAULTS)) if (changes[k]) settings[k] = changes[k].newValue;
  nextTry = 0;
  if (!settings.enabled) post("/stop", {}).catch(() => {});
});

function base() { return `http://127.0.0.1:${settings.port}`; }

async function post(path, body) {
  const res = await fetch(base() + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(2000),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function pickBest(now) {
  let best = null;
  for (const [id, e] of tabs) {
    if (now - e.t > FRESH_MS) { tabs.delete(id); continue; }
    const playing = e.data.state === "playing";
    if (!best || (playing && !best.playing) || (playing === best.playing && e.t > best.t)) {
      best = { playing, t: e.t, data: e.data };
    }
  }
  return best && best.data;
}

async function flush() {
  await ready;
  const now = Date.now();
  if (!settings.enabled || now < nextTry) return;
  const data = pickBest(now);
  try {
    if (data) {
      const key = `${data.site}|${data.title}|${data.state}`;
      if (key === lastKey && now - lastSend < 300) return;         // dua laporan beruntun yang sama
      lastKey = key;
      lastSend = now;
      const r = await post("/track", data);
      sentActive = true;
      Object.assign(status, { connected: true, artist: r.artist || "", title: r.title || "",
                              raw: data.title, site: data.site, error: "" });
    } else if (sentActive) {
      sentActive = false;
      lastKey = "";
      await post("/stop", {});
      Object.assign(status, { connected: true, artist: "", title: "", raw: "", site: "", error: "" });
    }
  } catch (e) {
    nextTry = Date.now() + RETRY_MS;                                // Senandung belum jalan: diam dan coba lagi nanti
    status.connected = false;
    status.error = String(e && e.message || e);
  }
}

api.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === "status") {
    sendResponse({ ...status, settings });
    return false;
  }
  const id = sender && sender.tab && sender.tab.id;
  if (id === undefined || !msg) return false;
  if (msg.type === "track" && msg.data && typeof msg.data.title === "string") {
    tabs.set(id, { t: Date.now(), data: msg.data });
  } else if (msg.type === "gone") {
    tabs.delete(id);
  } else {
    return false;
  }
  flush();
  return false;
});

api.tabs.onRemoved.addListener((id) => { if (tabs.delete(id)) flush(); });
