"""Pembersih nama artis dan judul lagu sebelum dipakai mencari lirik.

Judul dari browser (YouTube, SoundCloud, dsb.) hampir selalu berisi tambahan yang membuat pencarian
LRCLIB gagal: "Artis - Judul (Official Music Video) [4K]", "Lirik Lagu Judul", "ArtisVEVO", "Artis - Topic".
Modul ini hanya memakai pustaka standar, sehingga bisa dipakai aplikasi, server jembatan, dan baris perintah:

    python -m webbridge.cleaner "Mahalini - Sisa Rasa (Official Lyric Video)" --channel "Mahalini Official"

Prinsip: lebih baik membiarkan judul apa adanya daripada merusaknya. Bagian dibuang hanya bila jelas
bukan bagian judul (kata penanda di daftar di bawah), dan bila hasilnya kosong, teks asli dikembalikan.
"""
import re
import sys
import unicodedata
from dataclasses import dataclass

# Kata yang hampir pasti BUKAN bagian judul. Dipakai di dalam kurung dan di ekor judul.
_ANCHORS = {
    "official", "officiel", "oficial", "resmi", "lyric", "lyrics", "lirik", "letra", "letras", "audio", "video",
    "vídeo", "klip", "clip", "mv", "m/v", "visualizer", "visualiser", "hd", "hq", "4k", "8k", "remaster",
    "remastered", "remasterizado", "explicit", "karaoke", "subtitulado", "terjemahan", "teaser",
}
# Penanda yang sah di dalam kurung (feat., live, remix, ...) tetapi bukan jangkar di ekor judul.
_WEAK = {
    "feat", "ft", "featuring", "prod", "live", "remix", "mix", "edit", "version", "ver", "mono", "stereo",
    "single", "radio", "acoustic", "akustik", "demo", "deluxe", "bonus", "cover", "ost", "soundtrack",
    "session", "performance", "from", "instrumental", "topic",
}
# Kata pendamping yang boleh ikut terbuang bila berada di ekor judul bersama minimal satu jangkar.
_TAIL = _ANCHORS | {
    "music", "musik", "lagu", "full", "song", "with", "dan", "and", "arti", "terbaru", "viral", "tiktok",
    "new", "original", "only", "sub", "indo", "indonesia", "english", "version", "audio", "color", "coded",
}
# Segmen awal yang menandakan keterangan, mis. "Song - Live at Wembley", "Song - From "Movie"".
_SEG_START = {"remaster", "remastered", "live", "from", "official", "feat", "ft", "featuring", "prod",
              "cover", "version", "mono", "stereo", "single", "radio", "acoustic", "demo"}
# Kanal yang memuat kata 'kuat' ini adalah label/distributor; kata 'lemah' hanya hiasan di nama artis.
_LABEL_STRONG = {"records", "recordings", "entertainment", "label", "labels", "production", "productions",
                 "studios", "network", "media"}
_LABEL_BRANDS = {"sony", "universal", "warner", "bmg", "emi", "believe", "tunecore", "nagaswara", "aquarius",
                 "musikindo", "vevo"}
_LABEL_WEAK = {"official", "channel", "music", "musik", "tv", "ent"}

_RES_RX = re.compile(r"^\d{3,4}p(?:60)?$|^\d{4}$", re.I)
_TAG_RX = re.compile(r"(?<!\w)#\w+|https?://\S+", re.I)
_QUOTES = {"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u201c": '"', "\u201d": '"',
           "\u201e": '"', "\u2033": '"', "\u2032": "'", "`": "'", "\u00b4": "'"}
_INVISIBLE_RX = re.compile("[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_GROUP_RX = re.compile(r"\[[^\]]*\]|【[^】]*】|〔[^〕]*〕|\([^)]*\)|<[^>]*>")
_SEP_RX = re.compile(r"\s+[-–—―]\s+|\s*\|\s*|\s+//\s+|\s+[~•·]\s+")
_PREFIX_RX = re.compile(r"^\s*(?:lirik(?:\s+lagu)?|lyrics?|official(?:\s+video)?)\s*[:\-–|]\s*|"
                        r"^\s*lirik\s+lagu\s+", re.I)
