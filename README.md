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

## Usage

Requires a Rhythmbox instance running on the local session bus.

    python3 -m rbc "play rock"

## Layout

    rbc/        parser, library, matcher, controller, player, cli
    tests/      unit suite (fast, delay=0) + live suite (@pytest.mark.live,
                skipped unless Rhythmbox is running)

## Tests

    pytest tests/ -q                        # unit suite (no Rhythmbox needed)
    pytest tests/test_live_player.py -v     # live suite against a running Rhythmbox

The live suite cleans up after itself: it stops playback and removes the
temporary `rbc` playlist it creates, leaving Rhythmbox as it found it.
