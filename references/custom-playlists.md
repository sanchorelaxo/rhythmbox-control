# Building focused playlists (nth track, interleave, per-position sets)

Use when the user asks for a set that does not exist as an album/artist match:
"the nth track of every album", "openers", "closers", "track 3 of each album
shuffled", or a manually ordered list of specific songs.

## 1. Canonical data: fetch it, do not infer it

Local `rhythmdb.xml` describes *files*, not *releases*. It carries reissues,
bonus discs, deluxe editions, duplicate rips and inconsistent titles for the
same album. When the request names albums ("all full-length studio albums"),
the release definition must come from outside:

- Album page: `https://en.wikipedia.org/wiki/<Album>`
- Discography page for the album set: `https://en.wikipedia.org/wiki/<Artist>_discography`

Prefer the raw wikitext — the rendered article is long, and `web_extract`'s
default char budget returns only head and tail, so the track listing (in the
middle) disappears:

    https://en.wikipedia.org/w/index.php?title=<Slug>&action=raw&ctype=text/x-wiki

Parse either form:

    {{Track listing
    | title1 = Planet Telex
    | length1 = 4:19
    ...                                          -> re.findall(r"title\d+\s*=\s*(.+)", chunk)

    ;Side one
    # "Airbag" – 4:44                       -> numbered list; take lines matching ^#\s+"(.+?)"

Keep only the original studio album: drop bonus tracks, B-sides, deluxe and
"Collector's Edition" discs. Write the list down in the script as data; that is
the source of truth for positions.

## 2. Map canonical positions to local files

```python
def album_candidates(songs, album):
    base = norm(album)                     # lowercase, ASCII, non-alnum -> space
    return [s for s in songs
            if s.artist.strip().lower() == artist.lower()
            and s.disc_number in (0, 1)    # disc 2+ is bonus material
            and (norm(s.album) == base
                 or norm(s.album).startswith(base + " mp3"))]  # duplicate editions
```

Then, per canonical position:

1. `track_number == position` (prefer the canonical album name over an
   `(mp3)`/`(flac)` variant).
2. Otherwise normalized title match (exact, then substring both ways). This
   catches an edition missing track numbers and the usual title drift:
   `Weird Fishes - Arpeggi` vs `Weird Fishes / Arpeggi`, `Morning Mr. Magpie`
   vs `Morning Mr Magpie`, `2 + 2 = 5 (The Lukewarm.)` vs `2 + 2 = 5`.
3. Anything still unmatched is a hard error — print the album and position and
   stop. Never silently skip: a missing track shifts every later n.

## 3. Order the set

Interleave by position, albums chronological inside each pass:

```python
for n in range(1, max_n + 1):
    for album in albums:
        if n <= len(album.tracks):
            ordered.append(album.tracks[n - 1])
```

`Player.play()` follows the tuple order exactly, so this list is the playback
order and the persisted `rbc` playlist. Do not re-sort afterwards.

## 4. Verify

Count is not proof. Dump the persisted playlist and check the boundaries the
user named:

    /usr/bin/python3 - <<'EOF'
    import os, xml.etree.ElementTree as ET
    from urllib.parse import unquote
    root = ET.parse(os.path.expanduser('~/.local/share/rhythmbox/playlists.xml')).getroot()
    pl = [p for p in root.findall('playlist') if p.get('name') == 'rbc'][0]
    locs = [unquote(e.text) for e in pl.findall('location')]
    print(len(locs)); [print(i, l.rsplit('/', 1)[-1]) for i, l in enumerate(locs[:8], 1)]
    EOF

Then confirm `PlaybackStatus` is `Playing` and `Shuffle` is `false`.

## Skeleton

```python
import os, re, sys, unicodedata
sys.path.insert(0, os.path.expanduser("~/Documents/git/rhythmbox-control"))
from rbc.library import load_songs
from rbc.player import Player

ALBUMS = [("The Bends", ["Planet Telex", "The Bends", ...]), ...]  # canonical

def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())

songs = load_songs(os.path.expanduser("~/.local/share/rhythmbox/rhythmdb.xml"))
ordered = [pick(songs, album, i, title) for album, titles in ALBUMS
           for i, title in enumerate(titles, 1)]           # then interleave
if not all(ordered): sys.exit("missing tracks")
Player(data_dir=os.path.expanduser("~/.local/share/rhythmbox"), delay=1.0).play(
    [s.location for s in ordered], shuffle=False)
```

Confirm the order with the user-facing example first (dry run without
`--play`), then re-run with playback. A dry-run print of all N entries is the
cheapest way to catch an edition mismatch before it overwrites the `rbc`
playlist.
