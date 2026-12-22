// Senandung Bridge: content script. Membaca lagu yang sedang diputar di halaman (Media Session API,
// elemen <video>/<audio>) dan mengirim ke background.js tiap detik. Tidak mengirim URL atau isi halaman.
(() => {
  "use strict";
  if (window.__senandungBridge) return;
  window.__senandungBridge = true;

  const api = globalThis.browser ?? globalThis.chrome;
  const host = location.hostname.replace(/^www\./, "");
  const SITE = host === "music.youtube.com" ? host : host.endsWith("youtube.com") ? "youtube.com" : host;
  // Situs yang nama artisnya terstruktur dan dapat dipercaya. Selain itu (YouTube, SoundCloud) yang terbaca
  // hanya nama kanal/pengunggah, jadi dikirim sebagai 'channel' (petunjuk saja).
  const STRUCTURED = new Set(["music.youtube.com", "open.spotify.com", "deezer.com", "listen.tidal.com",
                              "music.apple.com"]);
  const IS_STRUCTURED = STRUCTURED.has(SITE) || SITE.endsWith(".bandcamp.com");
  // Spotify tidak menaruh pemutar audionya di DOM: baca bar "now playing", dan cek lebih sering.
  const SPOTIFY = SITE === "open.spotify.com";
  const TICK_MS = SPOTIFY ? 250 : 1000;
  let spPos = null, spMoved = 0;
  let hook = { at: 0, list: [] };            // waktu presisi dari hook.js
  if (SPOTIFY) window.addEventListener("message", (e) => {
    if (e.source !== window || !e.data || e.data.source !== "senandung-hook" || !Array.isArray(e.data.list)) return;
    const before = hook.list.map((m) => m.paused).join();
    hook = { at: Date.now(), list: e.data.list };
    if (before !== hook.list.map((m) => m.paused).join()) tick();      // jeda/putar: kirim seketika
  });
  let sentAny = false;

  const text = (el) => (el && el.textContent ? el.textContent.trim() : "");

  function sessionMeta() {
    const m = navigator.mediaSession && navigator.mediaSession.metadata;
    return m ? { title: m.title || "", artist: m.artist || "", album: m.album || "" } : null;
  }

  function pickMedia() {
    const els = [...document.querySelectorAll("video, audio")].filter((e) =>
      e.readyState > 0 && Number.isFinite(e.duration) && e.duration > 0 && e.duration < 86400 &&
      !e.closest("ytd-video-preview"));            // pratinjau saat kursor di atas thumbnail YouTube
    if (!els.length) return null;
    els.sort((a, b) => (b.paused ? 0 : 1) - (a.paused ? 0 : 1) || b.duration - a.duration);
    return els[0];
  }

  function adShowing() {
    if (document.querySelector(".html5-video-player.ad-showing")) return true;          // YouTube
    const t = (sessionMeta() || {}).title || "";
    return SITE === "open.spotify.com" && /^advertisement$/i.test(t.trim());               // Spotify
  }

  function readTrack() {
    const meta = sessionMeta();
    let title = meta ? meta.title : "";
    let who = meta ? meta.artist : "";
    if (!title) {                                                  // cadangan bila situs tak mengisi Media Session
      if (SITE.endsWith("youtube.com")) {
        title = text(document.querySelector("ytd-watch-metadata h1")) ||
                document.title.replace(/^\(\d+\)\s*/, "").replace(/\s*-\s*YouTube( Music)?$/, "");
        who = text(document.querySelector("ytd-watch-metadata ytd-channel-name a, #owner #channel-name a"));
      } else {
        title = document.title;
      }
    }
    return title ? { title, who, album: meta ? meta.album : "" } : null;
  }

  const byId = (id) => text(document.querySelector(`[data-testid="${id}"]`));
  const seconds = (t) => /^-?\d+(:\d\d)+$/.test(t)
    ? t.replace("-", "").split(":").reduce((a, n) => a * 60 + Number(n), 0) : null;

  function spotifySnapshot() {
    const meta = sessionMeta() || {};
    const title = byId("context-item-info-title") || meta.title;
    const shown = byId("playback-position");
    const pos = seconds(shown);
    if (!title || pos === null || adShowing()) return null;
    const now = Date.now();
    if (spPos !== null && pos !== spPos) spMoved = now;       // angka waktu berjalan = sedang memutar
    spPos = pos;
    const playing = now - spMoved < 1600;
    const right = byId("playback-duration");
    const len = seconds(right) || 0;
    const duration = right.startsWith("-") ? pos + len : len;   // "-1:23" = sisa waktu
    // Pakai elemen audio hanya bila cocok dengan bar pemutar (bukan video Canvas / lagu berikutnya).
    const fits = now - hook.at < 1500 ? hook.list.filter((m) =>
      Math.abs(m.duration - duration) < 2 && Math.abs(m.pos - pos) < 3) : [];
    const media = fits.find((m) => !m.paused) || fits[0];
    return {
      site: SITE,
      title,
      artist: byId("context-item-info-artist") || meta.artist || "",
      album: meta.album || "",
      state: (media ? !media.paused : playing) ? "playing" : "paused",
      position: media ? media.pos : pos + (playing ? Math.min((now - spMoved) / 1000, 0.99) : 0),
      duration,
    };
  }

  function snapshot() {
    if (SPOTIFY) return spotifySnapshot();
    const el = pickMedia();
    const tr = el && !adShowing() ? readTrack() : null;
    if (!el || !tr) return null;
    const data = {
      site: SITE,
      title: tr.title,
      album: tr.album,
      state: el.paused || el.ended ? "paused" : "playing",
      position: el.currentTime,
      duration: el.duration,
    };
    data[IS_STRUCTURED ? "artist" : "channel"] = tr.who;
    return data;
  }

  function tick() {
    let data = null;
    try { data = snapshot(); } catch (_) { /* halaman belum siap */ }
    try {
      if (data) {
        sentAny = true;
        api.runtime.sendMessage({ type: "track", data });
      } else if (sentAny) {
        sentAny = false;
        api.runtime.sendMessage({ type: "gone" });
      }
    } catch (_) { /* extension dimuat ulang: konteks lama tidak valid */ }
  }

  setInterval(tick, TICK_MS);
  for (const ev of ["play", "pause", "seeked", "ended", "loadedmetadata"]) {
    document.addEventListener(ev, () => setTimeout(tick, 50), true);   // event media tidak menggelembung: fase capture
  }
  window.addEventListener("pagehide", () => {
    try { if (sentAny) api.runtime.sendMessage({ type: "gone" }); } catch (_) { /* abaikan */ }
  });
})();
