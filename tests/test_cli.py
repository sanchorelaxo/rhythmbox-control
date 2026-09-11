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


def test_main_visualize_emits_console_snippet(monkeypatch, capsys):
    """``visualize`` must not touch the transport; it prints a Python-Console
    snippet that calls ``add_tee``."""
    monkeypatch.setattr(cli, "Player", FakePlayer)

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "visualize", "goom",
    ])

    out = capsys.readouterr().out
    assert rc == 0
    assert "add_tee" in out
    assert "shell.get_player().props.player" in out


def test_main_remove_tee_emits_console_snippet(monkeypatch, capsys):
    monkeypatch.setattr(cli, "Player", FakePlayer)

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "stop", "visualization",
    ])

    out = capsys.readouterr().out
    assert rc == 0
    assert "remove_tee" in out


def test_main_visualize_unknown_factory_fails(monkeypatch, capsys):
    """An unknown GStreamer factory must fail with a non-zero exit and an error
    message rather than emitting a broken snippet."""
    monkeypatch.setattr(cli, "Player", FakePlayer)

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "visualize", "definitely-not-a-real-element",
    ])

    out = capsys.readouterr().out
    assert rc == 1
    assert "not found" in out
    assert "add_tee" not in out


def test_main_visualize_shmsink_emits_snowmix_snippet(monkeypatch, capsys):
    """``--sink shmsink --feed-socket <path>`` must emit a snippet that writes
    the visualization into a Snowmix feed socket instead of an X window."""
    monkeypatch.setattr(cli, "Player", FakePlayer)

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "--sink", "shmsink",
        "--feed-socket", "/tmp/feed1-control-pipe",
        "visualize",
    ])

    out = capsys.readouterr().out
    assert rc == 0
    assert "add_tee" in out
    assert "shmsink" in out
    assert "/tmp/feed1-control-pipe" in out
    assert "ximagesink" not in out


def test_main_visualize_shmsink_requires_feed_socket(monkeypatch, capsys):
    """``--sink shmsink`` without ``--feed-socket`` must fail cleanly."""
    monkeypatch.setattr(cli, "Player", FakePlayer)

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "--sink", "shmsink",
        "visualize",
    ])

    out = capsys.readouterr().out
    assert rc == 1
    assert "feed-socket" in out
    assert "add_tee" not in out


def test_main_detect_snowmix_feeds(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(cli, "Player", FakePlayer)
    (tmp_path / "feed1-control-pipe").write_text("")
    (tmp_path / "mixer1").write_text("")

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "--sockets-dir", str(tmp_path),
        "detect", "snowmix", "feeds",
    ])

    out = capsys.readouterr().out
    assert rc == 0
    assert "feed1-control-pipe" in out
    assert "mixer1" in out


def test_main_detect_snowmix_feeds_none(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(cli, "Player", FakePlayer)

    rc = cli.main([
        "--rhythmdb", os.path.join(FIXTURES, "rhythmdb_sample.xml"),
        "--playlists", os.path.join(FIXTURES, "playlists_sample.xml"),
        "--sockets-dir", str(tmp_path),
        "detect", "snowmix", "feeds",
    ])

    out = capsys.readouterr().out
    assert rc == 1
    assert "No Snowmix feed sockets" in out
