# rhythmbox-control

Natural-language control of a running Rhythmbox via `rhythmbox-client` and
MPRIS D-Bus. This is a Hermes Agent skill (see `SKILL.md`) wrapped around a
standalone Python package (`rbc`).

## Commands

    play rock                          # any genre containing "rock"
    play four tet                      # closest genre/artist/album/song match
    play something by kate bush        # by artist
    play chill playlist                # by playlist
    shuffle greatest hits              # closest playlist/album match
    pause / resume / next / previous   # transport
    stop Rhythmbox                     # quit
    refresh Rhythmbox database         # nudge file monitors to pick up new playlists
    visualize goom                     # build goom GStreamer tee; prints Python-Console snippet
    stop visualization                 # remove the tee (prints remove snippet)
    detect snowmix feeds               # list Snowmix feed/mixer sockets
    rbc --sink shmsink --feed-socket <path> visualize   # feed viz into a Snowmix feed

## Usage

Requires a Rhythmbox instance running on the local session bus.

    python3 -m rbc "play rock"

## Layout

    rbc/        parser, library, matcher, controller, player, visualizer, cli
    tests/      unit suite (fast, delay=0) + live suite (@pytest.mark.live,
                skipped unless Rhythmbox is running)

## Tests

    pytest tests/ -q                        # unit suite (no Rhythmbox needed)
    pytest tests/test_live_player.py -v     # live suite against a running Rhythmbox

The live suite cleans up after itself: it stops playback and removes the
temporary `rbc` playlist it creates, leaving Rhythmbox as it found it.

## Visualization

`visualize` / `stop visualization` build (or tear down) a GStreamer tee element
— the writing guide's "Doing Cool Things" feature. Because `add_tee` lives on
the in-process `shell.get_player().props.player`, the CLI validates the bin with
real GStreamer and prints the snippet to paste into Rhythmbox's Python Console
(Tools > Python Console). `visualize <factory>` uses any audio-to-video element
(e.g. `goom`); the default is `goom`.

## Snowmix integration

Snowmix cannot share GStreamer objects across processes, so Rhythmbox feeds it
through Snowmix's *feed sockets* instead of reusing a Snowmix pipeline:

    python3 -m rbc "detect snowmix feeds"
    python3 -m rbc --sink shmsink --feed-socket ~/.snowmix-sockets/feed1-control-pipe visualize

`--sink shmsink` routes the visualization
(`goom -> videoconvert -> videoscale -> capsfilter -> shmsink`) into the given
`--feed-socket`; `--width`/`--height` (default 1280x720) set the BGRA geometry
that must match Snowmix's `system geometry`. `detect snowmix feeds` lists the
live `feedN-control-pipe` / `mixer` sockets under `~/.snowmix-sockets` (override
with `--sockets-dir`).
