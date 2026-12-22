#!/usr/bin/env python3
"""Bangun paket extension browser: dist/senandung-bridge-chrome.zip (Chrome dan Edge) dan
dist/senandung-bridge-firefox.zip. Hanya pustaka standar.

    python3 tools/build_extension.py
"""
import base64
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "extension"
DIST = ROOT / "dist"
SHARED = ("background.js", "content.js", "hook.js", "popup.html", "popup.js", "popup.css")
ICONS = ("senandung-16.png", "senandung-32.png", "senandung-48.png", "senandung-128.png")
TARGETS = {"chrome": "manifest.json", "firefox": "manifest.firefox.json"}
FIXED_TIME = (2024, 1, 1, 0, 0, 0)          # tanggal tetap supaya zip identik di setiap build
BUNDLE = ROOT / "webbridge" / "_extension_bundle.py"


def _read(path):
    """Baca berkas; teks dinormalkan ke LF supaya hasil build sama di Windows (CRLF) dan Linux/CI (LF)."""
    data = path.read_bytes()
    return data if path.suffix == ".png" else data.replace(b"\r\n", b"\n")


def build(target):
    manifest = SRC / TARGETS[target]
    version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
    out = DIST / f"senandung-bridge-{target}-{version}.zip"
    DIST.mkdir(exist_ok=True)
    files = [("manifest.json", manifest)] + [(n, SRC / n) for n in SHARED] + [(f"icons/{n}", SRC / "icons" / n) for n in ICONS]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in files:
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3                  # tetap, supaya zip identik di semua OS
            info.external_attr = 0o644 << 16
            z.writestr(info, _read(path))
    return out


def bundle_bytes():
    """Satu zip berisi kedua manifest, skrip, popup, dan ikon; dibaca webbridge/installer.py."""
    buf = io.BytesIO()
    names = list(TARGETS.values()) + list(SHARED)
    files = [(n, SRC / n) for n in names] + [(f"icons/{n}", SRC / "icons" / n) for n in ICONS]
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in files:
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3                  # tetap, supaya zip identik di semua OS
            info.external_attr = 0o644 << 16
            z.writestr(info, _read(path))
    return buf.getvalue()


def bundle_source():
    b64 = base64.b64encode(bundle_bytes()).decode()
    lines = "\n".join(f'    "{b64[i:i + 100]}"' for i in range(0, len(b64), 100))
    return ('"""DIBUAT OTOMATIS oleh tools/build_extension.py, jangan disunting. Berisi extension browser\n'
            'untuk dipasang dari dalam aplikasi (webbridge/installer.py)."""\n'
            f"DATA = (\n{lines}\n)\n")


def main():
    versions = {json.loads((SRC / m).read_text(encoding="utf-8"))["version"] for m in TARGETS.values()}
    if len(versions) != 1:
        sys.exit("XX  versi di manifest.json dan manifest.firefox.json harus sama")
    for target in TARGETS:
        print(f"==> {build(target)}")
    BUNDLE.write_text(bundle_source(), encoding="utf-8")
    print(f"==> {BUNDLE}")


if __name__ == "__main__":
    main()
