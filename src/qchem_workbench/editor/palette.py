"""The colours the browser editor draws the 3D view with. The service sends them with the
command vocabulary (api/editor.py), so the browser has no colour table of its own, and
tests/unit/editor/test_structure.py checks each against WCAG 2.2: 3:1 for marks drawn on the
viewer background (success criterion 1.4.11, non-text contrast)."""

from .elements import ELEMENT_COLOUR

VIEWER_BACKGROUND = "#14171c"
SELECTION = "#ffd400"  # the halo on selected atoms
FOCUS = "#4dd0ff"  # the ring on the atom the keyboard is on
BOND = "#9aa3ad"
LABEL = "#e8eaed"  # atom labels, drawn as text on the viewer background (4.5:1)


def relative_luminance(colour: str) -> float:
    """WCAG 2.2 relative luminance of a #rrggbb colour."""
    channels = []
    for i in (1, 3, 5):
        c = int(colour[i:i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: str, b: str) -> float:
    hi, lo = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _mix_with_white(colour: str, amount: float) -> str:
    parts = []
    for i in (1, 3, 5):
        c = int(colour[i:i + 2], 16)
        parts.append(f"{round(c + (255 - c) * amount):02x}")
    return "#" + "".join(parts)


def display_colour(colour: str, background: str = VIEWER_BACKGROUND) -> str:
    """The colour an element is drawn in: its Blue Obelisk colour, lightened toward white in
    steps of 5% until it reaches 3:1 against the viewer background (nitrogen, bromine, iodine
    and a few others need this on a dark background)."""
    step, out = 0, colour
    while contrast_ratio(out, background) < 3 and step < 20:
        step += 1
        out = _mix_with_white(colour, step / 20)
    return out


DISPLAY_COLOUR: dict[str, str] = {s: display_colour(c) for s, c in ELEMENT_COLOUR.items()}

PALETTE: dict[str, str] = {"background": VIEWER_BACKGROUND, "selection": SELECTION,
                           "focus": FOCUS, "bond": BOND, "label": LABEL}
