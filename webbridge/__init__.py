"""Jembatan antara extension browser dan Senandung.

    cleaner : membersihkan artis/judul (stdlib saja, juga bisa dipakai dari baris perintah)
    server  : server HTTP lokal yang menerima lagu dari extension (stdlib saja)
    qt      : pembungkus Qt (sinyal ke thread UI)
"""
from .cleaner import candidates, clean_artist, clean_track, first_artist, search_candidates

__all__ = ["candidates", "clean_artist", "clean_track", "first_artist", "search_candidates"]
