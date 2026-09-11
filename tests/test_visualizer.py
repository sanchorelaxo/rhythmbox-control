"""Tests for :mod:`rbc.visualizer` — the GStreamer "Doing Cool Things(tm)" layer.

The Rhythmbox Plugins Writing Guide's "Doing Cool Things" section is about
adding elements to the GStreamer playback pipeline (``add_tee`` / ``remove_tee``
on ``shell.get_player().props.player``).  Because that object only exists inside
the running Rhythmbox process, this module builds and validates the GStreamer
bin out-of-process and emits the exact snippet to paste into Rhythmbox's Python
Console.  These tests exercise the real ``gi.repository.Gst`` bindings.
"""
import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst

import pytest

from rbc import visualizer


@pytest.fixture(scope="module", autouse=True)
def _gst_init():
    Gst.init(None)


def test_visualization_chain_goom():
    assert visualizer.visualization_chain("goom") == ("goom", "videoconvert", "ximagesink")


def test_visualization_chain_default():
    assert visualizer.default_viz() == ("goom", "videoconvert", "ximagesink")


def test_make_element_raises_on_unknown_factory():
    with pytest.raises(ValueError):
        visualizer.make_element("definitely-not-a-real-element")


def test_build_chain_bin_links_elements_in_order():
    chain = ("goom", "videoconvert", "ximagesink")
    bin_, elements = visualizer.build_chain_bin(chain, name="test-tee")

    assert len(elements) == 3
    assert len(list(bin_.iterate_elements())) == 3

    # goom.src -> videoconvert.sink
    assert elements[0].get_static_pad("src").get_peer().parent is elements[1]
    # videoconvert.src -> ximagesink.sink
    assert elements[1].get_static_pad("src").get_peer().parent is elements[2]


def test_build_chain_bin_exposes_ghost_sink_pad():
    bin_, _ = visualizer.build_chain_bin(("goom", "videoconvert", "ximagesink"))
    sink_pads = [p.name for p in bin_.iterate_sink_pads()]
    assert sink_pads == ["sink"]


def test_visualization_bin_is_a_goom_bin():
    bin_, elements = visualizer.visualization_bin()
    assert bin_.name == "rbc-visualization"
    assert elements[0].get_factory().get_name() == "goom"


def test_attach_snippet_contains_add_tee():
    snippet = visualizer.attach_snippet()
    assert "add_tee" in snippet
    assert "shell.get_player().props.player" in snippet
    assert "ElementFactory.make('goom'" in snippet


def test_remove_snippet_contains_remove_tee():
    snippet = visualizer.remove_snippet()
    assert "remove_tee" in snippet
    assert "shell.get_player().props.player" in snippet


# --- Snowmix shmsink sink -----------------------------------------------------

def test_snowmix_chain():
    assert visualizer.snowmix_chain("goom") == (
        "goom", "videoconvert", "videoscale", "capsfilter", "shmsink",
    )


def test_snowmix_chain_default():
    assert visualizer.snowmix_chain() == (
        "goom", "videoconvert", "videoscale", "capsfilter", "shmsink",
    )


def test_snowmix_caps():
    assert visualizer.snowmix_caps(1280, 720) == (
        "video/x-raw,format=BGRA,width=1280,height=720"
    )


def test_snowmix_shm_size():
    assert visualizer.snowmix_shm_size(1280, 720) == 1280 * 720 * 4 * 26


def test_build_snowmix_bin_links_and_sets_properties():
    bin_, elements = visualizer.build_snowmix_bin("/tmp/feed1", 640, 480)

    names = [e.get_factory().get_name() for e in elements]
    assert names == ["goom", "videoconvert", "videoscale", "capsfilter", "shmsink"]
    assert len(list(bin_.iterate_elements())) == 5

    # Peer relationships are chained head-to-tail.
    for left, right in zip(elements, elements[1:]):
        assert left.get_static_pad("src").get_peer().parent is right

    # capsfilter carries the Snowmix BGRA geometry caps.
    caps = elements[3].get_property("caps").to_string()
    assert "BGRA" in caps
    assert "640" in caps
    assert "480" in caps

    # shmsink points at the feed socket with a sized shared-memory buffer.
    shmsink = elements[4]
    assert shmsink.get_property("socket-path") == "/tmp/feed1"
    assert shmsink.get_property("shm-size") == 640 * 480 * 4 * 26
    assert shmsink.get_property("wait-for-connection") is False
    assert shmsink.get_property("sync") is True


def test_build_snowmix_bin_ghost_sink_pad():
    bin_, _ = visualizer.build_snowmix_bin("/tmp/feed1")
    assert [p.name for p in bin_.iterate_sink_pads()] == ["sink"]


def test_build_snowmix_bin_unknown_viz():
    import pytest
    with pytest.raises(ValueError):
        visualizer.build_snowmix_bin("/tmp/feed1", viz="not-a-real-element")


def test_snowmix_attach_snippet_contains_shmsink():
    snippet = visualizer.snowmix_attach_snippet("/tmp/feed1-control-pipe", 1280, 720)
    assert "add_tee" in snippet
    assert "shell.get_player().props.player" in snippet
    assert "shmsink" in snippet
    assert "/tmp/feed1-control-pipe" in snippet
    assert "BGRA" in snippet
    assert "ximagesink" not in snippet


# --- snippets are valid Python -----------------------------------------------

def test_attach_snippet_is_valid_python():
    # A pasted snippet must compile; a stray parenthesis (e.g. a doubled ``))``
    # in the .add() call) would break the Python-Console paste.
    compile(visualizer.attach_snippet(), "<snippet>", "exec")


def test_snowmix_attach_snippet_is_valid_python():
    compile(visualizer.snowmix_attach_snippet("/tmp/feed1"), "<snippet>", "exec")


def test_remove_snippet_is_valid_python():
    compile(visualizer.remove_snippet(), "<snippet>", "exec")
