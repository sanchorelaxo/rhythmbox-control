"""GStreamer "Doing Cool Things(tm)": tee elements for the playback pipeline.

The Rhythmbox Plugins Writing Guide's *Doing Cool Things* section shows how to
add elements to the GStreamer playback pipeline with ``add_tee`` / ``remove_tee``
on ``shell.get_player().props.player`` (its "poor man's visualisation" example).
That player object only exists *inside* the running Rhythmbox process, so this
module does the two things it can do out-of-process and that are unit-testable:

* build and validate the GStreamer ``Gst.Bin`` (a chain of elements linked head
  to tail with a ghost "sink" pad over the first element's sink pad — the tee
  insertion point), and
* emit the exact snippet to paste into Rhythmbox's Python Console (Tools >
  Python Console) to attach or remove the tee.

The guide's ``ffmpegcolorspace`` element is a GStreamer 0.10 name; the 1.0
equivalent is ``videoconvert``.
"""
from __future__ import annotations

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst

# A visualisation element (e.g. "goom") produces video from audio; these two
# elements carry that video to the display.  "goom" is the guide's example.
DEFAULT_VIZ = "goom"
_SINK_CHAIN = ("videoconvert", "ximagesink")

# Snowmix feed geometry (BGRA) and shared-memory buffer sizing.  The geometry
# must match Snowmix's INI ``system geometry``; the shm buffer holds 26 BGRA
# frames (same sizing as the snowmix-fastmcp ``loop_feed.py`` feeder).
DEFAULT_WIDTH = 1280
DEFAULT_HEIGHT = 720
_SHM_FRAMES = 26
SNOWMIX_SINK = "shmsink"

# Variable name the attach snippet leaves behind so the remove snippet can find
# the bin again (the Python Console keeps its REPL state across pastes).
_BIN_VAR = "rbc_vis_bin"


def visualization_chain(viz: str | None = None) -> tuple[str, ...]:
    """The full element chain for a visualisation, e.g. ``goom -> videoconvert
    -> ximagesink``.  ``None`` (or an empty name) selects the default goom."""
    return (viz or DEFAULT_VIZ, *_SINK_CHAIN)


def default_viz() -> tuple[str, ...]:
    """The chain for the default visualisation (goom)."""
    return visualization_chain(DEFAULT_VIZ)


def make_element(factory: str, name: str | None = None) -> Gst.Element:
    """Create a GStreamer element, raising ``ValueError`` if the factory is
    unknown rather than returning ``None``."""
    Gst.init(None)
    element = Gst.ElementFactory.make(factory, name)
    if element is None:
        raise ValueError(f"GStreamer element factory not found: {factory}")
    return element


def build_chain_bin(
    factories: tuple[str, ...], name: str = "rbc-tee"
) -> tuple[Gst.Bin, list[Gst.Element]]:
    """Build a ``Gst.Bin`` linking ``factories`` head-to-tail, with a ghost
    "sink" pad over the first element's sink pad (the tee insertion point).

    Returns ``(bin, elements)`` so callers can inspect the created elements.
    """
    Gst.init(None)
    elements = [make_element(factory) for factory in factories]
    bin_ = Gst.Bin.new(name)
    bin_.add(*elements)
    for i in range(len(elements) - 1):
        if not elements[i].link(elements[i + 1]):
            raise ValueError(
                f"Could not link {factories[i]} -> {factories[i + 1]}"
            )
    bin_.add_pad(Gst.GhostPad.new("sink", elements[0].get_static_pad("sink")))
    return bin_, elements


def visualization_bin() -> tuple[Gst.Bin, list[Gst.Element]]:
    """The guide's "poor man's visualisation" bin (goom -> videoconvert ->
    ximagesink)."""
    return build_chain_bin(default_viz(), name="rbc-visualization")


def attach_snippet(chain: tuple[str, ...] | None = None, var: str = _BIN_VAR) -> str:
    """Python-console snippet that builds the chain and attaches it as a tee.

    Paste the result into Rhythmbox's Python Console (Tools > Python Console),
    where ``shell`` is available in-process.
    """
    factories = list(chain or default_viz())
    lines = [
        "import gi",
        "gi.require_version('Gst', '1.0')",
        "from gi.repository import Gst",
        "Gst.init(None)",
        f"{var} = Gst.Bin.new('rbc-visualization')",
    ]
    for i, factory in enumerate(factories):
        lines.append(f"_el{i} = Gst.ElementFactory.make({factory!r}, None)")
    lines.append(f"{var}.add({', '.join(f'_el{i}' for i in range(len(factories)))})")
    for i in range(len(factories) - 1):
        lines.append(f"_el{i}.link(_el{i + 1})")
    lines.append(
        f"{var}.add_pad(Gst.GhostPad.new('sink', _el0.get_static_pad('sink')))"
    )
    lines.append(f"shell.get_player().props.player.add_tee({var})")
    return "\n".join(lines) + "\n"


