"""LRCLIB palsu yang hanya tahu nama bersih: membuktikan pembersih menolong pencarian lirik."""
import time
import urllib.parse

import senandung as S

LRC = "[00:01.00]baris satu\n[00:05.00]baris dua"
TRACK = {"artistName": "Mahalini", "trackName": "Sisa Rasa", "duration": 215, "syncedLyrics": LRC}


def fake_lrclib(calls):
    def fn(url, deadline, errors):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        calls.append(q)
        if url.split("?")[0].endswith("/get"):
            ok = q.get("artist_name") == "Mahalini" and q.get("track_name") == "Sisa Rasa"
            return TRACK if ok else None
        if q.get("artist_name") == "Mahalini" and q.get("track_name") == "Sisa Rasa":
            return [TRACK]
        return []
    return fn


def test_youtube_title_is_found_via_cleaner(monkeypatch):
    calls = []
    monkeypatch.setattr(S, "_lrclib_json", fake_lrclib(calls))
    text, errs = S._fetch_online("Mahalini Official", "Mahalini - Sisa Rasa (Official Lyric Video)", 215)
    assert text == LRC and errs == 0


def test_swapped_order_is_found(monkeypatch):
    calls = []
    monkeypatch.setattr(S, "_lrclib_json", fake_lrclib(calls))
    text, _ = S._fetch_online("", "Sisa Rasa - Mahalini", 215)          # 'Judul - Artis' terbalik
    assert text == LRC


def test_plain_metadata_still_one_request(monkeypatch):
    calls = []
    monkeypatch.setattr(S, "_lrclib_json", fake_lrclib(calls))
    assert S._fetch_online("Mahalini", "Sisa Rasa", 215)[0] == LRC
    assert len(calls) == 1                                                # perilaku lama tidak berubah


def test_nothing_found_stays_bounded(monkeypatch):
    calls = []
    monkeypatch.setattr(S, "_lrclib_json", fake_lrclib(calls))
    t0 = time.monotonic()
    assert S._fetch_online("Siapa", "Tidak Ada Lagu Ini - Entah", 100)[0] is None
    assert len(calls) <= 18 and time.monotonic() - t0 < 2


def test_manual_search_uses_cleaned_names(monkeypatch):
    seen = []

    def fake_json(url, timeout=15):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        seen.append(q)
        return [dict(TRACK, id=1)] if q.get("artist_name") == "Mahalini" else []
    monkeypatch.setattr(S, "http_json", fake_json)
    res = S.search_lrclib("Mahalini Official", "Mahalini - Sisa Rasa (Official Lyric Video)")
    assert [r["trackName"] for r in res] == ["Sisa Rasa"]
    assert len({tuple(sorted(q.items())) for q in seen}) == len(seen)     # tanpa permintaan ganda
