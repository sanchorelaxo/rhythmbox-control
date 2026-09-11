"""Detect Snowmix feed/mixer sockets for cross-process GStreamer integration.

Snowmix (the live video/audio mixer) does *not* share GStreamer objects across
processes — a ``Gst.Pipeline`` is a plain in-memory C structure with no
serialization.  Instead it crosses the process boundary with POSIX shared-memory
sockets: a GStreamer ``shmsink`` writes into a *feed* socket (``feedN-control-pipe``)
and a ``shmsrc`` reads the *mixer* socket (``mixer1``).

This module detects those sockets so :mod:`rbc.visualizer` can target an
existing Snowmix feed rather than rendering the visualization to an X window.
Detection is pure filesystem work (glob the sockets directory) — no GStreamer
and no Snowmix TCP dependency.
"""
from __future__ import annotations

import glob
import os
from dataclasses import dataclass

DEFAULT_SOCKETS_DIR = os.path.expanduser("~/.snowmix-sockets")


@dataclass(frozen=True)
class SnowmixFeeds:
    """The Snowmix sockets detected on this host."""

    feeds: tuple[str, ...] = ()
    mixer: str | None = None


def list_feed_sockets(sockets_dir: str | None = None) -> list[str]:
    """Absolute paths of every ``feed*`` socket, sorted.  Empty if the directory
    is missing or holds no feed sockets."""
    dir_ = sockets_dir or DEFAULT_SOCKETS_DIR
    if not os.path.isdir(dir_):
        return []
    return sorted(glob.glob(os.path.join(dir_, "feed*")))


def find_mixer_socket(sockets_dir: str | None = None) -> str | None:
    """Absolute path of the first ``mixer*`` socket, or ``None``."""
    dir_ = sockets_dir or DEFAULT_SOCKETS_DIR
    if not os.path.isdir(dir_):
        return None
    mixers = sorted(glob.glob(os.path.join(dir_, "mixer*")))
    return mixers[0] if mixers else None


def detect_feeds(sockets_dir: str | None = None) -> SnowmixFeeds:
    """Snapshot of Snowmix's feed and mixer sockets."""
    return SnowmixFeeds(
        feeds=tuple(list_feed_sockets(sockets_dir)),
        mixer=find_mixer_socket(sockets_dir),
    )
