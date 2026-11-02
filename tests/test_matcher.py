"""Tests for rbc.matcher — fuzzy resolution of queries to songs/playlists."""
import os
import re
from urllib.parse import unquote

import pytest

from rbc.library import load_playlists, load_songs
from rbc.matcher import (
    Match,
    match_album,
    match_album_by_artist,
    match_artist,
    match_closest,
    match_genre,
    match_playlist,
    match_shuffle,
    match_song,
    match_song_by_artist,
)

from conftest import FIXTURES

DB = os.path.join(FIXTURES, "rhythmdb_sample.xml")
PL = os.path.join(FIXTURES, "playlists_sample.xml")


@pytest.fixture(scope="module")
def songs():
    return load_songs(DB)


@pytest.fixture(scope="module")
def playlists(songs):
    return load_playlists(PL, songs)


# --- genre -------------------------------------------------------------------

def test_match_genre_rock_contains(songs):
    m = match_genre("rock", songs)
    assert m.kind == "genre"
    # "rock" is a substring of Alternative-Rock, Progressive Rock, and "rock".
    assert len(m.locations) == 3


def test_match_genre_exact_case_insensitive(songs):
    m = match_genre("PROGRESSIVE ROCK", songs)
    assert len(m.locations) == 1
    assert "Bravest%20Face" in m.locations[0]


# --- artist / album / song ---------------------------------------------------

def test_match_artist(songs):
    m = match_artist("four tet", songs)
    assert m.kind == "artist"
    assert m.name == "Four Tet"
    assert len(m.locations) == 3


def test_match_album(songs):
    m = match_album("new energy", songs)
    assert m.kind == "album"
    assert m.name == "New Energy"
    assert len(m.locations) == 2


# --- album sets are returned in album order ----------------------------------
#
# rhythmdb.xml stores entries in insertion order, so the location tuple comes
# out scrambled unless the matcher sorts it. Playback follows the tuple order,
# so an unsorted album plays in the wrong sequence.

ORDER_DB = os.path.join(FIXTURES, "rhythmdb_album_order.xml")


@pytest.fixture(scope="module")
def order_songs():
    return load_songs(ORDER_DB)


def _titles(match):
    """Track titles recovered from the URI-encoded file names."""
    names = []
    for loc in match.locations:
        name = unquote(loc.rsplit("/", 1)[-1])
        name = re.sub(r"^(?:\d+-)?\d+[ .]*", "", name)
        names.append(name.removesuffix(".flac"))
    return names


def test_match_album_orders_by_track_number(order_songs):
    m = match_album("a study of losses", order_songs)
    assert m.kind == "album"
    assert _titles(m)[:3] == [
        "Disappearances and Losses",
        "Forest Encyclopedia",
        "Mare Crisium",
    ]


def test_match_album_orders_disc_then_track(order_songs):
    m = match_album("twin halves", order_songs)
    assert _titles(m) == [
        "First Disc Opener",
        "First Disc Closer",
        "Second Disc Opener",
    ]


def test_match_album_untagged_falls_back_to_filename(order_songs):
    m = match_album("no tags", order_songs)
    assert _titles(m) == ["First Untagged", "Second Untagged"]


def test_match_album_reports_track_order_count_unaffected(order_songs):
    m = match_album("a study of losses", order_songs)
    assert len(m.locations) == 5


def test_match_song(songs):
    m = match_song("baby", songs)
    assert m.kind == "song"
    assert len(m.locations) == 1


# --- closest (genre priority, then fuzzy) ------------------------------------

def test_match_closest_prefers_genre(songs):
    m = match_closest("rock", songs)
    assert m.kind == "genre"
    assert len(m.locations) == 3


def test_match_closest_artist(songs):
    m = match_closest("four tet", songs)
    assert m.kind == "artist"
    assert m.name == "Four Tet"
    assert len(m.locations) == 3


def test_match_closest_album(songs):
    m = match_closest("new energy", songs)
    assert m.kind == "album"
    assert len(m.locations) == 2


def test_match_closest_song(songs):
    m = match_closest("baby", songs)
    assert m.kind == "song"
    assert len(m.locations) == 1


def test_match_closest_fuzzy_misspelling(songs):
    m = match_closest("for tet", songs)
    assert m.kind == "artist"
    assert m.name == "Four Tet"


def test_match_closest_no_match(songs):
    m = match_closest("zzzzzz", songs)
    assert m.kind == "none"
    assert m.locations == ()


# --- playlist ----------------------------------------------------------------

def test_match_playlist(songs, playlists):
    m = match_playlist("rock classics", playlists)
    assert m.kind == "playlist"
    assert m.name == "Rock Classics"
    assert len(m.locations) == 2


def test_match_playlist_fuzzy(songs, playlists):
    m = match_playlist("four tet", playlists)
    assert m.name == "Four Tet"
    assert len(m.locations) == 3


# --- shuffle (closest among albums + playlists) ------------------------------

def test_match_shuffle_playlist(songs, playlists):
    m = match_shuffle("rock classics", songs, playlists)
    assert m.kind == "playlist"
    assert len(m.locations) == 2


def test_match_shuffle_album(songs, playlists):
    m = match_shuffle("new energy", songs, playlists)
    assert m.kind == "album"
    assert len(m.locations) == 2


# --- explicit "X by Y" -------------------------------------------------------

def test_match_song_by_artist(songs):
    m = match_song_by_artist("baby", "four tet", songs)
    assert m.kind == "song"
    assert len(m.locations) == 1


def test_match_song_by_artist_wrong_artist(songs):
    m = match_song_by_artist("baby", "rush", songs)
    assert m.kind == "none"


def test_match_album_by_artist(songs):
    m = match_album_by_artist("new energy", "four tet", songs)
    assert m.kind == "album"
    assert len(m.locations) == 2


def test_match_album_by_artist_wrong_artist(songs):
    m = match_album_by_artist("new energy", "rush", songs)
    assert m.kind == "none"


def test_match_is_dataclass():
    assert Match("genre", "rock", ("a", "b")) == Match("genre", "rock", ("a", "b"))
