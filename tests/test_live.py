"""Tests for the live-recording playlist builder."""
from __future__ import annotations

import pytest

from rbc.catalog import normalize
from rbc.library import Song
from rbc.live import build, load_live_catalog


def song(title, album, artist="Björk", track=0, disc=0, location=None):
    return Song(
        title=title,
        artist=artist,
        album=album,
        genre="",
        location=location or f"/music/{normalize(album)}/{normalize(title)}.mp3",
        track_number=track,
        disc_number=disc,
    )


LIVE_CATALOG = {
    "Björk": (
        {
            "title": "Debut Live",
            "tracks": ("Human Behaviour", "One Day", "Crying"),
        },
    ),
    "Beirut": (),
}


def test_live_word_in_title_is_selected():
    songs = [song("Hunter (Live)", "Hunter CDX")]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert [s.title for s in result.songs] == ["Hunter (Live)"]


def test_live_word_in_album_is_selected():
    songs = [song("Hunter", "Live Box CD3 [Homogenic Live]")]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert [s.title for s in result.songs] == ["Hunter"]


def test_release_title_inside_album_tag_selects_all_tracks():
    songs = [
        song("Human Behaviour (Unplugged)", "Live Box CD1 [Debut Live]", track=1),
        song("Crying", "Live Box CD1 [Debut Live]", track=8),
    ]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert [s.title for s in result.songs] == ["Human Behaviour (Unplugged)", "Crying"]
    assert result.releases_used == ("Debut Live",)


def test_untagged_live_file_matches_web_track_list():
    songs = [song("One Day", "", track=0)]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert [s.title for s in result.songs] == ["One Day"]


def test_untagged_non_live_remix_is_not_selected():
    songs = [song("Isobel (Portishead remix)", "Unknown")]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert result.songs == ()


def test_studio_album_is_not_selected_by_title_alone():
    songs = [song("Human Behaviour", "Debut", track=1)]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert result.songs == ()


def test_studio_album_different_artist_ignored():
    songs = [
        song("Human Behaviour", "Debut", artist="Somebody Else"),
        song("Hunter (Live)", "Hunter CDX"),
    ]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert [s.title for s in result.songs] == ["Hunter (Live)"]


def test_duplicate_locations_are_kept_once():
    songs = [
        song("Hunter (Live)", "Hunter CDX", location="/music/hunter.mp3"),
        song("Hunter (Live)", "Hunter CDX", location="/music/hunter.mp3"),
    ]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert len(result.songs) == 1


def test_results_are_grouped_in_library_album_order():
    songs = [
        song("Hunter", "Live Box CD3 [Homogenic Live]", track=2),
        song("Human Behaviour (Unplugged)", "Live Box CD1 [Debut Live]", track=1),
    ]
    result = build(songs, "Björk", LIVE_CATALOG)
    assert [s.album for s in result.songs] == [
        "Live Box CD1 [Debut Live]",
        "Live Box CD3 [Homogenic Live]",
    ]


def test_unknown_artist_raises():
    with pytest.raises(ValueError):
        build([], "Nobody", LIVE_CATALOG)


def test_artist_missing_from_library_yields_empty_set():
    result = build([song("Hunter (Live)", "Hunter CDX", artist="Other")], "Björk", LIVE_CATALOG)
    assert result.songs == ()
    assert result.releases_used == ()


def test_shipped_catalog_covers_the_supported_artists():
    catalog = load_live_catalog()
    assert set(catalog) == {
        "Radiohead",
        "Beirut",
        "Broken Social Scene",
        "Björk",
        "Four Tet",
    }


def test_shipped_catalog_entries_have_title_and_tracks():
    for artist, releases in load_live_catalog().items():
        for release in releases:
            assert release["title"]
            assert isinstance(release["tracks"], tuple)