_FEAT_TAIL_RX = re.compile(r"\s+(?:feat|ft|featuring)\b\.?\s.*$", re.I)
_QUOTED_RX = re.compile(r"^(?P<a>[^\"“”]+?)\s+[\"“](?P<t>[^\"“”]+)[\"”]\s*$")
_TOPIC_RX = re.compile(r"\s*[-–—]\s*topic\s*$", re.I)
_VEVO_RX = re.compile(r"\s*vevo\s*$", re.I)
_CAMEL_RX = re.compile(r"(?<=[a-z])(?=[A-Z])")

# Nama grup yang memuat koma: tanpa daftar ini 'Earth, Wind & Fire' terpotong jadi 'Earth'.
ARTIST_KEEP = ("earth, wind & fire", "earth, wind and fire", "emerson, lake & palmer", "blood, sweat & tears",
               "peter, paul and mary", "crosby, stills, nash", "crosby, stills & nash")


@dataclass(frozen=True)
class Cleaned:
    artist: str
    title: str
    ambiguous: bool = False     # urutan "Artis - Judul" ditebak (mungkin terbalik)
    changed: bool = False       # ada yang dibersihkan


def _word(tok):
    return tok.strip(".,:;!?()[]{}\"'").lower()


def _words(text):
    return [_word(t) for t in text.split() if _word(t)]


def _plain(text):
    return re.sub(r"[\W_]+", "", text.lower())


def _norm(text):
    """NFKC (kurung/garis lebar jadi biasa), kutip melengkung -> lurus, buang karakter tak terlihat."""
    text = unicodedata.normalize("NFKC", text or "")
    text = _INVISIBLE_RX.sub("", text)
    text = "".join(_QUOTES.get(c, c) for c in text)
    return re.sub(r"\s+", " ", text).strip()


_POSSESSIVE_VERSION_RX = re.compile(r"\w's\s+version", re.I)      # "Taylor's Version" bagian judul, bukan keterangan


def _is_noise_group(inner):
    """Isi kurung yang berupa keterangan: memuat kata penanda, resolusi, atau tahun."""
    toks = _words(inner)
    if not toks:
        return True
    if _POSSESSIVE_VERSION_RX.search(inner):
        return False
    if any(t in _ANCHORS or t in _WEAK or _RES_RX.match(t) for t in toks):
        return True
    return False


def _strip_groups(text):
    """[...] dan 【...】 dibuang bila isinya keterangan; (...) hanya bila isinya keterangan, supaya
    '(Don't Fear) The Reaper' dan 'Love Me (Like You Do)' tetap utuh."""
    def sub(m):
        g = m.group(0)
        return " " if _is_noise_group(g[1:-1]) else g
    out = _GROUP_RX.sub(sub, text)
    return re.sub(r"\s+", " ", out).strip()


def _strip_tail(text):
    """'Judul Official Music Video' -> 'Judul'. Ekor dibuang hanya bila berisi kata pendamping saja
    dan setidaknya satu jangkar, supaya 'I Love Music' tidak jadi 'I Love'."""
    toks = text.split(" ")
    i = len(toks)
    while i > 0 and (_word(toks[i - 1]) in _TAIL or _RES_RX.match(_word(toks[i - 1]))):
        i -= 1
    tail = toks[i:]
    if i > 0 and tail and any(_word(t) in _ANCHORS for t in tail):
        return " ".join(toks[:i])
    return text


def _unquote(text):
    t = text.strip()
    pairs = (('"', '"'), ("'", "'"), ("「", "」"), ("『", "』"), ("«", "»"))
    for a, b in pairs:
        if len(t) > 2 and t[0] == a and t[-1] == b and a not in t[1:-1]:
            return t[1:-1].strip()
    return t


