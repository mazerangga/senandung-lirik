const api = globalThis.browser ?? globalThis.chrome;
const id = /^id\b/i.test(navigator.language);
const T = {
  connected: id ? "Terhubung ke Senandung" : "Connected to Senandung",
  offline: id ? "Senandung tidak terjangkau" : "Senandung is not reachable",
  disabled: id ? "Dimatikan" : "Turned off",
  enabled: id ? "Kirim lagu ke Senandung" : "Send songs to Senandung",
  port: id ? "Port" : "Port",
  hintOffline: id ? "Jalankan Senandung, dan pastikan portnya sama dengan di Pengaturan." :
                    "Start Senandung and make sure its port matches the Settings.",
  hintOk: id ? "Putar lagu di YouTube, Spotify, SoundCloud, dll. Liriknya muncul di Senandung." :
               "Play a song on YouTube, Spotify, SoundCloud, etc. Lyrics appear in Senandung.",
};
const $ = (k) => document.getElementById(k);
$("lbl-enabled").textContent = T.enabled;
$("lbl-port").textContent = T.port;

async function ping(port) {
  try {
    const r = await fetch(`http://127.0.0.1:${port}/ping`, { signal: AbortSignal.timeout(1500) });
    const j = await r.json();
    return j && j.app === "senandung" ? j : null;
  } catch (_) { return null; }
}

async function render() {
  const st = await api.runtime.sendMessage({ type: "status" });
  const s = st.settings;
  $("enabled").checked = s.enabled;
  if (document.activeElement !== $("port")) $("port").value = s.port;
  const alive = s.enabled ? await ping(s.port) : null;
  const el = $("state");
  el.className = "state " + (!s.enabled ? "" : alive ? "ok" : "bad");
  el.textContent = !s.enabled ? T.disabled : alive ? `${T.connected} ${alive.version && alive.version !== "dev" ? alive.version : ""}`.trim() : T.offline;
  $("hint").textContent = !s.enabled ? "" : alive ? T.hintOk : T.hintOffline;
  const has = alive && st.title;
  $("now").hidden = !has;
  if (has) {
    $("clean").textContent = st.artist ? `${st.artist} – ${st.title}` : st.title;
    $("raw").textContent = st.raw !== st.title ? st.raw : "";
  }
}

$("enabled").addEventListener("change", async () => { await api.storage.local.set({ enabled: $("enabled").checked }); render(); });
$("port").addEventListener("change", async () => {
  const p = Math.round(Number($("port").value));
  if (p >= 1024 && p <= 65535) await api.storage.local.set({ port: p });
  render();
});
render();
setInterval(render, 1500);
