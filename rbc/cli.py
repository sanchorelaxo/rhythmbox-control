"""Command-line entry point: turn a natural-language command into Rhythmbox action.

Usage::

    rbc "play rock"
    rbc "play Feelin' Alright by Joe Cocker"
    rbc "shuffle New Energy album by Four Tet"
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
    message = run_command(resolved, player)

    print(message)
    return 0 if resolved.verb != "none" else 1


if __name__ == "__main__":
    sys.exit(main())
