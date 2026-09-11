"""Tests for :mod:`rbc.snowmix` — Snowmix feed-socket detection.

Snowmix crosses the process boundary with POSIX shared-memory sockets: a
GStreamer ``shmsink`` writes into a *feed* socket (``feedN-control-pipe``) and
a ``shmsrc`` reads the *mixer* socket (``mixer1``).  This module detects those
sockets so the visualizer can target an existing Snowmix feed instead of
rendering to an X window.  Detection is pure filesystem work — no GStreamer.
"""
from rbc import snowmix


def _mk(tmp_path, *names):
    for n in names:
        (tmp_path / n).write_text("")
    return str(tmp_path)


def test_list_feed_sockets_finds_feed_sockets(tmp_path):
    d = _mk(tmp_path, "feed1-control-pipe", "feed2-control-pipe", "mixer1")
    assert snowmix.list_feed_sockets(d) == [
        str(tmp_path / "feed1-control-pipe"),
        str(tmp_path / "feed2-control-pipe"),
    ]


def test_list_feed_sockets_excludes_mixer(tmp_path):
    d = _mk(tmp_path, "feed1-control-pipe", "mixer1")
    feeds = snowmix.list_feed_sockets(d)
    assert str(tmp_path / "mixer1") not in feeds


def test_list_feed_sockets_sorted(tmp_path):
    d = _mk(tmp_path, "feed2-control-pipe", "feed1-control-pipe")
    assert snowmix.list_feed_sockets(d)[0] == str(tmp_path / "feed1-control-pipe")


def test_list_feed_sockets_empty_dir(tmp_path):
    assert snowmix.list_feed_sockets(str(tmp_path)) == []


def test_list_feed_sockets_missing_dir():
    assert snowmix.list_feed_sockets("/nonexistent-dir-xyz") == []


def test_find_mixer_socket(tmp_path):
    d = _mk(tmp_path, "mixer1")
    assert snowmix.find_mixer_socket(d) == str(tmp_path / "mixer1")


def test_find_mixer_socket_none(tmp_path):
    assert snowmix.find_mixer_socket(str(tmp_path)) is None


def test_detect_feeds(tmp_path):
    d = _mk(tmp_path, "feed1-control-pipe", "feed2-control-pipe", "mixer1")
    state = snowmix.detect_feeds(d)
    assert len(state.feeds) == 2
    assert state.mixer == str(tmp_path / "mixer1")


def test_detect_feeds_empty(tmp_path):
    state = snowmix.detect_feeds(str(tmp_path))
    assert state.feeds == ()
    assert state.mixer is None
