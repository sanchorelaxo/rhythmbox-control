# Crash triage: GStreamer aborts, Apport cores, patched deb rebuilds

Use when Rhythmbox (or another deb-installed GNOME app) aborts on the user:
`GStreamer-CRITICAL ... GST_IS_ELEMENT` asserts followed by
`Bail out! Rhythmbox:ERROR:../backends/.../file.c:LINE:func: assertion failed`.

## 1. Read the assert as source coordinates, not as a clue

The crash line prints `file.c:LINE:func` from the *exact source the distro
compiled*. Fetch that file at the matching release tag — not master:

    curl -fsSL https://gitlab.gnome.org/GNOME/rhythmbox/-/raw/<tag>/backends/gstreamer/rb-player-gst-multi.c

GNOME tag naming varies per project (rhythmbox: old releases `v3.4.8`, newest
`3.4.9` unprefixed — enumerate via the GitHub mirror API
`/repos/GNOME/rhythmbox/tags?per_page=100`). Check the installed version first
with `apt-cache policy <pkg>` and line up `LINE` with the tarball; the assert
then names the failing code path exactly (no stack needed yet).

For Rhythmbox 3.4.9 specifically: `rb-player-gst-multi.c:1251:impl_play:
assertion failed: (current != NULL)` is a known upstream bug — the
`RB_PLAYER_PLAY_AFTER_EOS` path asserts when the previous stream was already
destroyed. The leading GStreamer-CRITICALs are side-effects of the same
turn, not a missing plugin; do not go hunting for broken gstreamer packages.

## 2. Find whether upstream already fixed it

Get the tag's commit date, then list commits touching the file after it:

    curl -fsSL 'https://api.github.com/repos/GNOME/rhythmbox/commits?path=backends/gstreamer/rb-player-gst-multi.c&since=<tag-date>'

Read each subject; fetch the fix with `https://github.com/<owner>/<repo>/commit/<sha>.patch`.
If the fix postdates the distro version and `apt-cache policy` shows no newer
candidate, the only real fixes are a patched rebuild or waiting on the distro —
testing each candidate fix's diff against the crash line avoids cherry-picking
unrelated commits.

## 3. Extract a backtrace from the Apport crash file (no debuginfo)

`/var/crash/_usr_bin_<app>.<uid>.crash` embeds the core as YAML base64+gzip.
The base64 body lines carry leading whitespace; strip it per line and stop at
the next `Key:` header:

    awk 'NR>ln' crash | sed 's/^[[:space:]]*//' | sed '/^[A-Za-z]*:/,$d' | tr -d '\n' | base64 -d | gunzip > app.core

(`ln` = line number of the `CoreDump:` header.) Then:

    gdb -batch -q -ex 'set pagination off' -ex 'bt 30' /usr/bin/<app> app.core

Stripped `.so` frames print `???  at /usr/lib/.../libfoo.so.10`. Convert to
ELF vaddrs using the **first** ProcMaps mapping of that lib (the `r--p` line
with file offset `00000000`) as load base — not the `r-xp` line (RELRO splits
the mapping; using r-xp start gives wrong offsets). ProcMaps is inside the
.crash file. Symbolize by scanning `readelf -sW` FUNC entries and picking the
symbol whose `[value, value+size)` contains the vaddr; report nearest-lower
exported symbol for static functions and treat `static fn after <export>` as
"inside that translation unit".

The frame chain is what matters, not perfect names: e.g. frames clustered in
one narrow offset range = one `.c` file (shell-player calling impl_play), and
`rb_shell_load_uri` in the chain pins the trigger to OpenUri/play-from-CLI.

## 4. Patched rebuild of the distro deb (the actual fix path)

- Pop!_OS/Ubuntu `system.sources` (deb822) usually already has
  `Types: deb deb-src` — then `apt-get source <pkg>` just works in a scratch
  dir (dpkg-source leaves the tree with series patches already applied, so
  `patch -p1 --dry-run` there reflects true build state).
- Root steps from the agent shell: `sudo -n` fails (no ticket). Use
  `pkexec <cmd>` — polkit prompts on the user's desktop and they authenticate
  there. Never route the password through chat. Tell the user a dialog is open.
- Add each upstream fix as `debian/patches/<topic>.patch` (the GitHub
  commit.patch URL applies as-is with `-p1`), append the filenames *with the
  `.patch` suffix* to `debian/patches/series`, and bump `debian/changelog`
  (`<ver>-3ubuntu3.1`, proper 2-line trailer) — quilt/dh refuses otherwise.
- `pkexec apt-get -y build-dep <pkg>` once, then `dpkg-buildpackage -us -uc -b`.
- Verify after install: restore `use-xfade-backend` to `true`, kill and relaunch
  Rhythmbox, drive `--play-uri`, poll MPRIS `PlaybackStatus`, and confirm the
  process stays alive plus `grep -c CRITICAL` on a `GST_DEBUG=3` stderr log.

## 5. Agent-shell quirks seen in this flow

- `rhythmbox` launched with `&` in a foreground terminal call gets killed
  (exit -1); use `terminal(background=true)`. If the `notify` boolean is
  rejected with a validation error, launch without it — polling once makes the
  runtime auto-attach completion notification.
- Reproducing with a fresh launch may show `PlaybackStatus Paused` and empty
  `--print-playing` while the pipeline is fine; library-wide startup probing
  of empty/corrupt files floods the log with typefind/flac WARN lines that are
  unrelated to the crash — filter them out before reading logs.
