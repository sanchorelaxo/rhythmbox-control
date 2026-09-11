"""Tests for rbc.cli — the natural-language command-line entry point."""
import os

from rbc import cli

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


class FakePlayer:
    """Stands in for the real transport; records play() calls."""

    def __init__(self, *args, **kwargs):
        self.plays = []

    def play(self, locations, shuffle=False):
        self.plays.append((tuple(locations), shuffle))


def test_main_resolves_automatic_playlist(monkeypatch, capsys):
    """``main`` must hand the song list to ``load_playlists`` so automatic
    playlists (e.g. the Four Tet smart playlist) resolve to real locations."""
    dispatched = {}

    def fake_run_command(command, player):
        dispatched["command"] = command
        return command.message

    monkeypatch.setattr(cli, "Player", FakePlayer)
    monkeypatch.setattr(cli, "run_command", fake_run_command)

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "play", "four", "tet", "playlist",
    ])

    assert rc == 0
    cmd = dispatched["command"]
    assert cmd.verb == "play"
    assert cmd.locations, "automatic playlist should resolve to song locations"
    assert all(loc.startswith("file:///") for loc in cmd.locations)


def test_main_transport_verb(monkeypatch, capsys):
    """Transport verbs resolve without touching the library-play path."""
    dispatched = {}

    def fake_run_command(command, player):
        dispatched["command"] = command
        return command.message

    monkeypatch.setattr(cli, "Player", FakePlayer)
    monkeypatch.setattr(cli, "run_command", fake_run_command)

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "pause",
    ])

    assert rc == 0
    assert dispatched["command"].verb == "pause"
