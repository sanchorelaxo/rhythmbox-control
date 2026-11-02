"""Tests for rbc.library — parsing rhythmdb.xml and playlists.xml."""
import os

import pytest

from rbc.library import Song, load_playlists, load_songs

from conftest import FIXTURES

DB = os.path.join(FIXTURES, "rhythmdb_sample.xml")
PL = os.path.join(FIXTURES, "playlists_sample.xml")


@pytest.fixture(scope="module")
def songs():
    return load_songs(DB)


def test_load_songs_only_song_type(songs):
    # iradio and ignore entries are dropped; 7 song entries remain.
    assert len(songs) == 7
    assert all(s.type == "song" for s in songs)


def test_song_fields_parsed(songs):
    face = next(s for s in songs if s.title == "Bravest Face")
    assert face.artist == "Rush"
    assert face.album == "Snakes & Arrows"  # &amp; entity is decoded
    assert face.genre == "Progressive Rock"
    assert face.rating == 0.0  # no <rating> tag -> default
    assert face.first_seen == 1744666377
    assert face.last_seen == 1788897411
    assert face.location.endswith("Bravest%20Face.mp3")


def test_song_rating_parsed(songs):
    baby = next(s for s in songs if s.title == "Baby")
    assert baby.rating == 5.0
    assert baby.artist == "Four Tet"
    assert baby.album == "Sixteen Oceans"


# --- track / disc numbering --------------------------------------------------

def test_song_track_number_parsed():
    songs = load_songs(os.path.join(FIXTURES, "rhythmdb_album_order.xml"))
    ghost = next(s for s in songs if s.title == "Ghost Train")
    assert ghost.track_number == 13


def test_song_disc_number_parsed():
    songs = load_songs(os.path.join(FIXTURES, "rhythmdb_album_order.xml"))
    opener = next(s for s in songs if s.title == "Second Disc Opener")
    assert opener.disc_number == 2
    assert opener.track_number == 1


def test_song_missing_track_number_defaults_to_zero():
    songs = load_songs(os.path.join(FIXTURES, "rhythmdb_album_order.xml"))
    untagged = next(s for s in songs if s.title == "First Untagged")
    assert untagged.track_number == 0
    assert untagged.disc_number == 0


def test_song_track_number_default_in_sample_fixture(songs):
    # The sample fixture has no track-number tags at all.
    assert all(s.track_number == 0 for s in songs)


def test_load_playlists_static_locations(songs):
    pls = {p.name: p for p in load_playlists(PL, songs)}
    rock = pls["Rock Classics"]
    assert len(rock.locations) == 2
    assert any("Atlanta" in loc for loc in rock.locations)
    assert any("Bravest%20Face" in loc for loc in rock.locations)


def test_load_playlists_automatic_artist(songs):
    pls = {p.name: p for p in load_playlists(PL, songs)}
    assert len(pls["Four Tet"].locations) == 3
    assert len(pls["Radiohead"].locations) == 1


def test_load_playlists_automatic_rating(songs):
    pls = {p.name: p for p in load_playlists(PL, songs)}
    # rating > 4.0 -> the four 5-star songs; unrated songs default to 0.0.
    assert len(pls["My Top Rated"].locations) == 4


def test_load_playlists_recently_added_recent(songs):
    # 7 days after Atlanta's first-seen -> only Atlanta is within 604800s.
    now = 1788033544 + 604800
    pls = {p.name: p for p in load_playlists(PL, songs, now=now)}
    assert pls["Recently Added"].locations == (
        "file:///home/rjodouin/Music/Stone%20Temple%20Pilots/No.%204/Atlanta.mp3",
    )


def test_load_playlists_recently_added_none(songs):
    now = 1788033544 + 604800 + 1
    pls = {p.name: p for p in load_playlists(PL, songs, now=now)}
    assert pls["Recently Added"].locations == ()


def test_queue_playlist_has_no_locations(songs):
    pls = {p.name: p for p in load_playlists(PL, songs)}
    assert pls["Play Queue"].locations == ()


def test_song_equality():
    a = Song(title="X", artist="A", album="B", genre="G", location="file:///x")
    b = Song(title="X", artist="A", album="B", genre="G", location="file:///x")
    assert a == b