def _clean_segment(seg):
    seg = _strip_groups(seg)
    seg = _strip_tail(seg)
    return _unquote(seg).strip(" -–—|:;,")


def _noise_segment(seg, allow_start):
    toks = _words(seg)
    if not toks:
        return True
    if all(t in _TAIL or t in _WEAK or _RES_RX.match(t) for t in toks):
        return True
    return allow_start and toks[0] in _SEG_START


def clean_artist(name, from_channel=False):
    """Bersihkan nama artis. from_channel=True: nama berasal dari nama kanal (YouTube, SoundCloud),
    yang sering memuat 'Official', 'VEVO', atau nama label. Nama label dikosongkan karena lebih
    menyesatkan daripada tidak ada artis."""
    a = _strip_groups(_norm(name))
    a = _TOPIC_RX.sub("", a)
    if _VEVO_RX.search(a):
        a = _VEVO_RX.sub("", a)
        if " " not in a:
            a = _CAMEL_RX.sub(" ", a)
    a = _FEAT_TAIL_RX.sub("", a).strip(" -–—|,")
    if from_channel:
        toks = a.split(" ")
        words = _words(a)
        if any(w in _LABEL_STRONG or w in _LABEL_BRANDS for w in words):
            return ""                              # kanal label/distributor, bukan artis
        while len(toks) > 1 and _word(toks[-1]) in _LABEL_WEAK:
            toks.pop()
        if len(toks) > 1 and _word(toks[0]) == "official":
            toks.pop(0)
        a = " ".join(toks)
        if _words(a) and all(w in _LABEL_WEAK for w in _words(a)):
            return ""
    return a.strip()


def first_artist(artist):
    """Artis pertama saja untuk pencarian cadangan: 'A, B' / 'A; B' / 'A feat. B' / 'A / B' -> 'A'.
    '&' dan '/' tanpa spasi TIDAK memisahkan, karena 'AC/DC' dan 'Simon & Garfunkel' satu nama."""
    low = artist.lower()
    for keep in ARTIST_KEEP:
        if low.startswith(keep):
            return artist[:len(keep)].strip()
    a = re.split(r"\s*(?:;|、|，|\s/\s|\s+(?:feat|ft|featuring)\b\.?|,(?!\s*the\b))\s*", artist, maxsplit=1,
                 flags=re.IGNORECASE)[0]
    return a.strip() or artist


def _matches(seg, hint):
    a, b = _plain(seg), _plain(hint)
    return bool(a and b and (a == b or (len(b) >= 3 and (b in a or (len(a) >= 3 and a in b)))))


