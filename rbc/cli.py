"""Command-line entry point: turn a natural-language command into Rhythmbox action.

Usage::

    rbc "play rock"
    rbc "play Feelin' Alright by Joe Cocker"
    rbc "shuffle New Energy album by Four Tet"
    rbc "nth tracks Björk"
    rbc pause

The library is re-read from ``rhythmdb.xml`` / ``playlists.xml`` on every run, so
recently added music or playlists are picked up automatically.
"""
from __future__ import annotations

import argparse
import os
import sys

from .controller import Controller, run_command
from .library import load_playlists, load_songs
from .parser import parse
from .player import Player

RHYTHMDB = os.path.expanduser("~/.local/share/rhythmbox/rhythmdb.xml")
PLAYLISTS = os.path.expanduser("~/.local/share/rhythmbox/playlists.xml")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rbc", description="Control Rhythmbox from natural-language commands."
    )
    p.add_argument("--rhythmdb", default=RHYTHMDB, help="Path to rhythmdb.xml")
    p.add_argument("--playlists", default=PLAYLISTS, help="Path to playlists.xml")
    p.add_argument(
        "--sink",
        default="ximagesink",
        choices=("ximagesink", "shmsink"),
        help="Visualization sink: ximagesink (default) or shmsink (Snowmix feed)",
    )
    p.add_argument(
        "--feed-socket",
        help="Snowmix feed socket path (required with --sink shmsink)",
    )
    p.add_argument("--width", type=int, default=1280, help="Snowmix feed width (BGRA)")
    p.add_argument("--height", type=int, default=720, help="Snowmix feed height (BGRA)")
    p.add_argument(
        "--sockets-dir",
        default=None,
        help="Snowmix sockets directory (default ~/.snowmix-sockets)",
    )
    p.add_argument("command", nargs="+", help="The natural-language command")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    command = " ".join(args.command)

    songs = load_songs(args.rhythmdb)
    playlists = load_playlists(args.playlists, songs)
    player = Player(data_dir=os.path.dirname(args.rhythmdb), delay=1.0)

    controller = Controller(songs, playlists)
    intent = parse(command)
    resolved = controller.resolve(intent)

    # Visualization ("Doing Cool Things(tm)") is out-of-process: build the
    # GStreamer bin and emit the Python-Console snippet rather than touching
    # the transport.  GStreamer is imported lazily so basic transport commands
    # never pay for (or require) the GStreamer bindings.
    if resolved.verb == "visualize":
        return _print_visualization(
            intent, args.sink, args.feed_socket, args.width, args.height
        )
    if resolved.verb == "remove_tee":
        return _print_remove_tee()
    if resolved.verb == "snowmix_feeds":
        return _print_snowmix_feeds(args.sockets_dir)

    message = run_command(resolved, player)

    print(message)
    for warning in resolved.warnings:
        print(f"  skipped: {warning}")
    return 0 if resolved.verb != "none" else 1


def _print_visualization(intent, sink="ximagesink", feed_socket=None, width=1280, height=720) -> int:
    from .visualizer import (
        DEFAULT_VIZ,
        attach_snippet,
        build_chain_bin,
        build_snowmix_bin,
        snowmix_attach_snippet,
        visualization_chain,
    )

    # Snowmix sink: feed the visualization into an existing Snowmix feed socket
    # via shmsink (audio -> goom -> ... -> BGRA -> shmsink).
    if sink == "shmsink":
        if not feed_socket:
            print("Error: --feed-socket is required with --sink shmsink")
            return 1
        viz = intent.query or None
        try:
            build_snowmix_bin(feed_socket, width, height, viz=viz)
        except ValueError as exc:
            print(f"Error: {exc}")
            return 1
        print(
            f"Snowmix visualization ready — paste into Rhythmbox's Python Console "
            f"(Tools > Python Console) to feed the visualization into {feed_socket}:"
        )
        print()
        print(snowmix_attach_snippet(feed_socket, width, height, viz=viz), end="")
        return 0

    name = intent.query or DEFAULT_VIZ
    chain = visualization_chain(intent.query or None)
    try:
        build_chain_bin(chain)  # validate every factory exists before emitting
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    print(
        f"Visualization '{name}' ready — paste into Rhythmbox's Python Console "
        "(Tools > Python Console):"
    )
    print()
    print(attach_snippet(chain), end="")
    return 0


def _print_remove_tee() -> int:
    from .visualizer import remove_snippet

    print(
        "Removing the visualization tee — paste into Rhythmbox's Python Console "
        "(Tools > Python Console):"
    )
    print()
    print(remove_snippet(), end="")
    return 0


def _print_snowmix_feeds(sockets_dir=None) -> int:
    from .snowmix import detect_feeds

    state = detect_feeds(sockets_dir)
    if not state.feeds:
        print("No Snowmix feed sockets found — is Snowmix running?")
        return 1
    print("Snowmix feed sockets:")
    for feed in state.feeds:
        print(f"  {feed}")
    if state.mixer:
        print(f"  mixer output: {state.mixer}")
    print()
    print("Feed one into Snowmix with:  rbc --sink shmsink --feed-socket <path> visualize")
    return 0


if __name__ == "__main__":
    sys.exit(main())
