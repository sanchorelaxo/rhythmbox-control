"""Fuzzy matching: turn a query string into songs or playlist locations.

Matching strategy:

* Genre matching is a case-insensitive **substring** test (``"rock"`` matches
  ``Rock``, ``Rock/Pop``, ``Progressive Rock``, ...).  It is checked first by
  :func:`match_closest`.
* Artist / album / song / playlist matching uses
  :func:`difflib.SequenceMatcher` similarity, returning the single best
  candidate above :data:`MIN_SCORE`.
* ``<thing> by <artist>`` phrasings match within a single artist's songs only.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from .library import Playlist, Song, in_album_order, in_library_album_order

MIN_SCORE = 0.5


@dataclass(frozen=True)
class Match:
    """A resolved query.

    ``kind`` is one of genre/artist/album/song/playlist/none; ``name`` is the
    matched entity's display name; ``locations`` are the song URIs to play.
    """

    kind: str
    name: str
    locations: tuple[str, ...] = ()
    score: float = 1.0


def _ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _group(songs: list[Song], attr: str) -> dict[str, list[Song]]:
    groups: dict[str, list[Song]] = {}
    for s in songs:
        key = getattr(s, attr).strip()
        if key:
            groups.setdefault(key, []).append(s)
    return groups


def _best_name(query: str, names) -> tuple[str, float]:
    best_name, best_score = "", -1.0
    for name in names:
        score = _ratio(query, name)
        if score > best_score:
            best_name, best_score = name, score
    return best_name, best_score


def _no_match(query: str) -> Match:
    return Match("none", query, ())


# --- single-entity matchers --------------------------------------------------

def match_genre(query: str, songs: list[Song]) -> Match:
    q = query.lower()
    hits = [s for s in songs if q in s.genre.lower()]
    if not hits:
        return _no_match(query)
    return Match("genre", query, tuple(s.location for s in in_library_album_order(hits)))


def match_artist(query: str, songs: list[Song]) -> Match:
    name, score = _best_name(query, _group(songs, "artist").keys())
    if score < MIN_SCORE:
        return _no_match(query)
    locs = tuple(
        s.location
        for s in in_library_album_order(_group(songs, "artist")[name])
    )
    return Match("artist", name, locs, score)


def match_album(query: str, songs: list[Song]) -> Match:
    name, score = _best_name(query, _group(songs, "album").keys())
    if score < MIN_SCORE:
        return _no_match(query)
    locs = tuple(
        s.location for s in in_album_order(_group(songs, "album")[name])
    )
    return Match("album", name, locs, score)


def match_song(query: str, songs: list[Song]) -> Match:
    name, score = _best_name(query, [s.title for s in songs])
    if score < MIN_SCORE:
        return _no_match(query)
    locs = tuple(s.location for s in songs if s.title == name)
    return Match("song", name, locs, score)


def match_playlist(query: str, playlists: list[Playlist]) -> Match:
    name, score = _best_name(query, [p.name for p in playlists])
    if score < MIN_SCORE:
        return _no_match(query)
    pl = next(p for p in playlists if p.name == name)
    return Match("playlist", name, pl.locations, score)


# --- combined matchers -------------------------------------------------------

def match_closest(query: str, songs: list[Song]) -> Match:
    """Resolve ``query`` to a genre (substring) or the best artist/album/song."""
    genre = match_genre(query, songs)
    if genre.kind == "genre":
        return genre

    best: Match | None = None
    # Order defines tie-breaking: song > album > artist (most specific first).
    for kind, matcher in (
        ("song", match_song),
        ("album", match_album),
        ("artist", match_artist),
    ):
        candidate = matcher(query, songs)
        if candidate.kind == "none":
            continue
        if best is None or candidate.score > best.score:
            best = candidate

    if best is None:
        return _no_match(query)
    return best


def match_shuffle(
    query: str, songs: list[Song], playlists: list[Playlist]
) -> Match:
    """Closest match among playlists and albums (the things worth shuffling)."""
    best: Match | None = None
    for candidate in (
        match_playlist(query, playlists),
        match_album(query, songs),
    ):
        if candidate.kind == "none":
            continue
        if best is None or candidate.score > best.score:
            best = candidate
    if best is None:
        return _no_match(query)
    return best


# --- "X by Y" matchers -------------------------------------------------------

def match_song_by_artist(title: str, artist: str, songs: list[Song]) -> Match:
    by_artist = [s for s in songs if _ratio(artist, s.artist) >= MIN_SCORE]
    if not by_artist:
        return _no_match(title)
    name, score = _best_name(title, [s.title for s in by_artist])
    if score < MIN_SCORE:
        return _no_match(title)
    locs = tuple(s.location for s in by_artist if s.title == name)
    return Match("song", name, locs, score)


def match_album_by_artist(album: str, artist: str, songs: list[Song]) -> Match:
    by_artist = [s for s in songs if _ratio(artist, s.artist) >= MIN_SCORE]
    if not by_artist:
        return _no_match(album)
    name, score = _best_name(album, [s.album for s in by_artist])
    if score < MIN_SCORE:
        return _no_match(album)
    locs = tuple(
        s.location
        for s in in_album_order([s for s in by_artist if s.album == name])
    )
    return Match("album", name, locs, score)
