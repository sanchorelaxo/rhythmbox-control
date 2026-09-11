"""Live integration tests — exercise the real Rhythmbox via the transport.

These are the "twin" of tests/test_player.py: the same verbs, but shelled out to
a running Rhythmbox instead of a fake runner.  Every test in this module is
skipped unless Rhythmbox is actually running, so ``pytest tests/`` stays green on
machines without it.  Run them explicitly with::

    pytest tests/test_live_player.py -v

Rhythmbox applies playback commands asynchronously over D-Bus, so status
assertions poll for a short window instead of reading once.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from urllib.parse import unquote, urlparse

import pytest

from rbc.library import load_songs
from rbc.player import Player

pytestmark = pytest.mark.live

RHYTHMDB = os.path.expanduser("~/.local/share/rhythmbox/rhythmdb.xml")


def _rhythmbox_running() -> bool:
    return (
        subprocess.run(
            ["rhythmbox-client", "--check-running"], capture_output=True
        ).returncode
        == 0
    )


def _mpris_prop(name: str) -> str:
    out = subprocess.run(
        [
            "gdbus", "call", "--session",
            "--dest", "org.mpris.MediaPlayer2.rhythmbox",
            "--object-path", "/org/mpris/MediaPlayer2",
            "--method", "org.freedesktop.DBus.Properties.Get",
            "org.mpris.MediaPlayer2.Player", name,
        ],
        capture_output=True,
        text=True,
    )
    return out.stdout


def _status() -> str:
    m = re.search(r"'([^']+)'", _mpris_prop("PlaybackStatus"))
    return m.group(1) if m else ""


def _shuffle() -> bool:
    m = re.search(r"<(true|false)>", _mpris_prop("Shuffle"))
    return m.group(1) == "true" if m else False


def _wait_status(expected: str, timeout: float = 4.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _status() == expected:
            return True
        time.sleep(0.2)
    return False


def _uri_to_path(uri: str) -> str:
    if uri.startswith("file://"):
        return unquote(urlparse(uri).path)
    return uri


@pytest.fixture(scope="module")
def live_songs():
    """A few real, on-disk songs from the live library."""
    songs = [
        s for s in load_songs(RHYTHMDB)
        if s.location and os.path.exists(_uri_to_path(s.location))
    ]
    assert songs, "no playable songs with existing files in the live library"
    return songs


@pytest.fixture(scope="module")
def player():
    p = Player(delay=1.0)
    yield p
    # Leave the running Rhythmbox as we found it: no playback, no "rbc" playlist.
    p.cleanup()


@pytest.fixture(scope="module")
def playing(player, live_songs):
    """Play several real songs so pause/resume/next/previous have room to act."""
    player.play([s.location for s in live_songs[:3]], shuffle=False)
    assert _wait_status("Playing")
    return player


@pytest.fixture(autouse=True)
def require_running():
    if not _rhythmbox_running():
        pytest.skip("Rhythmbox is not running")


def test_live_pause_then_resume(playing):
    playing.pause()
    assert _wait_status("Paused")
    playing.resume()
    assert _wait_status("Playing")


def test_live_next_and_previous(playing):
    playing.next()
    assert _wait_status("Playing")
    playing.previous()
    assert _wait_status("Playing")


def test_live_play_single_song(player, live_songs):
    player.play([live_songs[0].location], shuffle=False)
    assert _wait_status("Playing")


def test_live_play_multiple_songs(player, live_songs):
    uris = [s.location for s in live_songs[:3]]
    player.play(uris, shuffle=False)
    assert _wait_status("Playing")


def test_live_shuffle_toggle(player):
    player.set_shuffle(True)
    assert _shuffle() is True
    player.set_shuffle(False)
    assert _shuffle() is False
