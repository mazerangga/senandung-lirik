"""Tes pemasang extension (webbridge/installer.py): deteksi browser, penyiapan berkas, perintah peluncuran."""
import json
import sys
import zipfile
from pathlib import Path

import pytest  # noqa

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from webbridge import installer  # noqa: E402
import build_extension  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                 # Path.home() di Linux
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))          # Path.home() di Windows
    monkeypatch.setattr(installer, "STORE_URLS", {"chrome": "", "edge": "", "firefox": ""})


def test_bundle_matches_sources():
    """_extension_bundle.py harus sama dengan folder extension/. Jika gagal: python3 tools/build_extension.py"""
    assert (ROOT / "webbridge" / "_extension_bundle.py").read_text(encoding="utf-8") == build_extension.bundle_source()


def test_bundle_has_everything():
    files = installer.bundle_files()
    for name in ("manifest.json", "manifest.firefox.json", *installer.SHARED, *(f"icons/{n}" for n in installer.ICONS)):
        assert name in files, name
    assert installer.version() == json.loads(files["manifest.json"])["version"]


def test_find_browsers_linux(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    have = {"google-chrome": "/usr/bin/google-chrome", "firefox": "/usr/bin/firefox"}
    monkeypatch.setattr(installer, "_which", have.get)
    found = installer.find_browsers()
    assert [b.key for b in found] == ["chrome", "firefox"]
    assert found[0].exe == "/usr/bin/google-chrome"


def test_find_browsers_none(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(installer, "_which", lambda name: None)
    assert installer.find_browsers() == []


def test_unpack_is_stable_and_cleans_stale_files(tmp_path):
    dest = installer.unpack_chromium()
    expected = (tmp_path / "local" / "Senandung" / "extension" / "chrome" if sys.platform == "win32"
                else tmp_path / "home" / "Senandung" / "extension" / "chrome")
    assert dest == expected
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    assert "service_worker" in manifest["background"]                 # manifest Chrome, bukan Firefox
    (dest / "usang.js").write_text("x")
    (dest / "icons" / "lama.png").write_bytes(b"x")
    before = (dest / "background.js").stat().st_mtime_ns
    assert installer.unpack_chromium() == dest
    assert not (dest / "usang.js").exists() and not (dest / "icons" / "lama.png").exists()
    assert (dest / "background.js").stat().st_mtime_ns == before      # berkas yang sama tidak ditulis ulang


def test_xpi_has_firefox_manifest():
    xpi = installer.build_xpi()
    with zipfile.ZipFile(xpi) as z:
        m = json.loads(z.read("manifest.json"))
        assert m["browser_specific_settings"]["gecko"]["id"] == installer.FIREFOX_ID
        assert "manifest.firefox.json" not in z.namelist()
        assert "icons/senandung-128.png" in z.namelist()


def _browser(key):
    b = next(b for b in installer.BROWSERS if b.key == key)
    return installer.Browser(**{**b.__dict__, "exe": f"/usr/bin/{key}"})


def test_plan_chromium_unpacked():
    plan = installer.make_plan(_browser("edge"))
    assert plan.kind == "unpacked"
    assert plan.command == ["/usr/bin/edge", "edge://extensions"]
    assert (Path(plan.folder) / "manifest.json").is_file()
    assert plan.steps == ["ext_step_dev", "ext_step_load", "ext_step_pick"]


def test_extension_dir_linux_not_hidden(monkeypatch, tmp_path):
    """Browser snap tidak boleh membaca folder titik di home, jadi folder extension harus terlihat."""
    monkeypatch.setattr(installer.sys, "platform", "linux")
    d = installer.extension_dir()
    assert d == tmp_path / "home" / "Senandung" / "extension"
    assert not any(part.startswith(".") for part in d.relative_to(tmp_path / "home").parts)


def test_plan_uses_extension_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(installer.sys, "platform", "linux")
    home = tmp_path / "home" / "Senandung" / "extension"
    assert Path(installer.make_plan(_browser("chrome")).folder) == home / "chrome"
    assert Path(installer.make_plan(_browser("firefox")).file).parent == home


def test_plan_firefox_temporary():
    plan = installer.make_plan(_browser("firefox"))
    assert plan.kind == "temporary"
    assert plan.command[1].startswith("about:debugging")
    assert Path(plan.file).suffix == ".xpi" and Path(plan.file).is_file()


def test_plan_store_wins_when_listed(monkeypatch):
    monkeypatch.setattr(installer, "STORE_URLS", {"chrome": "https://chromewebstore.google.com/detail/x", "edge": "", "firefox": ""})
    plan = installer.make_plan(_browser("brave"))                      # Brave memakai toko Chrome
    assert plan.kind == "store" and plan.command[1].startswith("https://chromewebstore")
    assert installer.make_plan(_browser("edge")).kind == "unpacked"    # Edge belum terdaftar: tetap unpacked


def test_launch_reports_failure(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError
    monkeypatch.setattr(installer.subprocess, "Popen", boom)
    assert installer.launch(["/tidak/ada"]) is False
    seen = {}
    monkeypatch.setattr(installer.subprocess, "Popen", lambda cmd, **kw: seen.update(cmd=cmd, kw=kw))
    assert installer.launch(["x", "y"]) is True and seen["cmd"] == ["x", "y"]
