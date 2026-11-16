"""Build a live-recordings playlist for one artist.

Two signals are combined:

* **Local tags** -- a song counts as live when its title or its album title
  contains the word ``live``.  This catches properly tagged live albums, the
  ``(Live in ...)`` suffixes on bonus discs, and one-off live files.
* **Researched live releases** -- ``data/live_albums.json`` lists each artist's
  official live albums (Wikipedia), with track lists where they were readable.
  A release matches when its title appears in a local album tag (for example
  ``Debut Live`` inside ```Live Box CD1 [Debut Live]```), and individual tracks
  match files whose album tag is missing, which is how untagged live recordings
  still land in the playlist.

Unlike the nth-track studio interleave there is no re-ordering: the playlist is
just every live recording found, grouped by album in library order.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache

from .catalog import find_artist, normalize
from .library import Song, in_library_album_order

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "live_albums.json")

_LIVE_WORD = re.compile(r"\blive\b", re.IGNORECASE)
_FUZZY_THRESHOLD = 0.8
_UNTAGGED_ALBUMS = {"", "unknown", "unknown album"}


@dataclass(frozen=True)
class LiveSet:
    """Live recordings for one artist plus a report of unused live releases."""

    artist: str
    songs: tuple[Song, ...]
    releases_used: tuple[str, ...]
    missing: tuple[str, ...]

    @property
    def locations(self) -> tuple[str, ...]:
        return tuple(song.location for song in self.songs)


@lru_cache(maxsize=1)
def load_live_catalog(path: str = DATA_FILE) -> dict[str, tuple[dict, ...]]:
    """Return ``{artist: ({"title": str, "tracks": (str, ...)}, ...)}``."""
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    return {
        artist: tuple(
            {"title": release["title"], "tracks": tuple(release.get("tracks", ()))}
            for release in releases
        )
        for artist, releases in raw.items()
    }


def _title_score(want: str, have: str) -> float:
    """Similarity for matching a canonical live track to an untagged file.

    Substring hits do not count here: an untagged ``Isobel (Portishead remix)``
    must not be mistaken for the live ``Isobel``.
    """
    if not want or not have:
        return 0.0
    return SequenceMatcher(None, want, have).ratio()


def build(
    songs: list[Song],
    artist: str,
    catalog: dict[str, tuple[dict, ...]],
) -> LiveSet:
    """Collect every live recording by ``artist`` found in ``songs``."""
    key = find_artist(catalog, artist)
    if key is None:
        known = ", ".join(sorted(catalog)) or "none"
        raise ValueError(f"No live-album catalog for '{artist}'. Known artists: {known}")

    artist_key = normalize(key)
    mine = [song for song in songs if normalize(song.artist) == artist_key]
    if not mine:
        return LiveSet(artist=key, songs=(), releases_used=(), missing=())

    chosen: dict[str, Song] = {}

    def take(song: Song) -> None:
        chosen.setdefault(song.location, song)

    for song in mine:
        if _LIVE_WORD.search(song.title) or _LIVE_WORD.search(song.album):
            take(song)

    used: list[str] = []
    missing: list[str] = []
    for release in catalog.get(key, ()):
        title = release["title"]
        release_key = normalize(title)
        on_album = [song for song in mine if release_key and release_key in normalize(song.album)]
        hits = 0
        for song in on_album:
            take(song)
            hits += 1

        tracks = release["tracks"]
        for track in tracks:
            want = normalize(track)
            best: Song | None = None
            best_score = 0.0
            for song in mine:
                if song.location in chosen:
                    continue
                if normalize(song.album) not in _UNTAGGED_ALBUMS:
                    continue
                score = _title_score(want, normalize(song.title))
                if score > best_score:
                    best, best_score = song, score
            if best is not None and best_score >= _FUZZY_THRESHOLD:
                take(best)
                hits += 1

        if not hits and tracks:
            # Fall back to title credit: a bonus disc filed under the studio
            # album still holds this release's recordings.
            for track in tracks:
                want = normalize(track)
                if any(want and want in normalize(song.title) for song in chosen.values()):
                    hits += 1
        if hits:
            used.append(title)
        elif tracks:
            missing.append(
                f"{title}: no matching recordings found ({len(tracks)} tracks)"
            )

    ordered = in_library_album_order(list(chosen.values()))
    return LiveSet(
        artist=key,
        songs=tuple(ordered),
        releases_used=tuple(used),
        missing=tuple(missing),
    )
