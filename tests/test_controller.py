"""Tests for rbc.controller — Intent -> Command resolution and dispatch."""
import os

import pytest

from rbc.catalog import Album
from rbc.controller import Command, Controller, run_command
from rbc.library import Song, load_playlists, load_songs
from rbc.parser import Intent, parse
from rbc.player import QUEUE_PLAYLIST

from conftest import FIXTURES

DB = os.path.join(FIXTURES, "rhythmdb_sample.xml")
PL = os.path.join(FIXTURES, "playlists_sample.xml")


@pytest.fixture(scope="module")
def controller():
    songs = load_songs(DB)
    playlists = load_playlists(PL, songs)
    return Controller(songs, playlists)


class FakePlayer:
    def __init__(self):
        self.calls = []

    def play(self, locations, shuffle=False, name=QUEUE_PLAYLIST):
        self.calls.append(("play", locations, shuffle, name))
        return "playing"

    def pause(self):
        self.calls.append(("pause",))
        return "paused"

    def resume(self):
        self.calls.append(("resume",))
        return "resumed"

    def next(self):
        self.calls.append(("next",))
        return "next"

    def previous(self):
        self.calls.append(("previous",))
        return "previous"

    def quit(self):
        self.calls.append(("quit",))
        return "quitting"

    def refresh(self):
        self.calls.append(("refresh",))
        return "refreshed"


# --- play --------------------------------------------------------------------

def test_resolve_play_genre(controller):
    cmd = controller.resolve(parse("play rock"))
    assert cmd.verb == "play"
    assert cmd.shuffle is False
    assert len(cmd.locations) == 3


def test_resolve_play_artist(controller):
    cmd = controller.resolve(parse("play some music by Four Tet"))
    assert cmd.verb == "play"
    assert len(cmd.locations) == 3


def test_resolve_play_playlist(controller):
    cmd = controller.resolve(parse("play rock classics playlist"))
    assert cmd.verb == "play"
    assert len(cmd.locations) == 2


def test_resolve_play_song_by_artist(controller):
    cmd = controller.resolve(parse("play Daughter by Four Tet"))
    assert cmd.verb == "play"
    assert len(cmd.locations) == 1


def test_resolve_play_album_by_artist(controller):
    cmd = controller.resolve(parse("play New Energy album by Four Tet"))
    assert cmd.verb == "play"
    assert len(cmd.locations) == 2


# --- shuffle ------------------------------------------------------------------

def test_resolve_shuffle_closest_album(controller):
    cmd = controller.resolve(parse("shuffle New Energy"))
    assert cmd.verb == "shuffle"
    assert cmd.shuffle is True
    assert len(cmd.locations) == 2


def test_resolve_shuffle_album_by_artist(controller):
    cmd = controller.resolve(parse("shuffle New Energy album by Four Tet"))
    assert cmd.verb == "shuffle"
    assert len(cmd.locations) == 2


# --- transport ---------------------------------------------------------------

@pytest.mark.parametrize(
    "text,verb",
    [
        ("pause", "pause"),
        ("resume", "resume"),
        ("next song", "next"),
        ("previous song", "previous"),
        ("stop Rhythmbox", "quit"),
        ("refresh Rhythmbox database", "refresh"),
    ],
)
def test_resolve_transport(controller, text, verb):
    cmd = controller.resolve(parse(text))
    assert cmd.verb == verb


# --- visualization ("Doing Cool Things(tm)") --------------------------------

def test_resolve_visualize_default(controller):
    cmd = controller.resolve(parse("visualize"))
    assert cmd.verb == "visualize"
    assert "goom" in cmd.message


def test_resolve_visualize_named(controller):
    cmd = controller.resolve(parse("visualize projectm"))
    assert cmd.verb == "visualize"
    assert "projectm" in cmd.message


def test_resolve_remove_tee(controller):
    cmd = controller.resolve(parse("stop visualization"))
    assert cmd.verb == "remove_tee"


def test_resolve_snowmix_feeds(controller):
    cmd = controller.resolve(parse("detect snowmix feeds"))
    assert cmd.verb == "snowmix_feeds"


# --- no match ----------------------------------------------------------------

def test_resolve_no_match(controller):
    cmd = controller.resolve(parse("play zzzzzz"))
    assert cmd.verb == "none"
    assert cmd.locations == ()


# --- dispatch ----------------------------------------------------------------

def test_run_command_play(controller):
    player = FakePlayer()
    run_command(controller.resolve(parse("play rock")), player)
    assert player.calls[0][0] == "play"
    assert len(player.calls[0][1]) == 3


def test_run_command_shuffle_sets_shuffle(controller):
    player = FakePlayer()
    run_command(controller.resolve(parse("shuffle New Energy")), player)
    assert player.calls[0] == ("play", ("file:///home/rjodouin/Music/Four%20Tet/New%20Energy/Daughter.mp3",
                                        "file:///home/rjodouin/Music/Four%20Tet/New%20Energy/You%20Are%20Loved.mp3"), True, QUEUE_PLAYLIST)


def test_run_command_pause(controller):
    player = FakePlayer()
    run_command(controller.resolve(parse("pause")), player)
    assert player.calls == [("pause",)]


def test_run_command_stop(controller):
    player = FakePlayer()
    run_command(controller.resolve(parse("stop Rhythmbox")), player)
    assert player.calls == [("quit",)]


def test_run_command_refresh(controller):
    player = FakePlayer()
    run_command(controller.resolve(parse("refresh Rhythmbox database")), player)
    assert player.calls == [("refresh",)]


def test_run_command_no_match_skips_player(controller):
    player = FakePlayer()
    run_command(controller.resolve(parse("play zzzzzz")), player)
    assert player.calls == []


# --- nth-track interleave ----------------------------------------------------

def test_resolve_nth_tracks_names_playlist_with_artist_suffix():
    songs = load_songs(DB)
    controller = Controller(
        songs,
        [],
        {"Four Tet": (Album("New Energy", ("Daughter", "You Are Loved")),)},
    )
    cmd = controller.resolve(parse("nth tracks Four Tet"))
    assert cmd.verb == "play"
    assert cmd.shuffle is False
    assert cmd.playlist == "rbc Four Tet"
    assert cmd.message.count("rbc Four Tet") == 1
    assert len(cmd.locations) == 2


def test_resolve_nth_tracks_unknown_artist_is_no_match(controller):
    cmd = controller.resolve(parse("nth tracks Nobody"))
    assert cmd.verb == "none"
    assert "No studio-album catalog" in cmd.message


# --- live playlist -----------------------------------------------------------

def test_resolve_live_playlist_names_playlist_with_artist_suffix():
    songs = [
        Song(
            title="Hunter (Live)",
            artist="Björk",
            album="Hunter CDX",
            genre="",
            location="/music/hunter-live.mp3",
        )
    ]
    controller = Controller(songs, [], live_catalog={"Björk": ()})
    cmd = controller.resolve(parse("play a live playlist for Björk"))
    assert cmd.verb == "play"
    assert cmd.shuffle is False
    assert cmd.playlist == "rbc live Björk"
    assert len(cmd.locations) == 1
    assert "live songs" in cmd.message


def test_resolve_live_playlist_without_live_material_is_no_match(controller):
    cmd = controller.resolve(parse("live tracks Beirut"))
    assert cmd.verb == "none"
    assert "No live recordings" in cmd.message
