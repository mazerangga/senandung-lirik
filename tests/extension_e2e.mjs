// Menjalankan background.js dan content.js ASLI di Node dengan API browser palsu.
// Pemakaian: node tests/extension_e2e.mjs <port server Senandung>
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const port = Number(process.argv[2]);
const dir = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "extension");
const EXT = "chrome-extension://abcdefghijklmnop";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// fetch minimal berbasis http: header Origin bebas diatur (fetch asli di browser mengisinya sendiri)
function shimFetch(url, init = {}) {
  return new Promise((resolve, reject) => {
    const req = http.request(url, { method: init.method || "GET", headers: { Origin: EXT, ...(init.headers || {}) } }, (res) => {
      let buf = "";
      res.on("data", (c) => (buf += c));
      res.on("end", () => resolve({ ok: res.statusCode < 300, status: res.statusCode, json: async () => JSON.parse(buf) }));
    });
    req.on("error", reject);
    req.end(init.body);
  });
}

function load(file, globals) {
  const ctx = vm.createContext({ console, Date, Promise, JSON, Number, String, Object, Map, Set, Math, Error, fetch: shimFetch,
                                 AbortSignal: { timeout: () => undefined }, ...globals });
  vm.runInContext(fs.readFileSync(path.join(dir, file), "utf8"), ctx, { filename: file });
  return ctx;
}

// ------------------------------------------------------------------ background.js
let onMsg;
let onRemoved;
load("background.js", {
  chrome: {
    storage: { local: { get: async (d) => ({ ...d, port }), set: async () => {} }, onChanged: { addListener() {} } },
    runtime: { onMessage: { addListener: (f) => (onMsg = f) } },
    tabs: { onRemoved: { addListener: (f) => (onRemoved = f) } },
  },
});
const send = (tabId, msg) => onMsg(msg, { tab: { id: tabId } }, () => {});
const yt = { site: "youtube.com", title: "Mahalini - Sisa Rasa (Official Lyric Video)", channel: "Mahalini Official",
             state: "playing", position: 12.5, duration: 215 };
const sp = { site: "open.spotify.com", title: "Numb", artist: "Linkin Park", state: "paused", position: 3, duration: 185 };

send(1, { type: "track", data: yt });            await sleep(400);
send(2, { type: "track", data: sp });            await sleep(400);   // tab 1 masih memutar: tetap menang
send(1, { type: "gone" });                       await sleep(400);   // tersisa Spotify yang dijeda
onRemoved(2);                                    await sleep(400);   // tab ditutup: Senandung diberi tahu berhenti

// ------------------------------------------------------------------ content.js
function runContent({ hostname, meta, adShowing = false }) {
  const sent = [];
  let tick;
  const video = { paused: false, ended: false, currentTime: 12.3, duration: 200, readyState: 4, closest: () => null };
  load("content.js", {
    window: { addEventListener() {} },
    location: { hostname },
    navigator: { mediaSession: { metadata: meta } },
    document: {
      title: "x", querySelectorAll: () => [video], addEventListener() {},
      querySelector: (sel) => (adShowing && sel.includes("ad-showing") ? {} : null),
    },
    setInterval: (fn) => (tick = fn),
    setTimeout,
    chrome: { runtime: { sendMessage: (m) => sent.push(m) } },
  });
  tick();
  return { sent, tick, video };
}

let r = runContent({ hostname: "www.youtube.com", meta: { title: "A - B (Official Video)", artist: "Chan", album: "" } });
assert.deepEqual(JSON.parse(JSON.stringify(r.sent[0].data)), { site: "youtube.com", title: "A - B (Official Video)", album: "", state: "playing",
                                   position: 12.3, duration: 200, channel: "Chan" });          // YouTube: kanal, bukan artis
r = runContent({ hostname: "music.youtube.com", meta: { title: "Song", artist: "Singer", album: "Alb" } });
assert.equal(r.sent[0].data.artist, "Singer");
assert.equal(r.sent[0].data.channel, undefined);                                                  // YT Music: artis terstruktur
r = runContent({ hostname: "open.spotify.com", meta: { title: "Advertisement", artist: "Spotify" }, adShowing: false });
assert.equal(r.sent.length, 0);                                                                   // iklan Spotify dilewati
r = runContent({ hostname: "www.youtube.com", meta: { title: "Ad", artist: "Brand" }, adShowing: true });
assert.equal(r.sent.length, 0);                                                                   // iklan YouTube dilewati
r = runContent({ hostname: "soundcloud.com", meta: { title: "T", artist: "U" } });
r.video.paused = true; r.tick();
assert.equal(r.sent[1].data.state, "paused");
console.log("OK");
