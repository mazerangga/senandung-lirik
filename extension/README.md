# Senandung Bridge (browser extension)

Sends the song playing in your browser to [Senandung](../README.md) so its lyrics appear on screen.
Full documentation (install, cleaner, privacy): see **Browser extension** in the main README.

Quick start

1. Start Senandung. Easiest: tray menu → **Install browser extension…** (the manual steps below are the same thing by hand).
2. Chrome / Edge: `chrome://extensions` → Developer mode → **Load unpacked** → select this folder.
   Firefox: `python3 tools/build_extension.py`, then `about:debugging#/runtime/this-firefox` →
   **Load Temporary Add-on** → `dist/senandung-bridge-firefox-<version>.zip`.
3. Play a song on YouTube, Spotify, SoundCloud, ...

Files

| File | Purpose |
| --- | --- |
| `manifest.json` | Chrome and Edge (service worker background) |
| `manifest.firefox.json` | Firefox (event page background); `tools/build_extension.py` renames it to `manifest.json` in the zip |
| `content.js` | Reads title / artist / position from the page, once per second |
| `background.js` | Picks the best tab and posts it to `http://127.0.0.1:<port>` |
| `popup.*` | Status, on/off switch, port |

Tests: `python -m pytest tests/test_extension_js.py` runs `background.js` and `content.js` under Node
against the real Python server.
