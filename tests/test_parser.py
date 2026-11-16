"""Tests for rbc.parser — natural-language command -> Intent."""
import pytest

from rbc.parser import Intent, parse


def assert_intent(command, action, target=None, query="", artist=None):
    i = parse(command)
    assert i.action == action, f"{command!r} -> action {i.action!r}, want {action!r}"
    assert i.target == target, f"{command!r} -> target {i.target!r}, want {target!r}"
    assert i.query == query, f"{command!r} -> query {i.query!r}, want {query!r}"
    assert i.artist == artist, f"{command!r} -> artist {i.artist!r}, want {artist!r}"
    return i


# --- transport commands -----------------------------------------------------

def test_pause():
    assert_intent("pause", "pause")
    assert_intent("Pause", "pause")


def test_resume():
    assert_intent("resume", "resume")
    assert_intent("play", "resume")  # bare "play" means resume


def test_next_song():
    assert_intent("next song", "next")
    assert_intent("next", "next")


def test_previous_song():
    assert_intent("previous song", "previous")
    assert_intent("previous", "previous")


def test_stop_rhythmbox():
    assert_intent("stop Rhythmbox", "quit")
    assert_intent("quit", "quit")


def test_refresh_database():
    assert_intent("refresh Rhythmbox database", "refresh")


# --- play variants ----------------------------------------------------------

def test_play_genre_rock():
    # "play rock" is the generic closest-match path; genre resolution happens
    # in the matcher, so the parser yields a 'closest' target.
    assert_intent("play rock", "play", "closest", "rock")


def test_play_closest():
    assert_intent("play something", "play", "closest", "something")
    assert_intent("play greatest hits", "play", "closest", "greatest hits")


def test_play_artist():
    assert_intent(
        "play something by Huey Lewis and the News",
        "play", "artist", artist="Huey Lewis and the News",
    )
    assert_intent(
        "play some music by Huey Lewis and the News",
        "play", "artist", artist="Huey Lewis and the News",
    )


def test_play_song_by_artist():
    assert_intent(
        "play Feelin' Alright by Joe Cocker",
        "play", "song_by_artist", "Feelin' Alright", "Joe Cocker",
    )


def test_play_album_by_artist():
    assert_intent(
        "play Greatist Hits album by Heart",
        "play", "album_by_artist", "Greatist Hits", "Heart",
    )


def test_play_playlist():
    assert_intent("play chill playlist", "play", "playlist", "chill")
    assert_intent("play my playlist", "play", "playlist", "my")


# --- shuffle variants -------------------------------------------------------

def test_shuffle_closest():
    assert_intent("shuffle Rock Classics", "shuffle", "closest", "Rock Classics")


def test_shuffle_album_by_artist():
    assert_intent(
        "shuffle New Energy album by Four Tet",
        "shuffle", "album_by_artist", "New Energy", "Four Tet",
    )


# --- visualization ("Doing Cool Things(tm)") --------------------------------

def test_visualize_default():
    assert_intent("visualize", "visualize")
    assert_intent("visualization", "visualize")
    assert_intent("show visualization", "visualize")
    assert_intent("start visualization", "visualize")


def test_visualize_named():
    assert_intent("visualize goom", "visualize", query="goom")
    assert_intent("visualize projectm", "visualize", query="projectm")


def test_remove_visualization():
    assert_intent("stop visualization", "remove_tee")
    assert_intent("remove visualization", "remove_tee")
    assert_intent("stop visualize", "remove_tee")
    assert_intent("remove visualize", "remove_tee")


def test_detect_snowmix_feeds():
    assert_intent("detect snowmix feeds", "snowmix_feeds")
    assert_intent("snowmix feeds", "snowmix_feeds")
    assert_intent("list snowmix feeds", "snowmix_feeds")


# --- edge cases -------------------------------------------------------------

def test_by_split_uses_last_by():
    # "by" in the song title must not confuse artist extraction.
    assert_intent(
        "play Take Me by the Hand by The Four Seasons",
        "play", "song_by_artist", "Take Me by the Hand", "The Four Seasons",
    )


def test_intent_is_dataclass():
    assert Intent("pause") == Intent("pause")
    assert Intent("play", "closest", "rock") == Intent("play", "closest", "rock")


# --- nth-track interleave ----------------------------------------------------

@pytest.mark.parametrize(
    "text,artist",
    [
        ("nth tracks Björk", "Björk"),
        ("nth track Beirut", "Beirut"),
        ("nth tracks of Four Tet", "Four Tet"),
        ("play nth tracks Beirut", "Beirut"),
        ("interleave Broken Social Scene", "Broken Social Scene"),
        ("play an album interleave playlist for Björk", "Björk"),
        ("an album interleave playlist for Four Tet", "Four Tet"),
        ("album interleave playlist for Beirut", "Beirut"),
    ],
)
def test_parse_nth_tracks(text, artist):
    intent = parse(text)
    assert intent.action == "nth"
    assert intent.artist == artist
    assert intent.query == artist


# --- live playlist -----------------------------------------------------------

@pytest.mark.parametrize(
    "text,artist",
    [
        ("live tracks Björk", "Björk"),
        ("live playlist for Four Tet", "Four Tet"),
        ("play a live playlist for Björk", "Björk"),
        ("play live tracks by Radiohead", "Radiohead"),
        ("play live recordings for Beirut", "Beirut"),
        ("live album playlist for Four Tet", "Four Tet"),
    ],
)
def test_parse_live_playlist(text, artist):
    intent = parse(text)
    assert intent.action == "live"
    assert intent.artist == artist
    assert intent.query == artist


def test_parse_live_song_title_is_not_hijacked():
    intent = parse("play live forever by Oasis")
    assert intent.action == "play"
    assert intent.query == "live forever"
    assert intent.artist == "Oasis"
