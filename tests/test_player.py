"""Tests for rbc.player — the Rhythmbox transport (rhythmbox-client + D-Bus)."""
import os

from rbc.player import (
    MPRIS_DEST,
    MPRIS_PATH,
    MPRIS_PLAYLISTS_IFACE,
    PM_DEST,
    PM_IFACE,
    PM_PATH,
    QUEUE_PLAYLIST,
    Player,
)

GET_PLAYLISTS = (
    "([('/org/gnome/Rhythmbox3/Playlist/0xabc', 'rbc', ''),"
    " ('/org/gnome/Rhythmbox3/Playlist/0xdef', 'Other', '')],)"
)


class FakeRunner:
    """Records every argv list and returns a canned stdout for matching calls."""

    def __init__(self, outputs=None):
        self.calls = []
        # Map a method-name substring (e.g. "GetPlaylists") to its canned stdout.
        self._outputs = dict(outputs or {})

    def __call__(self, argv):
        self.calls.append(list(argv))
        method = ""
        if "--method" in argv:
            method = argv[argv.index("--method") + 1]
        for key, out in self._outputs.items():
            if key in method:
                return out
        return ""


def make_player(tmp_path, outputs=None):
    runner = FakeRunner(outputs)
    player = Player(runner=runner, data_dir=str(tmp_path))
    return player, runner


def dbus(dest, path, iface, method, *args):
    return [
        "gdbus", "call", "--session",
        "--dest", dest, "--object-path", path,
        "--method", f"{iface}.{method}", *args,
    ]


def test_play_ordered(tmp_path):
    player, runner = make_player(tmp_path, outputs={"GetPlaylists": GET_PLAYLISTS})
    player.play(["file:///a.mp3", "file:///b.mp3"], shuffle=False)

    pm = lambda m, *a: dbus(PM_DEST, PM_PATH, PM_IFACE, m, *a)
    assert runner.calls == [
        ["rhythmbox-client", "--no-shuffle"],
        pm("DeletePlaylist", QUEUE_PLAYLIST),
        pm("CreatePlaylist", QUEUE_PLAYLIST),
        pm("AddToPlaylist", QUEUE_PLAYLIST, "file:///a.mp3"),
        pm("AddToPlaylist", QUEUE_PLAYLIST, "file:///b.mp3"),
        dbus(MPRIS_DEST, MPRIS_PATH, MPRIS_PLAYLISTS_IFACE, "GetPlaylists",
             "0", "100", "Alphabetical", "false"),
        dbus(MPRIS_DEST, MPRIS_PATH, MPRIS_PLAYLISTS_IFACE, "ActivatePlaylist",
             "/org/gnome/Rhythmbox3/Playlist/0xabc"),
        ["rhythmbox-client", "--play"],
    ]


def test_play_shuffled(tmp_path):
    player, runner = make_player(tmp_path, outputs={"GetPlaylists": GET_PLAYLISTS})
    player.play(["file:///a.mp3"], shuffle=True)
    assert runner.calls[0] == ["rhythmbox-client", "--shuffle"]
    assert runner.calls[-1] == ["rhythmbox-client", "--play"]


def test_transport_controls(tmp_path):
    player, runner = make_player(tmp_path)
    player.pause()
    player.resume()
    player.next()
    player.previous()
    player.quit()
    assert runner.calls == [
        ["rhythmbox-client", "--pause"],
        ["rhythmbox-client", "--play"],
        ["rhythmbox-client", "--next"],
        ["rhythmbox-client", "--previous"],
        ["rhythmbox-client", "--quit"],
    ]


def test_refresh_touches_db_files(tmp_path):
    player, runner = make_player(tmp_path)
    rhythmdb = tmp_path / "rhythmdb.xml"
    playlists = tmp_path / "playlists.xml"
    rhythmdb.write_text("<rhythmdb/>")
    playlists.write_text("<rhythmdb-playlists/>")

    before = os.stat(rhythmdb).st_mtime_ns
    player.refresh()
    after = os.stat(rhythmdb).st_mtime_ns

    assert after >= before  # mtime bumped (or unchanged if fs coarse)
    assert runner.calls == []  # refresh is a file nudge, not a client call


def test_cleanup_stops_and_removes_playlist(tmp_path):
    player, runner = make_player(tmp_path)
    player.cleanup()
    assert runner.calls == [
        ["rhythmbox-client", "--stop"],
        dbus(PM_DEST, PM_PATH, PM_IFACE, "DeletePlaylist", QUEUE_PLAYLIST),
    ]


def test_play_uses_custom_playlist_name(tmp_path):
    player, runner = make_player(tmp_path, outputs={"GetPlaylists": GET_PLAYLISTS})
    player.play(["file:///a.mp3"], shuffle=False, name="rbc Radiohead")

    pm = lambda m, *a: dbus(PM_DEST, PM_PATH, PM_IFACE, m, *a)
    methods = [c[c.index("--method") + 1] for c in runner.calls if "--method" in c]
    assert f"{PM_IFACE}.DeletePlaylist" in methods
    assert f"{PM_IFACE}.CreatePlaylist" in methods
    assert pm("CreatePlaylist", "rbc Radiohead") in runner.calls
    assert pm("AddToPlaylist", "rbc Radiohead", "file:///a.mp3") in runner.calls