def remove_snippet(var: str = _BIN_VAR) -> str:
    """Python-console snippet that removes the tee attached by
    :func:`attach_snippet` (the Console's REPL keeps ``var`` from the earlier
    paste)."""
    return f"shell.get_player().props.player.remove_tee({var})\n"


# --- Snowmix shmsink sink -----------------------------------------------------


def snowmix_chain(viz: str | None = None) -> tuple[str, ...]:
    """Element chain that feeds the visualisation into a Snowmix feed socket
    via ``shmsink`` rather than rendering to an X window::

        goom -> videoconvert -> videoscale -> capsfilter -> shmsink

    ``capsfilter`` carries the Snowmix BGRA geometry caps and ``videoscale``
    scales ``goom``'s output to match them.
    """
    return (viz or DEFAULT_VIZ, "videoconvert", "videoscale", "capsfilter", "shmsink")


def snowmix_caps(width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT) -> str:
    """The BGRA caps string Snowmix expects, e.g.
    ``video/x-raw,format=BGRA,width=1280,height=720``."""
    return f"video/x-raw,format=BGRA,width={width},height={height}"


def snowmix_shm_size(
    width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT, frames: int = _SHM_FRAMES
) -> int:
    """Shared-memory buffer size in bytes for ``frames`` BGRA frames."""
    return width * height * 4 * frames


def build_snowmix_bin(
    feed_socket: str,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    viz: str | None = None,
    name: str = "rbc-snowmix",
) -> tuple[Gst.Bin, list[Gst.Element]]:
    """Build and validate a ``Gst.Bin`` that writes the visualisation into a
    Snowmix feed socket.  Returns ``(bin, elements)``.

    The ``capsfilter`` is set to Snowmix's BGRA geometry and the ``shmsink`` to
    the given ``feed_socket`` with a 26-frame shared-memory buffer.
    """
    factories = snowmix_chain(viz)
    elements = [make_element(factory) for factory in factories]
    capsfilter = elements[factories.index("capsfilter")]
    shmsink = elements[factories.index("shmsink")]

    capsfilter.set_property("caps", Gst.Caps.from_string(snowmix_caps(width, height)))
    shmsink.set_property("socket-path", feed_socket)
    shmsink.set_property("shm-size", snowmix_shm_size(width, height))
    shmsink.set_property("wait-for-connection", False)
    shmsink.set_property("sync", True)

    bin_ = Gst.Bin.new(name)
    bin_.add(*elements)
    for i in range(len(elements) - 1):
        if not elements[i].link(elements[i + 1]):
            raise ValueError(
                f"Could not link {factories[i]} -> {factories[i + 1]}"
            )
    bin_.add_pad(Gst.GhostPad.new("sink", elements[0].get_static_pad("sink")))
    return bin_, elements


def snowmix_attach_snippet(
    feed_socket: str,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    viz: str | None = None,
    var: str = _BIN_VAR,
) -> str:
    """Python-console snippet that builds the Snowmix sink chain and attaches it
    as a tee, writing Rhythmbox's audio (visualised by ``goom``) into
    ``feed_socket`` for Snowmix to mix as a live feed."""
    factories = list(snowmix_chain(viz))
    capsfilter_idx = factories.index("capsfilter")
    shmsink_idx = factories.index("shmsink")
    caps = snowmix_caps(width, height)
    shm = snowmix_shm_size(width, height)

    lines = [
        "import gi",
        "gi.require_version('Gst', '1.0')",
        "from gi.repository import Gst",
        "Gst.init(None)",
        f"{var} = Gst.Bin.new('rbc-snowmix')",
    ]
    for i, factory in enumerate(factories):
        lines.append(f"_el{i} = Gst.ElementFactory.make({factory!r}, None)")
    lines.append(f"_el{capsfilter_idx}.set_property('caps', Gst.Caps.from_string({caps!r}))")
    lines.append(f"_el{shmsink_idx}.set_property('socket-path', {feed_socket!r})")
    lines.append(f"_el{shmsink_idx}.set_property('shm-size', {shm})")
    lines.append(f"_el{shmsink_idx}.set_property('wait-for-connection', False)")
    lines.append(f"_el{shmsink_idx}.set_property('sync', True)")
    args = ", ".join(f"_el{i}" for i in range(len(factories)))
    lines.append(f"{var}.add({args})")
    for i in range(len(factories) - 1):
        lines.append(f"_el{i}.link(_el{i + 1})")
    lines.append(
        f"{var}.add_pad(Gst.GhostPad.new('sink', _el0.get_static_pad('sink')))"
    )
    lines.append(f"shell.get_player().props.player.add_tee({var})")
    return "\n".join(lines) + "\n"
