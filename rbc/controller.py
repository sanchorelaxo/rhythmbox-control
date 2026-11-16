"""Resolve parsed Intents into concrete Commands and dispatch them to a player."""
from __future__ import annotations

from dataclasses import dataclass

from .catalog import Album, load_catalog
from .interleave import build as build_interleave
from .library import Playlist, Song
from .live import build as build_live, load_live_catalog
from .matcher import (
    Match,
    match_album_by_artist,
    match_closest,
    match_playlist,
    match_shuffle,
    match_song_by_artist,
    match_artist,
)
from .parser import Intent
from .player import QUEUE_PLAYLIST, queue_playlist_name


@dataclass(frozen=True)
class Command:
    """A resolved action ready to hand to a player transport.

    ``verb`` is the transport method name (play/pause/resume/next/previous/
    quit/refresh) or ``none`` when nothing matched.  ``message`` is a short
    human-readable summary.
    """

    verb: str
    locations: tuple[str, ...] = ()
    shuffle: bool = False
    message: str = ""
    playlist: str = ""
    warnings: tuple[str, ...] = ()


class Controller:
    """Maps Intents to Commands using the loaded library and matcher."""

    def __init__(
        self,
        songs: list[Song],
        playlists: list[Playlist],
        catalog: dict[str, tuple[Album, ...]] | None = None,
        live_catalog: dict[str, tuple[dict, ...]] | None = None,
    ):
        self.songs = songs
        self.playlists = playlists
        self.catalog = catalog if catalog is not None else load_catalog()
        self.live_catalog = (
            live_catalog if live_catalog is not None else load_live_catalog()
        )

    def resolve(self, intent: Intent) -> Command:
        action = intent.action
        if action in ("pause", "resume", "next", "previous", "refresh"):
            return Command(action, message=_TRANSPORT_MESSAGE[action])
        if action == "quit":
            return Command("quit", message="Stopping Rhythmbox")

        if action == "play":
            return self._resolve_play(intent)
        if action == "shuffle":
            return self._resolve_shuffle(intent)
        if action == "nth":
            return self._resolve_nth(intent)
        if action == "live":
            return self._resolve_live(intent)
        if action == "visualize":
            name = intent.query or "goom"
            return Command("visualize", message=f"Visualization '{name}' ready")
        if action == "remove_tee":
            return Command("remove_tee", message="Removing visualization tee")
        if action == "snowmix_feeds":
            return Command("snowmix_feeds", message="Detecting Snowmix feeds")
        return Command("none", message=f"No match for '{intent.query}'")

    def _resolve_play(self, intent: Intent) -> Command:
        match = self._match_for(intent)
        return self._build("play", match, shuffle=False)

    def _resolve_shuffle(self, intent: Intent) -> Command:
        match = self._match_for(intent)
        return self._build("shuffle", match, shuffle=True)

    def _resolve_nth(self, intent: Intent) -> Command:
        artist = (intent.artist or intent.query).strip()
        try:
            mix = build_interleave(self.songs, artist, self.catalog)
        except ValueError as exc:
            return Command("none", message=str(exc))
        if not mix.entries:
            return Command(
                "none",
                message=f"No library songs matched {mix.artist}'s studio albums",
            )
        name = queue_playlist_name(mix.artist)
        message = (
            f"Playing {len(mix.entries)} songs in '{name}' "
            f"(nth-track interleave of {len(mix.albums_used)} {mix.artist} albums)"
        )
        return Command(
            "play",
            mix.locations,
            shuffle=False,
            message=message,
            playlist=name,
            warnings=mix.missing,
        )

    def _resolve_live(self, intent: Intent) -> Command:
        artist = (intent.artist or intent.query).strip()
        try:
            mix = build_live(self.songs, artist, self.live_catalog)
        except ValueError as exc:
            return Command("none", message=str(exc))
        if not mix.songs:
            return Command(
                "none",
                message=f"No live recordings for {mix.artist} in the library",
            )
        name = queue_playlist_name(f"live {mix.artist}")
        release_count = len(mix.releases_used)
        release_word = "release" if release_count == 1 else "releases"
        message = (
            f"Playing {len(mix.songs)} live songs in '{name}' "
            f"({release_count} live {release_word} of {mix.artist})"
        )
        return Command(
            "play",
            mix.locations,
            shuffle=False,
            message=message,
            playlist=name,
            warnings=mix.missing,
        )

    def _match_for(self, intent: Intent) -> Match:
        target = intent.target
        if target == "playlist":
            return match_playlist(intent.query, self.playlists)
        if target == "artist":
            return match_artist(intent.artist or intent.query, self.songs)
        if target == "song_by_artist":
            return match_song_by_artist(intent.query, intent.artist or "", self.songs)
        if target == "album_by_artist":
            return match_album_by_artist(intent.query, intent.artist or "", self.songs)
        if target == "closest" and intent.action == "shuffle":
            return match_shuffle(intent.query, self.songs, self.playlists)
        return match_closest(intent.query, self.songs)

    @staticmethod
    def _build(verb: str, match: Match, shuffle: bool) -> Command:
        if match.kind == "none":
            return Command("none", message=f"No match for '{match.name}'")
        message = _describe(match, shuffle)
        return Command(verb, match.locations, shuffle=shuffle, message=message)


def run_command(command: Command, player) -> str:
    """Dispatch a resolved Command to a player transport and return a message."""
    if command.verb == "none":
        return command.message
    if command.verb == "play" or command.verb == "shuffle":
        player.play(
            command.locations,
            shuffle=command.shuffle,
            name=command.playlist or QUEUE_PLAYLIST,
        )
        return command.message
    method = getattr(player, command.verb, None)
    if method is None:
        return f"Unknown verb '{command.verb}'"
    method()
    return command.message


def _describe(match: Match, shuffle: bool) -> str:
    n = len(match.locations)
    word = "Shuffling" if shuffle else "Playing"
    if match.kind == "genre":
        return f"{word} {n} songs in genre '{match.name}'"
    if match.kind == "artist":
        return f"{word} {n} songs by {match.name}"
    if match.kind == "album":
        return f"{word} {n} songs from album '{match.name}'"
    if match.kind == "playlist":
        return f"{word} playlist '{match.name}' ({n} songs)"
    if match.kind == "song":
        return f"{word} '{match.name}'"
    return f"{word} {n} songs"


_TRANSPORT_MESSAGE = {
    "pause": "Paused",
    "resume": "Resumed",
    "next": "Next song",
    "previous": "Previous song",
    "refresh": "Refreshing Rhythmbox database",
}
