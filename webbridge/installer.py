"""Pasang extension browser dari dalam Senandung (stdlib saja, tanpa Qt).

Batasan yang sengaja dari Chrome, Edge, dan Firefox: extension di luar toko resmi tidak boleh
terpasang diam-diam. Jadi yang bisa dilakukan aplikasi adalah mengerjakan semua langkah membosankan:
mendeteksi browser, menyiapkan berkas di folder tetap, lalu membuka browser tepat di halaman yang benar.

    toko    : bila STORE_URLS terisi, browser dibuka di halaman toko (cukup satu klik "Tambahkan")
    unpacked: Chrome / Edge / Brave / Chromium. Berkas disalin ke folder tetap, halaman extension dibuka,
              pengguna memilih "Load unpacked" lalu folder itu
    temporary: Firefox tanpa berkas bertanda tangan. Berkas .xpi dibuat, about:debugging dibuka

Berkas extension dibawa di webbridge/_extension_bundle.py (dibuat oleh tools/build_extension.py),
jadi installer .sh / .ps1 yang sudah ada tidak perlu diubah.
"""
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

# Isi setelah extension terbit di toko. Selama kosong, jalur "unpacked" / "temporary" yang dipakai.
STORE_URLS = {"chrome": "", "edge": "", "firefox": ""}

FIREFOX_ID = "senandung-bridge@mazerangga"
SHARED = ("background.js", "content.js", "hook.js", "popup.html", "popup.js", "popup.css")
ICONS = ("senandung-16.png", "senandung-32.png", "senandung-48.png", "senandung-128.png")


@dataclass(frozen=True)
class Browser:
    key: str
    name: str
    family: str            # "chromium" | "firefox"
    store: str             # kunci di STORE_URLS
    page: str              # halaman extension / debugging browser itu
    linux: tuple           # nama perintah yang dicari di PATH
    win: str               # nama berkas .exe
    exe: str = ""          # terisi setelah terdeteksi


BROWSERS = (
    Browser("chrome", "Google Chrome", "chromium", "chrome", "chrome://extensions",
            ("google-chrome-stable", "google-chrome"), "chrome.exe"),
    Browser("edge", "Microsoft Edge", "chromium", "edge", "edge://extensions",
            ("microsoft-edge-stable", "microsoft-edge"), "msedge.exe"),
    Browser("brave", "Brave", "chromium", "chrome", "brave://extensions",
            ("brave-browser", "brave"), "brave.exe"),
    Browser("chromium", "Chromium", "chromium", "chrome", "chrome://extensions",
            ("chromium", "chromium-browser"), "chromium.exe"),
    Browser("firefox", "Firefox", "firefox", "firefox", "about:debugging#/runtime/this-firefox",
            ("firefox",), "firefox.exe"),
)


@dataclass
class Plan:
    kind: str                                   # "store" | "unpacked" | "temporary"
    browser: Browser
    command: list                               # perintah untuk membuka browser
    folder: str = ""                            # folder berisi extension (unpacked)
    file: str = ""                              # berkas .xpi (temporary)
    steps: list = field(default_factory=list)   # kunci string langkah untuk UI


# ------------------------------------------------------------------ lokasi
def data_dir():
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Senandung"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "senandung"


def extension_dir():
    """Folder tetap untuk berkas extension. Di Linux sengaja TIDAK tersembunyi (~/Senandung/extension):
    Chromium / Firefox versi snap tidak boleh membaca folder titik (~/.local/...) di home, jadi
    "Load unpacked" gagal di sana. Di Windows tetap di bawah %LOCALAPPDATA%."""
    if sys.platform == "win32":
        return data_dir() / "extension"
    return Path.home() / "Senandung" / "extension"


def _which(name):
    return shutil.which(name)


def _win_app_path(exe):
    """Cari browser di registri Windows (App Paths), lalu di folder pemasangan umum."""
    try:
        import winreg
    except ImportError:
        return ""
    sub = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, sub) as k:
                path = winreg.QueryValue(k, None)
        except OSError:
            continue
        if path and os.path.isfile(path):
            return path
    return ""


def find_browsers():
    """Browser yang terpasang di komputer ini (Browser dengan exe terisi), urutan sama dengan BROWSERS."""
    found = []
    for b in BROWSERS:
        if sys.platform == "win32":
            exe = _win_app_path(b.win)
        else:
            exe = next((p for p in map(_which, b.linux) if p), "")
        if exe:
            found.append(Browser(**{**b.__dict__, "exe": exe}))
    return found


# ------------------------------------------------------------------ berkas extension
def _bundle():
    from ._extension_bundle import DATA
    return zipfile.ZipFile(io.BytesIO(base64.b64decode(DATA)))


def bundle_files():
    """{nama: isi} untuk semua berkas di bundel: kedua manifest, skrip, popup, dan ikon."""
    with _bundle() as z:
        return {n: z.read(n) for n in z.namelist()}


def version():
    return json.loads(bundle_files()["manifest.json"])["version"]


def _chrome_files():
    f = bundle_files()
    out = {n: f[n] for n in SHARED}
    out["manifest.json"] = f["manifest.json"]
    out.update({f"icons/{n}": f[f"icons/{n}"] for n in ICONS})
    return out


def unpack_chromium(dest=None):
    """Salin extension ke folder tetap (default: extension_dir()/chrome) dan kembalikan path-nya.
    Berkas lama yang tidak ada lagi di bundel dihapus; folder lain tidak disentuh."""
    dest = Path(dest) if dest else extension_dir() / "chrome"
    files = _chrome_files()
    for rel, data in files.items():
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.is_file() or p.read_bytes() != data:
            p.write_bytes(data)
    for p in sorted(dest.rglob("*"), reverse=True):
        rel = p.relative_to(dest).as_posix()
        if p.is_file() and rel not in files:
            p.unlink()
        elif p.is_dir() and not any(p.iterdir()):
            p.rmdir()
    return dest


def build_xpi(dest=None):
    """Bangun .xpi Firefox (zip dengan manifest.firefox.json menjadi manifest.json)."""
    f = bundle_files()
    dest = Path(dest) if dest else extension_dir() / f"senandung-bridge-firefox-{version()}.xpi"
    dest.parent.mkdir(parents=True, exist_ok=True)
    files = {n: f[n] for n in SHARED}
    files["manifest.json"] = f["manifest.firefox.json"]
    files.update({f"icons/{n}": f[f"icons/{n}"] for n in ICONS})
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, (2024, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return dest


# ------------------------------------------------------------------ rencana & eksekusi
def make_plan(browser):
    """Siapkan berkas dan susun perintah untuk satu browser. Belum membuka apa pun."""
    store = STORE_URLS.get(browser.store, "")
    if store:
        return Plan("store", browser, [browser.exe, store], steps=["ext_step_store"])
    if browser.family == "firefox":
        xpi = build_xpi()
        return Plan("temporary", browser, [browser.exe, browser.page], file=str(xpi),
                    steps=["ext_step_ff_debug", "ext_step_ff_load", "ext_step_ff_temp"])
    folder = unpack_chromium()
    return Plan("unpacked", browser, [browser.exe, browser.page], folder=str(folder),
                steps=["ext_step_dev", "ext_step_load", "ext_step_pick"])


def launch(command):
    """Jalankan browser terlepas dari Senandung. True bila proses berhasil dimulai."""
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        kw["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kw["start_new_session"] = True
    try:
        subprocess.Popen(command, **kw)
    except OSError:
        return False
    return True


def install(browser):
    """make_plan lalu launch. Mengembalikan (Plan, launched)."""
    plan = make_plan(browser)
    return plan, launch(plan.command)