def clean_track(title, artist="", channel=""):
    """Bersihkan satu lagu.

    title   : judul mentah dari halaman/pemutar.
    artist  : artis terstruktur (Spotify, YouTube Music, ...). Dipercaya; hanya dirapikan.
    channel : nama kanal/pengunggah (YouTube, SoundCloud). Hanya petunjuk, kalah oleh 'Artis - Judul'
              di dalam judul.
    """
    raw_title, raw_artist = _norm(title), _norm(artist)
    t = _TAG_RX.sub(" ", raw_title)
    t = _PREFIX_RX.sub("", t)
    t = re.sub(r"\s+", " ", t).strip()
    structured = clean_artist(raw_artist) if raw_artist else ""
    hint = clean_artist(channel, from_channel=True) if channel else ""

    m = None if structured else _QUOTED_RX.match(_strip_tail(_strip_groups(t)))      # Artis "Judul"
    if m:
        segs, quoted_artist = [m.group("t")], m.group("a")
    else:
        segs, quoted_artist = _SEP_RX.split(t), ""

    kept = []
    for i, seg in enumerate(segs):
        cleaned = _clean_segment(seg)
        # Keterangan berawalan kata biasa ('Live at X') hanya dibuang di posisi 3+ (atau 2+ bila artis
        # sudah diketahui), karena 'Oasis - Live Forever' memuat judul asli yang berawalan 'Live'.
        if cleaned and not (i > 0 and _noise_segment(cleaned, allow_start=(i >= 2 or bool(structured)))):
            kept.append(cleaned)
    if not kept:                                   # semuanya terbuang: jangan rusak judul
        kept = [_unquote(re.sub(r"\s+", " ", _TAG_RX.sub(" ", raw_title)).strip()) or raw_title]

    ambiguous = False
    if structured:
        out_artist = structured
        if len(kept) >= 2 and _matches(kept[0], structured):
            kept = kept[1:]
        out_title = " - ".join(kept)
    elif quoted_artist:
        out_artist, out_title = clean_artist(quoted_artist, from_channel=True), kept[0]
    elif len(kept) == 1:
        out_artist, out_title = hint, kept[0]
    else:
        a, b = kept[0], kept[1]
        if hint and _matches(b, hint) and not _matches(a, hint):
            out_artist, out_title = b, a
        elif hint and _matches(a, hint):
            out_artist, out_title = a, b
        else:
            out_artist, out_title, ambiguous = a, b, True
        out_artist = clean_artist(out_artist)

    out_title = _FEAT_TAIL_RX.sub("", out_title).strip() or kept[0]
    changed = (out_artist, out_title) != (raw_artist, raw_title)
    return Cleaned(out_artist, out_title, ambiguous, changed)


def candidates(title, artist="", channel=""):
    """Pasangan (artis, judul) untuk dicoba berurutan saat mencari lirik. Yang paling mungkin di depan;
    duplikat dan yang tanpa artis atau judul dibuang."""
    r = clean_track(title, artist, channel)
    out = [(r.artist, r.title)]
    pa = first_artist(r.artist) if r.artist else ""
    if pa and pa != r.artist:
        out.append((pa, r.title))
    if r.ambiguous and r.artist:
        out.append((r.title, r.artist))                 # urutan 'Judul - Artis' yang terbalik
    seen, res = set(), []
    for a, t in out:
        if a and t and (a, t) not in seen:
            seen.add((a, t))
            res.append((a, t))
    return res


def search_candidates(title, artist=""):
    """Untuk pemutar yang hanya melapor (artis, judul) tanpa tahu artinya: kolom artis bisa artis sungguhan
    (Spotify) atau nama kanal (browser tanpa extension: 'Mahalini Official'). Coba kedua tafsiran,
    tafsiran artis terstruktur lebih dulu; hasil dipadatkan tanpa duplikat."""
    out = candidates(title, artist)
    if artist:
        out += candidates(title, "", artist)
    return list(dict.fromkeys(out))


def _main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Bersihkan artis/judul untuk pencarian lirik.")
    ap.add_argument("title", nargs="*", help="judul mentah (boleh beberapa)")
    ap.add_argument("--artist", default="", help="artis terstruktur (Spotify/YouTube Music)")
    ap.add_argument("--channel", default="", help="nama kanal/pengunggah (YouTube/SoundCloud)")
    ap.add_argument("--file", help="berkas teks, satu judul per baris ('-' = stdin)")
    args = ap.parse_args(argv)
    lines = list(args.title)
    if args.file:
        src = sys.stdin if args.file == "-" else open(args.file, encoding="utf-8")
        lines += [ln.rstrip("\n") for ln in src if ln.strip()]
    if not lines:
        ap.error("beri judul sebagai argumen atau lewat --file")
    for ln in lines:
        cands = candidates(ln, args.artist, args.channel)
        r = clean_track(ln, args.artist, args.channel)
        print(f"{ln}\n  -> {r.artist or '?'} | {r.title}")
        for a, t in cands[1:]:
            print(f"     cadangan: {a} | {t}")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
