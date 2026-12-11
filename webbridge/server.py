"""Server HTTP lokal (127.0.0.1) yang menerima lagu dari extension browser.

Keamanan, karena port lokal bisa dijangkau skrip dari halaman web mana pun:
  * hanya mendengarkan di 127.0.0.1;
  * header Host harus 127.0.0.1/localhost (menolak DNS rebinding);
  * POST hanya diterima bila Origin berupa extension (chrome-extension://, moz-extension://, ...).
    Halaman web selalu mengirim Origin http(s)://..., yang tidak bisa dipalsukan oleh skrip halaman;
  * Content-Type harus application/json (memaksa preflight CORS bagi halaman web);
  * ukuran isi dibatasi 16 KB; CORS hanya dibuka untuk origin extension.
Proses lain milik pengguna yang sama tetap bisa mengirim data (sama tepercayanya dengan playerctl), tetapi
harus memalsukan header Origin; untuk uji manual set SENANDUNG_BRIDGE_ALLOW_NO_ORIGIN=1.
"""
import json
import math
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .cleaner import clean_track

DEFAULT_PORT = 47653
API_VERSION = 1
MAX_BODY = 16 * 1024
EXTENSION_ORIGINS = ("chrome-extension://", "moz-extension://", "extension://", "safari-web-extension://")
_STATES = {"playing": "Playing", "paused": "Paused", "stopped": "Stopped"}
_BAD = object()          # penanda: isi POST tidak valid dan jawaban galat sudah dikirim


def _text(v, limit=300):
    return re.sub(r"\s+", " ", v).strip()[:limit] if isinstance(v, str) else ""


def _number(v, lo, hi):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if math.isfinite(f) and lo <= f <= hi else 0.0


def to_info(payload):
    """Isi POST /track -> dict info pemutar yang sama bentuknya dengan backend playerctl/SMTC
    (state, pos dalam ms, length dalam detik, artist, title, ...). None bila tidak ada judul."""
    if not isinstance(payload, dict):
        return None
    title = _text(payload.get("title"))
    if not title:
        return None
    res = clean_track(title, _text(payload.get("artist")), _text(payload.get("channel")))
    site = re.sub(r"[^a-z0-9.-]", "", _text(payload.get("site"), 40).lower()) or "web"
    return {
        "state": _STATES.get(_text(payload.get("state"), 12).lower(), "Stopped"),
        "pos": _number(payload.get("position"), 0, 86400) * 1000.0,
        "length": int(round(_number(payload.get("duration"), 0, 86400))),
        "clock": payload.get("position") is not None,      # tanpa posisi: Senandung menghitung sendiri
        "artist": res.artist,
        "title": res.title,
        "player": f"browser:{site}",
        "path": "",
        "raw_title": title,
    }


class BridgeServer:
    """on_info(dict) dipanggil dari thread server untuk tiap /track; on_info(None) untuk /stop.
    Pemanggil bertanggung jawab memindahkannya ke thread UI (lihat webbridge.qt)."""

    def __init__(self, on_info, port=DEFAULT_PORT, version="dev", host="127.0.0.1"):
        self.on_info, self.port, self.version, self.host = on_info, int(port), version, host
        self.httpd = None
        self.thread = None

    def start(self):
        """True bila berjalan; False bila port dipakai (mis. Senandung kedua) atau gagal dibuka."""
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            server_version = "Senandung"

            def log_message(self, *args):          # senyap: polling tiap detik
                pass

            # ---- pembantu
            def _origin_ok(self):
                origin = self.headers.get("Origin", "")
                return origin.startswith(EXTENSION_ORIGINS) or (
                    not origin and os.environ.get("SENANDUNG_BRIDGE_ALLOW_NO_ORIGIN") == "1")

            def _host_ok(self):
                host = (self.headers.get("Host") or "").lower()
                return host in (f"127.0.0.1:{server.port}", f"localhost:{server.port}", "127.0.0.1", "localhost")

            def _send(self, code, body=None):
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(code)
                origin = self.headers.get("Origin", "")
                if origin.startswith(EXTENSION_ORIGINS):
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                    self.send_header("Access-Control-Allow-Headers", "Content-Type")
                    self.send_header("Access-Control-Allow-Private-Network", "true")
                    self.send_header("Access-Control-Max-Age", "600")
                    self.send_header("Vary", "Origin")
                if body is not None:
                    self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                if data:
                    self.wfile.write(data)

            def _read_json(self):
                if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
                    self._send(415, {"ok": False, "error": "content-type"})
                    return _BAD
                try:
                    n = int(self.headers.get("Content-Length") or "0")
                except ValueError:
                    n = -1
                if not 0 <= n <= MAX_BODY:
                    self._send(413, {"ok": False, "error": "size"})
                    return _BAD
                try:
                    return json.loads(self.rfile.read(n) or b"null")
                except (ValueError, UnicodeDecodeError):
                    self._send(400, {"ok": False, "error": "json"})
                    return _BAD

            # ---- metode
            def do_OPTIONS(self):
                self._send(204 if self._host_ok() and self._origin_ok() else 403)

            def do_GET(self):
                if not self._host_ok():
                    return self._send(403, {"ok": False, "error": "host"})
                if self.path.split("?")[0] != "/ping":
                    return self._send(404, {"ok": False, "error": "not found"})
                # tanpa Access-Control-Allow-Origin untuk halaman web: hanya extension yang bisa membaca
                self._send(200, {"ok": True, "app": "senandung", "api": API_VERSION, "version": server.version})

            def do_POST(self):
                if not (self._host_ok() and self._origin_ok()):
                    return self._send(403, {"ok": False, "error": "forbidden"})
                path = self.path.split("?")[0]
                if path not in ("/track", "/stop"):
                    return self._send(404, {"ok": False, "error": "not found"})
                payload = self._read_json()
                if payload is _BAD:
                    return                                  # galat sudah dijawab oleh _read_json
                if path == "/stop":
                    server.on_info(None)
                    return self._send(200, {"ok": True})
                info = to_info(payload)
                if info is None:
                    return self._send(400, {"ok": False, "error": "no title"})
                server.on_info(info)
                self._send(200, {"ok": True, "artist": info["artist"], "title": info["title"]})

        try:
            self.httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        except OSError:
            self.httpd = None
            return False
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="senandung-bridge", daemon=True)
        self.thread.start()
        return True

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
