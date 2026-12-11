import pytest

from webbridge.cleaner import Cleaned, candidates, clean_artist, clean_track, first_artist, search_candidates


@pytest.mark.parametrize("title, artist, channel, want", [
    # judul YouTube biasa: Artis - Judul + keterangan
    ("Mahalini - Sisa Rasa (Official Lyric Video)", "", "", ("Mahalini", "Sisa Rasa")),
    ("Linkin Park - Numb [Official Music Video] [4K UPGRADE]", "", "", ("Linkin Park", "Numb")),
    ("ONE OK ROCK - Wherever you are 【Official Video】", "", "", ("ONE OK ROCK", "Wherever you are")),
    ("AC/DC - Back In Black (Official HD Video)", "", "", ("AC/DC", "Back In Black")),
    ("Dewa 19 - Kangen | Official Audio #shorts", "", "", ("Dewa 19", "Kangen")),
    ("Coldplay - Yellow (Official Video)", "", "", ("Coldplay", "Yellow")),
    ("Artis ｜ Judul ｜ Official", "", "", ("Artis", "Judul")),                 # garis tegak lebar (NFKC)
    ("Artis - Judul - Official Video", "", "", ("Artis", "Judul")),
    ("Artis - Judul 2024 Official Video", "", "", ("Artis", "Judul")),
    ('NIKI "Every Summertime" Official Lyric Video', "", "", ("NIKI", "Every Summertime")),
    ('Artis - "Judul"', "", "", ("Artis", "Judul")),
    # awalan Indonesia
    ("Lirik Lagu Sisa Rasa - Mahalini", "", "Mahalini", ("Mahalini", "Sisa Rasa")),   # urutan dibalik oleh kanal
    ("Lirik: Mahalini - Sisa Rasa", "", "", ("Mahalini", "Sisa Rasa")),
    # judul tanpa artis: artis dari kanal
    ("Sisa Rasa (Official Video)", "", "Mahalini Official", ("Mahalini", "Sisa Rasa")),
    ("Hello (Official Music Video)", "", "AdeleVEVO", ("Adele", "Hello")),
    ("Hello", "", "TaylorSwiftVEVO", ("Taylor Swift", "Hello")),
    ("Numb", "", "Sony Music Entertainment", ("", "Numb")),               # label bukan artis
    ("Yellow - Coldplay (Official Video)", "", "Coldplay", ("Coldplay", "Yellow")),
    # artis terstruktur (Spotify / YouTube Music)
    ("Love Story - Remastered 2011", "Taylor Swift - Topic", "", ("Taylor Swift", "Love Story")),
    ("Judul - Live at Wembley", "Queen", "", ("Queen", "Judul")),
    ("Hey Jude (Remastered 2015)", "The Beatles", "", ("The Beatles", "Hey Jude")),
    ("Song (feat. B)", "A", "", ("A", "Song")),
    ("Queen - Bohemian Rhapsody", "Queen", "", ("Queen", "Bohemian Rhapsody")),   # artis di dalam judul
    # jangan rusak judul sungguhan
    ("Oasis - Live Forever", "", "", ("Oasis", "Live Forever")),
    ("Dance With Me Official Video", "", "", ("", "Dance With Me")),
    ("I Love Music", "", "", ("", "I Love Music")),
    ("Love Me (Like You Do)", "Ellie Goulding", "", ("Ellie Goulding", "Love Me (Like You Do)")),
    ("(Don't Fear) The Reaper", "Blue Öyster Cult", "", ("Blue Öyster Cult", "(Don't Fear) The Reaper")),
    ("Taylor Swift - Love Story (Taylor’s Version) (Official Lyric Video)", "", "",
     ("Taylor Swift", "Love Story (Taylor's Version)")),
    ("Mr. Brightside", "The Killers", "", ("The Killers", "Mr. Brightside")),
    ("Jay-Z - Run This Town", "", "", ("Jay-Z", "Run This Town")),            # '-' tanpa spasi bukan pemisah
    ("[Official Video]", "", "", ("", "[Official Video]")),                    # semua terbuang: kembalikan asli
])
def test_clean_track(title, artist, channel, want):
    r = clean_track(title, artist, channel)
    assert (r.artist, r.title) == want


@pytest.mark.parametrize("raw, want", [
    ("Taylor Swift - Topic", "Taylor Swift"),
    ("ArtisVEVO", "Artis"),
    ("TaylorSwiftVEVO", "Taylor Swift"),
    ("Mahalini (Official)", "Mahalini"),
    ("Adele feat. Someone", "Adele"),
])
def test_clean_artist(raw, want):
    assert clean_artist(raw) == want


def test_clean_artist_channel_only_decorations():
    assert clean_artist("Mahalini Official", from_channel=True) == "Mahalini"
    assert clean_artist("Official Mahalini", from_channel=True) == "Mahalini"
    assert clean_artist("Aquarius Musikindo", from_channel=True) == ""
    assert clean_artist("Music", from_channel=True) == ""
    assert clean_artist("Mahalini Official", from_channel=False) == "Mahalini Official"   # artis terstruktur: apa adanya


def test_ambiguous_order_gives_swapped_candidate():
    r = clean_track("Sisa Rasa - Mahalini")
    assert r.ambiguous
    assert candidates("Sisa Rasa - Mahalini") == [("Sisa Rasa", "Mahalini"), ("Mahalini", "Sisa Rasa")]


def test_channel_resolves_order_without_swap():
    r = clean_track("Sisa Rasa - Mahalini", channel="Mahalini")
    assert (r.artist, r.title, r.ambiguous) == ("Mahalini", "Sisa Rasa", False)


def test_candidates_first_artist_and_unique():
    got = candidates("Song", "Artist A, Artist B")
    assert got[0] == ("Artist A, Artist B", "Song") and ("Artist A", "Song") in got
    assert len(got) == len(set(got))
    assert candidates("Numb", "", "Sony Music Entertainment") == []              # tanpa artis tidak ada kandidat


def test_changed_flag():
    assert clean_track("A - B (Official Video)").changed
    assert not clean_track("B", "A").changed


@pytest.mark.parametrize("raw, first", [
    ("AC/DC", "AC/DC"), ("Simon & Garfunkel", "Simon & Garfunkel"), ("Tyler, The Creator", "Tyler, The Creator"),
    ("Earth, Wind & Fire", "Earth, Wind & Fire"), ("A, B", "A"), ("A; B", "A"), ("A / B", "A"),
    ("A feat. B", "A"),
])
def test_first_artist(raw, first):
    assert first_artist(raw) == first


def test_result_is_frozen_dataclass():
    r = clean_track("A - B")
    assert isinstance(r, Cleaned)
    with pytest.raises(Exception):
        r.title = "x"


def test_search_candidates_tries_both_readings_of_artist_field():
    got = search_candidates("Mahalini - Sisa Rasa (Official Lyric Video)", "Mahalini Official")
    assert ("Mahalini", "Sisa Rasa") in got
    assert search_candidates("Numb", "Linkin Park") == [("Linkin Park", "Numb")]     # pemutar biasa: satu pasangan
    assert search_candidates("Numb", "") == []
