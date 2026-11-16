"""Tests for the nth-track interleave across an artist's studio albums."""
import pytest

from rbc.catalog import Album
from rbc.interleave import build
from rbc.library import Song


def song(title, album, track, disc=1, artist="Test Artist", location=None):
    return Song(
        title=title,
        artist=artist,
        album=album,
        genre="",
        location=location or f"file:///{album}/{track:02d}.mp3",
        track_number=track,
        disc_number=disc,
    )


CATALOG = {
    "Test Artist": (
        Album("First", ("One", "Two")),
        Album("Second", ("Three", "Four", "Five")),
    )
}


def titles(mix):
    return [s.title for _, _, s in mix.entries]


def test_interleaves_by_track_position_not_by_album():
    songs = [
        song("One", "First", 1),
        song("Two", "First", 2),
        song("Three", "Second", 1),
        song("Four", "Second", 2),
        song("Five", "Second", 3),
    ]
    mix = build(songs, "Test Artist", CATALOG)
    assert titles(mix) == ["One", "Three", "Two", "Four", "Five"]


def test_entries_keep_album_and_position_labels():
    songs = [song("One", "First", 1), song("Three", "Second", 1)]
    mix = build(songs, "Test Artist", CATALOG)
    assert [(a, p) for a, p, _ in mix.entries] == [("First", 1), ("Second", 1)]


def test_disc_two_and_unnumbered_tracks_are_ignored():
    songs = [
        song("One", "First", 1),
        song("Two", "First", 2),
        song("One (bonus)", "First", 1, disc=2),
        song("Two (bonus)", "First", 2, disc=2),
    ]
    mix = build(songs, "Test Artist", CATALOG)
    assert titles(mix)[:2] == ["One", "Two"]
    assert len(mix.entries) == 2


def test_library_order_does_not_matter():
    shuffled = [
        song("Four", "Second", 2),
        song("Two", "First", 2),
        song("Five", "Second", 3),
        song("One", "First", 1),
        song("Three", "Second", 1),
    ]
    assert titles(build(shuffled, "Test Artist", CATALOG)) == [
        "One",
        "Three",
        "Two",
        "Four",
        "Five",
    ]


def test_missing_track_is_reported_and_the_rest_still_interleave():
    songs = [
        song("One", "First", 1),
        song("Three", "Second", 1),
        song("Four", "Second", 2),
    ]
    mix = build(songs, "Test Artist", CATALOG)
    assert titles(mix) == ["One", "Three", "Four"]
    assert any("track 2 'Two'" in m for m in mix.missing)


def test_album_absent_from_library_is_reported():
    songs = [song("One", "First", 1), song("Two", "First", 2)]
    mix = build(songs, "Test Artist", CATALOG)
    assert titles(mix) == ["One", "Two"]
    assert any("Second" in m and "not in library" in m for m in mix.missing)
    assert mix.albums_used == ("First",)


def test_alternate_album_edition_supplies_missing_tracks():
    songs = [
        song("One", "First", 1),
        song("Two", "First (mp3)", 2),
    ]
    mix = build(songs, "Test Artist", CATALOG)
    assert titles(mix) == ["One", "Two"]


def test_ambiguous_titles_fall_back_to_track_number():
    songs = [
        song("One (remastered)", "First", 1),
        song("Two", "First", 2),
    ]
    mix = build(songs, "Test Artist", CATALOG)
    assert titles(mix)[:2] == ["One (remastered)", "Two"]


def test_artist_name_is_matched_without_accents():
    catalog = {"Björk": (Album("Debut", ("Human Behaviour",)),)}
    songs = [song("Human Behaviour", "Debut", 1, artist="Björk")]
    mix = build(songs, "bjork", catalog)
    assert mix.artist == "Björk"
    assert mix.locations == ("file:///Debut/01.mp3",)


def test_unknown_artist_raises_with_known_names():
    with pytest.raises(ValueError) as exc:
        build([], "Nobody", CATALOG)
    assert "Test Artist" in str(exc.value)


def test_song_from_another_artist_is_not_used():
    songs = [
        song("One", "First", 1, artist="Someone Else"),
        song("Three", "Second", 1),
    ]
    mix = build(songs, "Test Artist", CATALOG)
    assert titles(mix) == ["Three"]
