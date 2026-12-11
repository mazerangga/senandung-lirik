"""Menjalankan kode extension asli (Node) terhadap server jembatan Python yang sebenarnya."""
import shutil
import socket
import subprocess
import threading
from pathlib import Path

import pytest

from webbridge.server import BridgeServer

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js tidak terpasang")
def test_extension_talks_to_bridge():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    got, lock = [], threading.Lock()

    def on_info(i):
        with lock:
            got.append(i)

    srv = BridgeServer(on_info, port)
    assert srv.start()
    try:
        out = subprocess.run(["node", str(ROOT / "tests" / "extension_e2e.mjs"), str(port)],
                             capture_output=True, text=True, timeout=30)
    finally:
        srv.stop()
    assert out.returncode == 0, out.stdout + out.stderr
    assert out.stdout.strip().endswith("OK")
    seq = [(i["artist"], i["title"], i["state"], i["player"]) if i else None for i in got]
    seq = [x for n, x in enumerate(seq) if n == 0 or x != seq[n - 1]]        # detak berulang tiap detik digabung
    assert seq == [
        ("Mahalini", "Sisa Rasa", "Playing", "browser:youtube.com"),         # judul YouTube dibersihkan; tab Spotify
                                                                             # yang dijeda tidak mengalahkannya
        ("Linkin Park", "Numb", "Paused", "browser:open.spotify.com"),       # tab 1 hilang: tab Spotify yang dijeda
        None,                                                                # semua tab hilang: /stop
    ]
    assert got[0]["pos"] == 12500.0 and got[0]["length"] == 215
