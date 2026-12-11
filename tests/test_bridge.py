import json
import threading
import urllib.error
import urllib.request

import pytest

from webbridge.server import BridgeServer, to_info

EXT = "chrome-extension://abcdefghijklmnop"


def _free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def bridge():
    got = []
    ev = threading.Event()

    def on_info(i):
        got.append(i)
        ev.set()

    srv = BridgeServer(on_info, _free_port(), "1.2.3")
    assert srv.start()
    yield srv, got, ev
    srv.stop()


def call(srv, method, path, body=None, origin=EXT, ctype="application/json", host=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(f"http://127.0.0.1:{srv.port}{path}", data=data, method=method)
    if origin:
        req.add_header("Origin", origin)
    if ctype:
        req.add_header("Content-Type", ctype)
    if host:
        req.add_header("Host", host)
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_to_info_cleans_and_converts():
    info = to_info({"title": "Mahalini - Sisa Rasa (Official Lyric Video)", "channel": "Mahalini Official",
                    "state": "playing", "position": 12.5, "duration": 215.4, "site": "YouTube.com"})
    assert (info["artist"], info["title"]) == ("Mahalini", "Sisa Rasa")
    assert info["state"] == "Playing" and info["pos"] == 12500.0 and info["length"] == 215
    assert info["clock"] is True and info["player"] == "browser:youtube.com"


@pytest.mark.parametrize("payload", [None, [], {}, {"title": ""}, {"title": "   "}, {"title": 5}])
def test_to_info_rejects_missing_title(payload):
    assert to_info(payload) is None


def test_to_info_without_position_means_no_clock():
    assert to_info({"title": "A - B", "state": "playing"})["clock"] is False             # kunci 'position' hilang
    assert to_info({"title": "A - B", "state": "playing", "position": None})["clock"] is False
    assert to_info({"title": "A - B", "state": "playing", "position": 0})["clock"] is True


def test_to_info_sanitizes_numbers():
    info = to_info({"title": "A - B", "position": float("nan"), "duration": 1e12, "state": "weird"})
    assert info["pos"] == 0.0 and info["length"] == 0 and info["state"] == "Stopped"


def test_ping_and_track_roundtrip(bridge):
    srv, got, ev = bridge
    code, _, body = call(srv, "GET", "/ping", origin=None, ctype=None)
    assert code == 200 and json.loads(body)["version"] == "1.2.3"
    code, hdr, body = call(srv, "POST", "/track", {"title": "Coldplay - Yellow (Official Video)",
                                                     "state": "paused", "position": 3, "duration": 270})
    assert code == 200 and json.loads(body) == {"ok": True, "artist": "Coldplay", "title": "Yellow"}
    assert hdr["Access-Control-Allow-Origin"] == EXT
    assert ev.wait(2) and got[-1]["title"] == "Yellow" and got[-1]["state"] == "Paused"


def test_stop_sends_none(bridge):
    srv, got, ev = bridge
    assert call(srv, "POST", "/stop", {})[0] == 200
    assert ev.wait(2) and got[-1] is None


def test_preflight(bridge):
    srv = bridge[0]
    code, hdr, _ = call(srv, "OPTIONS", "/track", ctype=None)
    assert code == 204 and "Content-Type" in hdr["Access-Control-Allow-Headers"]
    assert call(srv, "OPTIONS", "/track", origin="https://evil.example", ctype=None)[0] == 403


@pytest.mark.parametrize("origin", ["https://evil.example", "http://127.0.0.1:1234", "null", None])
def test_web_pages_cannot_post(bridge, origin):
    srv, got, _ = bridge
    code, hdr, _ = call(srv, "POST", "/track", {"title": "A - B"}, origin=origin)
    assert code == 403 and not got and "Access-Control-Allow-Origin" not in hdr


def test_no_origin_allowed_only_with_env(bridge, monkeypatch):
    srv, got, ev = bridge
    monkeypatch.setenv("SENANDUNG_BRIDGE_ALLOW_NO_ORIGIN", "1")
    assert call(srv, "POST", "/track", {"title": "A - B"}, origin=None)[0] == 200


def test_rejects_bad_requests(bridge):
    srv, got, _ = bridge
    assert call(srv, "POST", "/track", {"title": "A - B"}, ctype="text/plain")[0] == 415
    assert call(srv, "POST", "/track", raw=b"{not json")[0] == 400
    assert call(srv, "POST", "/track", raw=b"x" * 20000)[0] == 413
    assert call(srv, "POST", "/track", {"title": ""})[0] == 400
    assert call(srv, "POST", "/nope", {})[0] == 404
    assert call(srv, "GET", "/track", origin=None, ctype=None)[0] == 404
    assert call(srv, "GET", "/ping", origin=None, ctype=None, host="evil.example")[0] == 403    # DNS rebinding
    assert not got


def test_port_in_use_returns_false(bridge):
    srv = bridge[0]
    assert BridgeServer(lambda i: None, srv.port).start() is False
