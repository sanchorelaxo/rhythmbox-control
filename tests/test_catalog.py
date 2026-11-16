"""Tests for the researched studio-album catalog."""
from rbc.catalog import find_artist, load_catalog, normalize


def test_catalog_covers_the_five_artists():
    catalog = load_catalog()
    assert set(catalog) == {
        "Radiohead",
        "Beirut",
        "Broken Social Scene",
        "Björk",
        "Four Tet",
    }


def test_radiohead_is_the_eight_albums_after_pablo_honey():
    albums = load_catalog()["Radiohead"]
    titles = [a.title for a in albums]
    assert len(albums) == 8
    assert titles[0] == "The Bends"
    assert titles[-1] == "A Moon Shaped Pool"
    assert "Pablo Honey" not in titles
    assert sum(len(a.tracks) for a in albums) == 88


def test_catalog_has_no_reissues_or_bonus_discs():
    for albums in load_catalog().values():
        for album in albums:
            low = album.title.lower()
            assert "disc 2" not in low
            assert "deluxe" not in low
            assert "live" not in low
            assert "compilation" not in low


def test_every_album_has_tracks():
    for artist, albums in load_catalog().items():
        assert albums, artist
        for album in albums:
            assert album.tracks, f"{artist} / {album.title}"


def test_find_artist_folds_accents_and_case():
    catalog = load_catalog()
    assert find_artist(catalog, "bjork") == "Björk"
    assert find_artist(catalog, "FOUR TET") == "Four Tet"
    assert find_artist(catalog, "Nobody") is None


def test_normalize_strips_punctuation_and_accents():
    assert normalize("Björk") == "bjork"
    assert normalize("2 + 2 = 5") == "2 2 5"
    assert normalize("Hyper-Ballad") == "hyper ballad"
