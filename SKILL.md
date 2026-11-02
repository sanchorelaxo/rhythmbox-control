---
name: rhythmbox-control
description: "Use when controlling music playback in Rhythmbox."
version: "1.1.0"
category: "media"
author: "sanchorelaxo"
license: "MIT"
metadata:
  hermes:
    tags: [rhythmbox, music, mpris, dbus, playback]
    related_skills: [ffmpeg]
---

# Rhythmbox control

## When to Use

Use when the user asks to play, queue, shuffle, pause, resume, skip, or inspect
what is playing in Rhythmbox — whether they name an album, artist, genre,
playlist, or song, or just say "play some music". Also use for visualization
(`goom`) and Snowmix feed work that rides on Rhythmbox's GStreamer pipeline.
If Rhythmbox is not running, start it first (see *Starting Rhythmbox*).

Drive a running Rhythmbox (music player) programmatically. Two remote
interfaces: the `rhythmbox-client` CLI (a thin wrapper over the
`org.gnome.Rhythmbox3` D-Bus service) and the MPRIS object
`org.mpris.MediaPlayer2.rhythmbox` at `/org/mpris/MediaPlayer2`. Use
`rhythmbox-client` for transport verbs and MPRIS + the `PlaylistManager`
D-Bus service for building a navigable play set. A third capability, GStreamer
tee elements ("Doing Cool Things(tm)"), is in-process only and is handled by
emitting a Python-Console snippet (see below).

## Install layout (this machine)

- Source repo + `rbc` package: `~/Documents/git/rhythmbox-control/` (git remote
  `sanchorelaxo/rhythmbox-control`). This skill dir holds only `SKILL.md`; the
  code stays in the repo so `git pull` updates it.
- Launcher on PATH: `~/.local/bin/rbc` → sets `PYTHONPATH` and runs
  `/usr/bin/python3 -m rbc`. Use `rbc "<command>"` from any directory; override
  the repo with `RBC_REPO=/path`.
- Tests: `cd ~/Documents/git/rhythmbox-control && /usr/bin/python3 -m pytest tests/ -q`
  (121 tests; the live half needs Rhythmbox running and leaves it stopped with
  its temp playlist removed).

## Starting Rhythmbox (headless-friendly)

`rhythmbox-client --check-running` exits 0 when a player is available, 2 when
not. On this COSMIC/Wayland box the session variables are NOT inherited by tool
shells, so launch with them explicitly (background):

    env DISPLAY=:1 WAYLAND_DISPLAY=wayland-1 XDG_RUNTIME_DIR=/run/user/1000 \
      GDK_BACKEND=wayland,x11 rhythmbox

Then poll `--check-running` (~8-10s to come up) before issuing commands.
`DISPLAY=:0` is dead here; `:1` is the live XWayland display.

## Commands (rbc)

    rbc "play Beirut Artifacts"     # album / artist / genre / playlist / song
    rbc "play something by kate bush"
    rbc "shuffle greatest hits"
    rbc "pause" / "resume" / "next" / "previous" / "stop"
    rbc "refresh"                   # nudge the file monitors
    rbc "visualize goom"            # prints a Python-Console snippet

A successful `play` prints e.g. `Playing 26 songs from album 'Artifacts'`
and builds a static playlist named `rbc`, which is what makes `previous` work.

Album / artist / genre sets are returned in **album order** — disc number then
track number from `rhythmdb.xml`, with untagged tracks (track-number 0) sorting
last on their disc by file name. This matters because `rhythmdb.xml` stores
entries in *import* order, not track order, so an unsorted set plays scrambled.
The ordering lives in `rbc/library.py` (`album_order_key`, `in_album_order`,
`in_library_album_order`) and is applied by the matchers; any new code path that
builds a multi-song set must sort before handing locations to
`Player.play()`, because playback follows tuple order exactly.

## Transport (raw CLI)

    rhythmbox-client --pause       # pause if playing
    rhythmbox-client --play        # resume if paused (idempotent) or start
    rhythmbox-client --next        # next song
    rhythmbox-client --previous    # previous song
    rhythmbox-client --stop        # stop playback
    rhythmbox-client --quit        # quit Rhythmbox (the whole app)
    rhythmbox-client --shuffle     # shuffle playback order
    rhythmbox-client --no-shuffle  # linear playback order

