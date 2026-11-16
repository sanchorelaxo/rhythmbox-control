"""Transport layer: drive a running Rhythmbox via ``rhythmbox-client`` and D-Bus.

Playback is split across two mechanisms:

* ``rhythmbox-client`` for the transport verbs (play/pause/next/previous/quit).
* D-Bus (``gdbus call``) for building the *managed playlist* that ``play``
  resolves to.

Rhythmbox's play queue is FIFO: ``next`` advances, but ``previous`` has nothing
to go back to ("No previous song").  To make a resolved set of songs navigable
both ways, ``play`` writes them into a dedicated static playlist (the one named
:data:`QUEUE_PLAYLIST`) and activates it as the playing source instead of
enqueuing.  The playlist is recreated from scratch on every ``play`` call.

Rhythmbox applies these commands asynchronously, so each step in the ``play``
sequence is separated by ``delay`` seconds to let state settle.  Unit tests
inject ``delay=0`` and a fake runner; the live player (and the CLI) use a short
real delay.  ``refresh()`` nudges Rhythmbox's file monitors by touching
``rhythmdb.xml`` and ``playlists.xml`` so a running instance picks up recently
added playlists.

.. note::
    ``rhythmbox-client --play`` resumes a paused player ("resume playback if
    currently paused") and is a no-op while already playing, which is exactly
    the idempotent semantics ``resume()`` wants.  ``--play-pause`` toggles and
    is *not* used here: it races against the asynchronous ``--pause`` and can
    fail to resume.
"""
from __future__ import annotations

import os
import re
import subprocess
import time

DEFAULT_DATA_DIR = os.path.expanduser("~/.local/share/rhythmbox")

# D-Bus endpoints used to build and activate the managed playlist.
PM_DEST = "org.gnome.Rhythmbox3"
PM_PATH = "/org/gnome/Rhythmbox3/PlaylistManager"
PM_IFACE = "org.gnome.Rhythmbox3.PlaylistManager"

MPRIS_DEST = "org.mpris.MediaPlayer2.rhythmbox"
MPRIS_PATH = "/org/mpris/MediaPlayer2"
MPRIS_PLAYLISTS_IFACE = "org.mpris.MediaPlayer2.Playlists"

# Name of the static playlist that ``play`` recreates and activates.
QUEUE_PLAYLIST = "rbc"


def queue_playlist_name(suffix: str = "") -> str:
    """Managed playlist name, optionally with an artist suffix."""
    suffix = suffix.strip()
    return f"{QUEUE_PLAYLIST} {suffix}" if suffix else QUEUE_PLAYLIST


class Player:
    def __init__(self, runner=None, data_dir=DEFAULT_DATA_DIR, delay=0.0):
        self._run = runner or self._subprocess
        self.data_dir = data_dir
        self.delay = delay

    @staticmethod
    def _subprocess(argv):
        result = subprocess.run(argv, check=False, capture_output=True, text=True)
        return result.stdout

    def _sleep(self):
        if self.delay:
            time.sleep(self.delay)

    def _dbus(self, dest, path, method, *args):
        return self._run(
            [
                "gdbus", "call", "--session",
                "--dest", dest, "--object-path", path,
                "--method", method, *args,
            ]
        )

    # --- playlist management -------------------------------------------------

    def _delete_playlist(self, name):
        self._dbus(PM_DEST, PM_PATH, f"{PM_IFACE}.DeletePlaylist", name)

    def _create_playlist(self, name):
        self._dbus(PM_DEST, PM_PATH, f"{PM_IFACE}.CreatePlaylist", name)

    def _add_to_playlist(self, name, location):
        self._dbus(PM_DEST, PM_PATH, f"{PM_IFACE}.AddToPlaylist", name, location)

    def _playlist_id(self, name):
        """Resolve a playlist name to its MPRIS object path."""
        out = self._dbus(
            MPRIS_DEST, MPRIS_PATH,
            f"{MPRIS_PLAYLISTS_IFACE}.GetPlaylists",
            "0", "100", "Alphabetical", "false",
        )
        for path, plname, _ in re.findall(r"\('([^']*)', '([^']*)', '([^']*)'\)", out):
            if plname == name:
                return path
        return None

    def _activate_playlist(self, playlist_id):
        self._dbus(
            MPRIS_DEST, MPRIS_PATH,
            f"{MPRIS_PLAYLISTS_IFACE}.ActivatePlaylist", playlist_id,
        )

    # --- transport -----------------------------------------------------------

    def play(self, locations, shuffle=False, name=QUEUE_PLAYLIST):
        self.set_shuffle(shuffle)
        self._sleep()

        self._delete_playlist(name)
        self._sleep()
        self._create_playlist(name)
        self._sleep()
        for location in locations:
            self._add_to_playlist(name, location)
        self._sleep()

        playlist_id = self._playlist_id(name)
        self._activate_playlist(playlist_id)
        self._sleep()

        self._run(["rhythmbox-client", "--play"])

    def set_shuffle(self, shuffle):
        self._run(["rhythmbox-client", "--shuffle" if shuffle else "--no-shuffle"])

    def pause(self):
        self._sleep()
        self._run(["rhythmbox-client", "--pause"])

    def resume(self):
        self._sleep()
        self._run(["rhythmbox-client", "--play"])

    def next(self):
        self._sleep()
        self._run(["rhythmbox-client", "--next"])

    def previous(self):
        self._sleep()
        self._run(["rhythmbox-client", "--previous"])

    def quit(self):
        self._run(["rhythmbox-client", "--quit"])

    def cleanup(self, name=QUEUE_PLAYLIST):
        """Stop playback and remove the managed playlist, leaving no state.

        Used by live tests (and any caller) that want to leave a running
        Rhythmbox exactly as they found it: no playback and no leftover
        ``QUEUE_PLAYLIST`` entry.
        """
        self._run(["rhythmbox-client", "--stop"])
        self._sleep()
        self._delete_playlist(name)

    def refresh(self):
        for name in ("rhythmdb.xml", "playlists.xml"):
            path = os.path.join(self.data_dir, name)
            if os.path.exists(path):
                os.utime(path, None)
