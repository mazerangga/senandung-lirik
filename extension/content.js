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
  const TICK_MS = 1000;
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

  function snapshot() {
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