Do NOT use `--play-pause` to resume: it toggles, and because `--pause` is
applied asynchronously, a `--play-pause` issued right after it can no-op (see
pitfalls). `--play` is "resume if paused" and is the correct idempotent resume.

## Play a single song

    rhythmbox-client --play-uri "file:///home/user/Music/Artist%20Name/song.mp3"

`--play-uri` imports the URI into the library if missing and plays it
immediately. This is the reliable one-off playback path.

## Play a navigable set (genre / artist / album / playlist resolution)

The play queue is FIFO: `--enqueue` + `--play` plays the set, and `next`
advances, but `previous` reports "No previous song" — it is NOT navigable
backward. To play a set the user can step through in both directions, build a
dedicated static playlist and activate it as the playing source:

    # PlaylistManager D-Bus service: org.gnome.Rhythmbox3 @
    #   /org/gnome/Rhythmbox3/PlaylistManager, iface org.gnome.Rhythmbox3.PlaylistManager
    gdbus call ... .DeletePlaylist "rbc"          # drop any prior managed playlist
    gdbus call ... .CreatePlaylist "rbc"
    gdbus call ... .AddToPlaylist "rbc" "file:///a.mp3"   # one call per song

    # MPRIS: org.mpris.MediaPlayer2.rhythmbox @ /org/mpris/MediaPlayer2,
    #   iface org.mpris.MediaPlayer2.Playlists
    gdbus call ... .GetPlaylists 0 100 Alphabetical false   # -> a(oss); parse for name "rbc"
    gdbus call ... .ActivatePlaylist "<object-path>"         # auto-starts playing track 0

    rhythmbox-client --play

`GetPlaylists` returns an array of `(object-path, name, icon)` tuples; resolve
the "rbc" entry's object path by name (paths change across restarts, so always
re-resolve). `ActivatePlaylist` starts playback at track 0 automatically; the
trailing `--play` is a harmless "ensure playing". Set shuffle via
`--shuffle`/`--no-shuffle` *before* activating so the play order is chosen up
front.

## Refresh the database

Rhythmbox auto-monitors `~/.local/share/rhythmbox/` (rhythmdb.xml and
playlists.xml) and picks up new entries itself; `os.utime` (touch) both files to
nudge a running instance. Song locations live in `rhythmdb.xml`; playlists in
`playlists.xml`.

## Query state

    rhythmbox-client --print-playing    # "Artist - Title"
    gdbus call --session --dest org.mpris.MediaPlayer2.rhythmbox \
      --object-path /org/mpris/MediaPlayer2 \
      --method org.freedesktop.DBus.Properties.Get \
      org.mpris.MediaPlayer2.Player PlaybackStatus

returns `<('Playing'|'Paused'|'Stopped'|...)>`; the same call with `Shuffle`
returns `<true|false>`. `rhythmbox-client --check-running` reports whether a
player is available.

## Doing Cool Things(tm): GStreamer tee elements

The plugin writing guide's "Doing Cool Things" section adds elements to the
GStreamer playback pipeline via `add_tee` / `remove_tee` on
`shell.get_player().props.player` — its "poor man's visualisation" example
builds a `goom` bin. That player object only exists *inside* Rhythmbox, so the
skill cannot automate it over D-Bus; instead it builds and validates the
GStreamer bin out-of-process and prints the snippet to paste into Rhythmbox's
Python Console (Tools > Python Console):

    rbc "visualize goom"        # goom -> videoconvert -> ximagesink tee
    rbc "visualize"             # same (goom is the default)
    rbc "stop visualization"    # remove the tee

