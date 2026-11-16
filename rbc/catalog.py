"""Canonical studio-album catalog, researched from Wikipedia album pages.

The data in ``data/studio_albums.json`` lists, per artist, only original
studio albums in release order and only the tracks on the original release:
no re-issues, compilations, live albums, deluxe editions, bonus discs, or
special double-album editions.

Radiohead's ``Pablo Honey`` is intentionally absent: the catalog covers the
eight albums from ``The Bends`` onward.

Track titles are stored as plain text (wiki markup stripped) so they can be
matched against local ``rhythmdb.xml`` tags.
"""
from __future__ import annotations

import json
import os
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "studio_albums.json")


@dataclass(frozen=True)
class Album:
    title: str
    tracks: tuple[str, ...]


def normalize(text: str) -> str:
    """Fold case, accents, and punctuation for tolerant title/name matching."""
    folded = unicodedata.normalize("NFKD", text or "")
    ascii_text = folded.encode("ascii", "ignore").decode("ascii")
    cleaned = "".join(ch if ch.isalnum() else " " for ch in ascii_text.lower())
    return " ".join(cleaned.split())


@lru_cache(maxsize=1)
def load_catalog(path: str = DATA_FILE) -> dict[str, tuple[Album, ...]]:
    """Return ``{artist: (Album, ...)}`` in release order."""
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    return {
        artist: tuple(Album(a["title"], tuple(a["tracks"])) for a in albums)
        for artist, albums in raw.items()
    }


def find_artist(catalog: dict[str, tuple[Album, ...]], name: str) -> str | None:
    """Resolve ``name`` to a catalog artist key, tolerating accents/case."""
    want = normalize(name)
    for artist in catalog:
        if normalize(artist) == want:
            return artist
    return None
