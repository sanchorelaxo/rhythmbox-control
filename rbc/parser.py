"""Parse natural-language Rhythmbox commands into structured Intents.

The parser is deliberately conservative: it recognizes a small, well-defined
set of phrasings and falls back to a ``closest`` search for anything else.
Matching *what* a ``closest`` query refers to (genre/artist/album/song) is the
job of :mod:`rbc.matcher`, not the parser.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Intent:
    """A parsed command.

    Attributes:
        action: transport action or one of ``play`` / ``shuffle`` / ``refresh`` /
            ``nth`` (nth-track studio-album interleave) / ``live`` (live-recording
            playlist).
        target: what ``query`` refers to (genre, artist, album, song, playlist,
            closest, song_by_artist, album_by_artist) or ``None`` for transport
            actions that carry no query.
        query: primary search term (the thing to play/shuffle).
        artist: artist filter for ``... by <artist>`` phrasings.
    """

    action: str
    target: str | None = None
    query: str = ""
    artist: str | None = None


# Words that, when placed between "play" and "by <artist>", mean "play the
# artist" rather than "play a song literally titled <word>".
_ARTIST_FILLERS = frozenset(
    {"something", "some music", "some songs", "some tunes", "stuff", "music"}
)


def parse(command: str) -> Intent:
    """Convert a natural-language command into an :class:`Intent`."""
    cmd = command.strip()
    low = cmd.lower()

    # Transport commands (exact or prefix matches, checked before "play X").
    if low in ("pause",):
        return Intent("pause")
    if low in ("resume", "play"):
        return Intent("resume")
    if low in ("next", "next song"):
        return Intent("next")
    if low in ("previous", "prev", "previous song"):
        return Intent("previous")
    if low in ("stop", "quit", "stop rhythmbox", "quit rhythmbox"):
        return Intent("quit")
    if low.startswith("refresh"):
        return Intent("refresh")

    if low.startswith(("nth track", "interleave ")):
        return _parse_nth(cmd)

    album_interleave = _parse_album_interleave(cmd)
    if album_interleave is not None:
        return album_interleave

    live_playlist = _parse_live_playlist(cmd)
    if live_playlist is not None:
        return live_playlist

    if low.startswith("shuffle "):
        rest = cmd[len("shuffle "):].strip()
        return _parse_shuffle(rest)

    if low.startswith("play "):
        rest = cmd[len("play "):].strip()
        album_interleave = _parse_album_interleave(rest)
        if album_interleave is not None:
            return album_interleave
        live_playlist = _parse_live_playlist(rest)
        if live_playlist is not None:
            return live_playlist
        return _parse_play(rest)

    # Visualization ("Doing Cool Things(tm)"): build and attach/remove a
    # GStreamer tee element.  Checked before the generic "play X" fallback so
    # "visualize goom" does not become a closest-match play.
    if low in ("visualize", "visualization", "show visualization", "start visualization"):
        return Intent("visualize")
    if low.startswith("visualize "):
        return Intent("visualize", query=cmd[len("visualize "):].strip())
    if low in ("stop visualization", "remove visualization", "stop visualize", "remove visualize"):
        return Intent("remove_tee")

    if low in ("detect snowmix feeds", "snowmix feeds", "list snowmix feeds"):
        return Intent("snowmix_feeds")

    # Unknown command: fall back to a closest-match "play".
    return Intent("play", "closest", cmd)


_ALBUM_INTERLEAVE = re.compile(
    r"^(?:an?\s+)?(?:album\s+)?interleave(?:\s+playlist)?(?:\s+for)?\s+(?P<artist>.+)$",
    re.IGNORECASE,
)


def _parse_album_interleave(text: str) -> Intent | None:
    """Parse "an album interleave playlist for <artist>" and close variants."""
    match = _ALBUM_INTERLEAVE.match(text.strip())
    if not match:
        return None
    artist = match.group("artist").strip()
    if not artist:
        return None
    return Intent("nth", "artist", artist, artist)


_LIVE_PLAYLIST = re.compile(
    r"^(?:an?\s+)?live\s+(?:(?:album|tracks?|songs|recordings|playlist)"
    r"(?:\s+(?:playlist|for|by))?|(?:for|by))\s+(?P<artist>.+)$",
    re.IGNORECASE,
)


def _parse_live_playlist(text: str) -> Intent | None:
    """Parse "a live playlist for <artist>" and close variants."""
    match = _LIVE_PLAYLIST.match(text.strip())
    if not match:
        return None
    artist = match.group("artist").strip()
    for linker in ("for ", "by "):
        if artist.lower().startswith(linker):
            artist = artist[len(linker):].strip()
    if not artist:
        return None
    return Intent("live", "artist", artist, artist)


def _parse_nth(rest: str) -> Intent:
    text = rest.strip()
    low = text.lower()
    if low.startswith("interleave "):
        text = text[len("interleave "):].strip()
    else:
        text = text[len("nth track"):].lstrip("s").strip()
    if text.lower().startswith("of "):
        text = text[3:].strip()
    return Intent("nth", "artist", text, text or None)


def _parse_shuffle(rest: str) -> Intent:
    if " by " in rest:
        left, artist = rest.rsplit(" by ", 1)
        left = left.strip()
        artist = artist.strip()
        if left.lower().endswith(" album"):
            album = left[: -len(" album")].strip()
            return Intent("shuffle", "album_by_artist", album, artist)
    return Intent("shuffle", "closest", rest)


def _parse_play(rest: str) -> Intent:
    if rest.lower().startswith(("nth track", "interleave ")):
        return _parse_nth(rest)

    if " by " in rest:
        left, artist = rest.rsplit(" by ", 1)
        left = left.strip()
        artist = artist.strip()
        low_left = left.lower()

        if low_left.endswith(" album"):
            album = left[: -len(" album")].strip()
            return Intent("play", "album_by_artist", album, artist)
        if low_left in _ARTIST_FILLERS:
            return Intent("play", "artist", artist=artist)
        return Intent("play", "song_by_artist", left, artist)

    low_rest = rest.lower()
    if low_rest.endswith(" playlist"):
        name = rest[: -len(" playlist")].strip()
        return Intent("play", "playlist", name)

    return Intent("play", "closest", rest)