The emitted snippet references `shell` and leaves the bin in `rbc_vis_bin`
(the Console's REPL keeps that name, so the remove snippet can find it). A
named visualization must be a GStreamer element factory that produces video
from audio (e.g. `goom`); an unknown factory fails with a non-zero exit rather
than emitting a broken snippet. The guide's `ffmpegcolorspace` element is a
GStreamer 0.10 name — the 1.0 equivalent is `videoconvert`.

## Snowmix integration (shmsink feed)

Snowmix (the live video mixer) does NOT share GStreamer objects across
processes: a `Gst.Pipeline` is an in-memory C structure with no D-Bus or
serialization handle, so Rhythmbox cannot reuse a pipeline built in the
`snowmix-fastmcp` project. The integration point is instead Snowmix's *feed
sockets*: Rhythmbox's in-process tee writes video into one of
`~/.snowmix-sockets/feedN-control-pipe` via `shmsink`, and Snowmix mixes it as a
live feed. Rhythmbox's audio is visualised into video first (`goom`), because
Snowmix's audio path runs over its TCP control connection, not shm.

    rbc "detect snowmix feeds"           # list feed/mixer sockets (Snowmix must be running)
    rbc --sink shmsink --feed-socket ~/.snowmix-sockets/feed1-control-pipe visualize
    rbc --sink shmsink --feed-socket <path> --width 1280 --height 720 visualize

Chain: `goom -> videoconvert -> videoscale -> capsfilter -> shmsink`. The
`capsfilter` carries Snowmix's BGRA geometry
(`video/x-raw,format=BGRA,width=W,height=H`) and `videoscale` scales goom's
output to match; `shm-size` is `W*H*4*26` bytes (26 BGRA frames). The geometry
must match Snowmix's INI `system geometry`; `wait-for-connection=0` lets the tee
attach before Snowmix opens the socket, and `sync=true` lets Snowmix pace the
feed.

## Pitfalls

- Commands are applied asynchronously over D-Bus and race when issued
  back-to-back. Sleep ~1.0s between sequenced operations and poll MPRIS
  `PlaybackStatus` with a timeout rather than reading once. The pause→resume
  race has a hard threshold: `--play` (or `--play-pause`) issued less than
  ~1.0s after `--pause` is silently lost and the player stays Paused; 0.5s is
  not enough, 1.0s+ is reliable.

- `--play` resumes a paused player but does NOT switch to a different source
  when something else is already playing. To switch sets, activate the target
  playlist source (see above) first.

- `--play-source` / the `activate-source` GAction only resolve DEVICE sources:
  `RBSourceClass.uri_is_source` is implemented in `rb-device-source.c` only, so
  playlist and queue sources never match by URI. Activate a playlist via MPRIS
  `ActivatePlaylist` (object path), not `--play-source`.

- `previous` has a ~3-second threshold: within ~3s of a track starting it goes
  to the actual previous track; after ~3s it restarts the current track (both
  keep `PlaybackStatus` at "Playing"). Assert on status, not on which track.

- `pause` / `resume` / `next` / `previous` are no-ops (D-Bus errors "Nothing to
  play", "No next song", "No previous song") until at least one track is loaded,
  and navigation needs a multi-song source. Load songs before asserting.

- Locations in `rhythmdb.xml` are `file://` URIs, not filesystem paths, so
  `os.path.exists()` on them is always False. Decode first:
  `unquote(urlparse(uri).path)`.

- Running the live test suite while the user is listening stops playback and
  deletes the `rbc` playlist. Re-issue the `rbc "play ..."` command afterwards.

- `rhythmdb.xml` entry order is import order, NOT album order, and `Song` has no
  track position unless you parse it: `track-number` / `disc-number` must be
  read explicitly (they are empty for untagged files, so `int("")` would raise —
  cast via a `0` default). Never build a play set from raw `load_songs` output.

## Testing this class of work

Pair fast unit tests (inject a fake runner and assert the exact argv sequences)
with live "twin" tests that hit a running Rhythmbox:

- Ground fixtures in REAL library data (the actual artists/albums/songs in
  `rhythmdb.xml`), never invented placeholder artists — a matcher test on an
  artist absent from the library is meaningless.
- Give the live player an injectable per-operation delay (0 in unit tests so they
  stay fast; ~1.0s in live tests and the CLI) and poll status with a timeout
  rather than asserting a single read.
- Gate live tests with `rhythmbox-client --check-running` and skip when no
  player is available, so the suite stays green on machines without Rhythmbox.
- The CLI *emits* Python (the Python-Console snippet) rather than executing it,
  so validate emitted code as output: `compile()` each snippet in a test
  (`attach_snippet`, `snowmix_attach_snippet`, `remove_snippet`). A stray
  parenthesis only surfaces at paste time otherwise. When an f-string builds a
  call, hoist the argument list into a variable (`args = ", ".join(...)` then
  `f"{var}.add({args})"`) instead of nesting the join inside the braces — a
  doubled `))` is easy to introduce there and only `compile()` catches it.
