"""Parse Rhythmbox's rhythmdb.xml and playlists.xml into plain data objects."""
from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Song:
    title: str
    artist: str
    album: str
    genre: str
    location: str
    type: str = "song"
    composer: str = ""
    rating: float = 0.0
    first_seen: int = 0
    last_seen: int = 0
    track_number: int = 0
    disc_number: int = 0


@dataclass(frozen=True)
class Playlist:
    name: str
    locations: tuple[str, ...] = field(default_factory=tuple)


def load_songs(path: str) -> list[Song]:
    """Load every ``type="song"`` entry from a rhythmdb.xml file."""
    root = ET.parse(path).getroot()
    songs: list[Song] = []
    for entry in root.findall("entry"):
        if entry.get("type") != "song":
            continue
        songs.append(_entry_to_song(entry))
    return songs


def _entry_to_song(entry: ET.Element) -> Song:
    def text(tag: str) -> str:
        el = entry.find(tag)
        return (el.text or "") if el is not None else ""

    def num(tag: str, cast):
        raw = text(tag)
        try:
            return cast(raw)
        except (ValueError, TypeError):
            return cast()  # type: ignore[call-arg]

    return Song(
        title=text("title"),
        artist=text("artist"),
        album=text("album"),
        genre=text("genre"),
        composer=text("composer"),
        location=text("location"),
        rating=num("rating", lambda s=None: float(s) if s else 0.0),
        first_seen=num("first-seen", lambda s=None: int(s) if s else 0),
        last_seen=num("last-seen", lambda s=None: int(s) if s else 0),
        track_number=num("track-number", lambda s=None: int(s) if s else 0),
        disc_number=num("disc-number", lambda s=None: int(s) if s else 0),
    )


# --- album ordering ----------------------------------------------------------
#
# rhythmdb.xml stores entries in the order they were imported, not in album
# order, so any set built straight from ``load_songs`` comes out shuffled.
# Playback follows list order, so sets must be sorted before being played.

_UNKNOWN_TRACK = 10**6


def album_order_key(song: Song) -> tuple[int, int, str]:
    """Sort key placing ``song`` at its position in its album.

    Disc number first, then track number.  Songs with no track number (0) sort
    after the tagged tracks of the same disc and fall back to the file name,
    which usually carries the numbering (``01. Foo.flac``).
    """
    return (
        song.disc_number if song.disc_number > 0 else 1,
        song.track_number if song.track_number > 0 else _UNKNOWN_TRACK,
        song.location,
    )


def in_album_order(songs: list[Song]) -> list[Song]:
    """Return one album's songs in disc/track order."""
    return sorted(songs, key=album_order_key)


def in_library_album_order(songs: list[Song]) -> list[Song]:
    """Return songs spanning several albums as album A->Z, then in album order."""
    return sorted(
        songs,
        key=lambda s: (s.album.strip().lower(), *album_order_key(s)),
    )


def load_playlists(path: str, songs: list[Song], now: int | None = None) -> list[Playlist]:
    """Load every playlist, resolving automatic playlists against ``songs``.

    ``now`` (epoch seconds) pins the clock used by ``current-time-within``
    queries so tests are deterministic.
    """
    root = ET.parse(path).getroot()
    playlists: list[Playlist] = []
    for pl in root.findall("playlist"):
        name = pl.get("name", "")
        kind = pl.get("type", "static")
        if kind == "static":
            locations = [el.text for el in pl.findall("location") if el.text]
        else:
            query = pl.find("conjunction")
            locations = (
                _evaluate_query(query, songs, now if now is not None else int(time.time()))
                if query is not None
                else []
            )
        playlists.append(Playlist(name=name, locations=tuple(locations)))
    return playlists


# --- smart-playlist query evaluation ---------------------------------------

def _evaluate_query(node: ET.Element | None, songs: list[Song], now: int) -> list[str]:
    """Return the locations of ``songs`` matching a playlist query tree."""
    if node is None:
        return []
    return [s.location for s in songs if _matches(node, s, now)]


def _matches(node: ET.Element, song: Song, now: int) -> bool:
    tag = node.tag
    if tag == "conjunction":
        return all(_matches(c, song, now) for c in node)
    if tag == "disjunction":
        return any(_matches(c, song, now) for c in node)
    if tag == "subquery":
        return _matches(node[0], song, now) if len(node) else True

    value = (node.text or "").strip()
    prop = node.get("prop", "")
    field = _field_for(song, prop)

    if tag == "equals":
        return field == value
    if tag == "like":
        return value.lower() in field.lower()
    if tag == "greater":
        try:
            return float(field) > float(value)
        except (ValueError, TypeError):
            return False
    if tag == "current-time-within":
        try:
            return now - int(field) <= int(value)
        except (ValueError, TypeError):
            return False
    return False


def _field_for(song: Song, prop: str) -> str:
    base = prop.removesuffix("-folded")
    mapping = {
        "type": song.type,
        "title": song.title,
        "artist": song.artist,
        "album": song.album,
        "genre": song.genre,
        "composer": song.composer,
    }
    if base in mapping:
        return mapping[base]
    if base == "rating":
        return str(song.rating)
    if base in ("first-seen", "first_seen"):
        return str(song.first_seen)
    if base in ("last-seen", "last_seen"):
        return str(song.last_seen)
    return ""
