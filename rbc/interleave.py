"""Build an nth-track interleave across an artist's studio albums.

For each track position *n* (1, 2, 3, ...) the interleave plays track *n* of
every album in release order, then moves to position *n + 1*.  With Radiohead
that gives Planet Telex, Airbag, Everything in Its Right Place, ... followed by
The Bends, Paranoid Android, Kid A, ... and so on.

Canonical album/track data comes from :mod:`rbc.catalog` (researched from
Wikipedia), never from local tags: the library may hold re-issues, bonus
discs, or split editions that would distort the pass order.  Local songs are
matched to canonical entries by artist, album, disc 1 only, and title (with
track number as a fallback).  Anything missing from the library is reported
rather than silently reordered, so a partial album still plays in the right
sequence.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from .catalog import Album, find_artist, normalize
from .library import Song

_FUZZY_THRESHOLD = 0.75


@dataclass(frozen=True)
class Interleave:
    """A ready-to-play interleaved set plus a report of what was skipped."""

    artist: str
    entries: tuple[tuple[str, int, Song], ...]
    missing: tuple[str, ...]
    albums_used: tuple[str, ...]

    @property
    def locations(self) -> tuple[str, ...]:
        return tuple(song.location for _, _, song in self.entries)


def _album_candidates(songs: list[Song], artist: str, album: Album) -> list[Song]:
    artist_key = normalize(artist)
    album_key = normalize(album.title)
    return [
        song
        for song in songs
        if normalize(song.artist) == artist_key
        and song.disc_number in (0, 1)  # disc 2+ is a bonus/special edition
        and (
            normalize(song.album) == album_key
            or normalize(song.album).startswith(album_key + " ")
        )
    ]


def _pick(
    candidates: list[Song], used: set[str], title: str, position: int
) -> Song | None:
    free = [s for s in candidates if s.location not in used]
    if not free:
        return None

    want = normalize(title)

    exact = [s for s in free if normalize(s.title) == want]
    if exact:
        return exact[0]

    by_number = [s for s in free if s.track_number == position]
    if by_number:
        # Prefer the canonical edition over a split/alternate copy.
        return by_number[0]

    scored: list[tuple[float, Song]] = []
    for song in free:
        have = normalize(song.title)
        if want in have or have in want:
            scored.append((2.0, song))
            continue
        ratio = SequenceMatcher(None, want, have).ratio()
        if ratio >= _FUZZY_THRESHOLD:
            scored.append((ratio, song))
    if not scored:
        return None
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[0][1]


def build(
    songs: list[Song],
    artist: str,
    catalog: dict[str, tuple[Album, ...]],
) -> Interleave:
    """Interleave ``artist``'s canonical albums as found in ``songs``."""
    key = find_artist(catalog, artist)
    if key is None:
        known = ", ".join(sorted(catalog))
        raise ValueError(f"No studio-album catalog for '{artist}'. Known artists: {known}")

    albums = catalog[key]
    by_position: dict[int, list[tuple[str, Song]]] = {}
    missing: list[str] = []
    albums_used: list[str] = []

    for album in albums:
        candidates = _album_candidates(songs, key, album)
        if not candidates:
            missing.append(f"{album.title}: album not in library ({len(album.tracks)} tracks)")
            continue

        used: set[str] = set()
        found = 0
        for position, title in enumerate(album.tracks, start=1):
            song = _pick(candidates, used, title, position)
            if song is None:
                missing.append(
                    f"{album.title}: track {position} '{title}' not in library"
                )
                continue
            used.add(song.location)
            found += 1
            by_position.setdefault(position, []).append((album.title, song))

        if found:
            albums_used.append(album.title)
        if found < len(album.tracks):
            missing.append(
                f"{album.title}: {found}/{len(album.tracks)} tracks available"
            )

    entries: list[tuple[str, int, Song]] = []
    for position in sorted(by_position):
        for album_title, song in by_position[position]:
            entries.append((album_title, position, song))

    return Interleave(
        artist=key,
        entries=tuple(entries),
        missing=tuple(missing),
        albums_used=tuple(albums_used),
    )
