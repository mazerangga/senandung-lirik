"""Penghubung server jembatan ke Qt: memindahkan data dari thread HTTP ke thread UI lewat sinyal."""
import time

from PySide6.QtCore import QObject, QTimer, Signal

from .server import DEFAULT_PORT, BridgeServer

STALE_S = 6.0            # tanpa kabar dari extension selama ini = anggap tidak ada lagu dari browser


class QtBridge(QObject):
    updated = Signal(object)          # dict info pemutar, atau None (browser berhenti / tidak terdengar lagi)
    _incoming = Signal(object)

    def __init__(self, port=DEFAULT_PORT, version="dev"):
        super().__init__()
        self.server = BridgeServer(self._incoming.emit, port, version)
        self._incoming.connect(self._on_incoming)          # lintas thread -> antrean ke thread UI
        self._last = 0.0
        self._live = False
        self._timer = QTimer(self, interval=1000, timeout=self._check_stale)

    @property
    def port(self):
        return self.server.port

    def start(self):
        ok = self.server.start()
        if ok:
            self._timer.start()
        return ok

    def stop(self):
        self._timer.stop()
        self.server.stop()

    def _on_incoming(self, info):
        self._live = info is not None
        self._last = time.monotonic()
        self.updated.emit(info)

    def _check_stale(self):
        if self._live and time.monotonic() - self._last > STALE_S:
            self._live = False
            self.updated.emit(None)
