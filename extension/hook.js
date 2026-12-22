// Senandung Bridge: berjalan di dunia halaman (MAIN) pada open.spotify.com sejak document_start.
// Spotify tidak menaruh elemen audionya di DOM, jadi ditangkap saat play() dipanggil.
(() => {
  "use strict";
  const seen = new Set();
  const report = () => {
    const list = [...seen].filter((e) => e.readyState > 0 && Number.isFinite(e.duration) && e.duration > 0)
      .map((e) => ({ pos: e.currentTime, duration: e.duration, paused: e.paused || e.ended }));
    if (list.length) window.postMessage({ source: "senandung-hook", list }, location.origin);
  };
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function (...args) {
    if (!seen.has(this)) {
      seen.add(this);
      for (const ev of ["playing", "pause", "seeked", "ended"]) this.addEventListener(ev, report);
    }
    return play.apply(this, args);
  };
  setInterval(report, 250);
})();
