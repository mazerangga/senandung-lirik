"""Uji menyeluruh: POST dari 'extension' -> server lokal -> sinyal Qt -> OSD memuat lagu bersih."""
import json
import socket
import time
import urllib.request

import pytest
from PySide6.QtWidgets import QApplication

import senandung as S

EXT = "chrome-extension://abcdefghijklmnop"


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _post(port, path, body):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Origin": EXT, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.loads(r.read())


def _pump(app, cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def osd(monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(S, "make_backend", lambda get_filter: None)                  # tanpa pemutar desktop
    monkeypatch.setattr(S.Loader, "load", lambda self, *a, **k: None)                # tanpa jaringan
    cfg = S.Cfg()
    cfg.set("bridge_port", _free_port())
    cfg.set("browser_bridge", True)
    o = S.OSD(cfg, False)
    yield app, o, int(cfg.get("bridge_port"))
    o.quitting = True
    o.quit_app = lambda: None
    if o.bridge:
        o.bridge.stop()
    o.close()


def test_browser_track_reaches_osd_cleaned(osd):
    app, o, port = osd
    r = _post(port, "/track", {"title": "Mahalini - Sisa Rasa (Official Lyric Video)", "channel": "Mahalini Official",
                               "state": "playing", "position": 42.0, "duration": 215, "site": "youtube.com"})
    assert r == {"ok": True, "artist": "Mahalini", "title": "Sisa Rasa"}
    assert _pump(app, lambda: o.cur is not None)
    assert (o.cur["artist"], o.cur["title"], o.cur["length"]) == ("Mahalini", "Sisa Rasa", 215)
    assert o.play_state == "Playing" and o.player_name == "browser:youtube.com"
    assert o.track_key == "Mahalini|Sisa Rasa"


def test_stop_clears_track(osd):
    app, o, port = osd
    _post(port, "/track", {"title": "A - B", "state": "playing", "position": 1, "duration": 100})
    assert _pump(app, lambda: o.cur is not None)
    _post(port, "/stop", {})
    assert _pump(app, lambda: o.cur is None)


def test_desktop_player_beats_paused_tab():
    class Fake(S.OSD):
        def __init__(self):                              # hanya logika penggabungan sumber
            self._bridge_info = self._backend_info = None
            self.seen = []

        def on_info(self, info):
            self.seen.append(info)

    f = Fake()
    web_paused = {"state": "Paused", "title": "web"}
    web_play = {"state": "Playing", "title": "web"}
    desk_play = {"state": "Playing", "title": "desk"}
    desk_pause = {"state": "Paused", "title": "desk"}
    for bridge, desk, want in [(web_paused, desk_play, desk_play), (web_play, desk_play, web_play),
                               (web_paused, desk_pause, web_paused), (web_paused, None, web_paused),
                               (None, desk_play, desk_play), (None, None, None)]:
        f._bridge_info, f._backend_info = bridge, desk
        f._merge_sources()
        assert f.seen[-1] is want
