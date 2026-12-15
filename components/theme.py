"""Single source of chart/UI tokens for the pit-wall theme.

CSS mirrors these values in `assets/style.css :root`.

Palette is grounded in the official Formula 1 brand system:
  F1 Red      #E10600   (brand canonical: fills, marks, CTA)
  F1 Near-black #15151E (panel surfaces)
  F1 Dark grey  #1C1C25 (raised surfaces)
  F1 Grey      #7A7A85 (secondary marks)
  F1 Off-white #F3F3F4 (display text)

`ACCENT` is the *accessible* red used for strokes and text on dark surfaces
(4.89:1 on PANEL_BG, WCAG AA). `BRAND` is the canonical #E10600 and is used
for solid fills where it sits behind white text.
"""

# ---- Surfaces -------------------------------------------------------------

BG = "#0A0A0F"           # page background
PANEL_BG = "#15151E"     # card / panel surface (F1 near-black)
PANEL_BG_2 = "#1C1C25"   # raised surface: inputs, table heads (F1 dark grey)
PANEL_BG_3 = "#24242F"   # hover / active surface
PANEL_BG_4 = "#2C2C38"   # control fill: slider rails, scrollbar thumbs

# ---- Lines ----------------------------------------------------------------

GRID = "#262633"         # chart gridlines, hairline dividers
LINE = "#262633"         # CSS border alias
LINE_STRONG = "#343444"  # emphasised borders, focus-adjacent

# ---- Text -----------------------------------------------------------------

TEXT = "#F3F3F4"         # display / headings (F1 off-white)
TEXT_BODY = "#DCDCE2"    # body copy
MUTED = "#9C9CAA"        # secondary text, labels
FAINT = "#8B8B98"        # tertiary text, still AA on every surface

# ---- Accent ---------------------------------------------------------------

BRAND = "#E10600"        # canonical F1 red: fills, brand marks
ACCENT = "#FF2E1F"       # accessible red: strokes, delta trace, emphasis
ACCENT_DEEP = "#B30500"  # pressed / high-contrast white-on-red fill
ACCENT_SOFT = "rgba(225, 6, 0, 0.14)"

# ---- Semantic -------------------------------------------------------------

SUCCESS = "#29C36A"
WARNING = "#FFB020"
INFO = "#4C9AFF"
ERROR = "#FF5C4D"

# ---- Charts ---------------------------------------------------------------

PLOT_BG = BG
TIE_COLOR = "#5A6067"
TRACK_OUTLINE = "#3A3F46"
AXIS_LABEL = MUTED

MIN_CHART_CONTRAST = 3.0

COMPOUND_COLORS = {
    "SOFT": "#FF4B3A",
    "MEDIUM": "#F5C842",
    "HARD": "#EDEDED",
    "INTERMEDIATE": "#3BC760",
    "WET": "#3B7BD9",
}
COMPOUND_FALLBACK = MUTED

# ---- Typography -----------------------------------------------------------

FONT_DISPLAY = '"Barlow Condensed", "Segoe UI", system-ui, sans-serif'
FONT_BODY = '"Titillium Web", "Segoe UI", system-ui, sans-serif'
FONT_MONO = '"Roboto Mono", Consolas, ui-monospace, monospace'


def _parse_hex(color: str) -> tuple[int, int, int] | None:
    text = str(color).strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return None
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except ValueError:
        return None


def _channel_to_linear(value: int) -> float:
    scaled = value / 255.0
    return scaled / 12.92 if scaled <= 0.04045 else ((scaled + 0.055) / 1.055) ** 2.4


def relative_luminance(color: str) -> float:
    rgb = _parse_hex(color)
    if rgb is None:
        raise ValueError(f"Invalid hex color: {color!r}")
    r, g, b = (_channel_to_linear(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(color_a: str, color_b: str) -> float:
    lum_a = relative_luminance(color_a)
    lum_b = relative_luminance(color_b)
    lighter, darker = max(lum_a, lum_b), min(lum_a, lum_b)
    return (lighter + 0.05) / (darker + 0.05)


def mix(color_a: str, color_b: str, ratio: float) -> str:
    rgb_a = _parse_hex(color_a)
    rgb_b = _parse_hex(color_b)
    if rgb_a is None or rgb_b is None:
        return MUTED
    ratio = min(max(ratio, 0.0), 1.0)
    blended = [
        round(a + (b - a) * ratio) for a, b in zip(rgb_a, rgb_b)
    ]
    return "#{:02X}{:02X}{:02X}".format(*blended)


def dark_safe(color: str, bg: str = PANEL_BG, min_ratio: float = MIN_CHART_CONTRAST) -> str:
    """Lighten a color until it reads against the dark panel background."""
    if _parse_hex(color) is None:
        return MUTED
    if contrast_ratio(color, bg) >= min_ratio:
        return color.upper()
    best = color
    for step in range(1, 21):
        candidate = mix(color, "#FFFFFF", step * 0.05)
        best = candidate
        if contrast_ratio(candidate, bg) >= min_ratio:
            return candidate
    return best


def variant(color: str, bg: str = PANEL_BG, min_ratio: float = MIN_CHART_CONTRAST) -> str:
    """Second, distinguishable series color for same-driver lap comparisons."""
    if _parse_hex(color) is None:
        return MUTED
    if relative_luminance(color) > 0.35:
        candidate = mix(color, "#000000", 0.45)
    else:
        candidate = mix(color, "#FFFFFF", 0.45)
    return dark_safe(candidate, bg=bg, min_ratio=min_ratio)


def compound_color(compound: str) -> str:
    return COMPOUND_COLORS.get(str(compound).upper(), COMPOUND_FALLBACK)


def rgba(color: str, alpha: float) -> str:
    rgb = _parse_hex(color)
    if rgb is None:
        return MUTED
    return "rgba({},{},{},{})".format(*rgb, alpha)


# ---------------------------------------------------------------------------
# Landing page tokens (Decide/Learn surface — hero + features + CTA)
# Mirrors in assets/style.css as --pit-hero-* / --pit-motion-*
# ---------------------------------------------------------------------------

HERO_BG = BG                                  # #0A0A0F — hero merges into console
HERO_ACCENT = ACCENT                          # #FF2E1F — accessible F1 red
HERO_ACCENT_SOFT = ACCENT_SOFT                # rgba(225,6,0,0.14) — highlight windows
SURFACE_GLASS = "rgba(21, 21, 30, 0.82)"     # subtle panel, not glassmorphism
RADIUS_HERO = "24px"                          # hero section only; dashboard keeps 10px

# Motion / animation timing tokens (150-300ms micro, 200-400ms meso, 400-700ms macro)
MOTION_FAST = "150ms cubic-bezier(0.16, 1, 0.3, 1)"
MOTION_NORMAL = "300ms cubic-bezier(0.16, 1, 0.3, 1)"
MOTION_SLOW = "500ms cubic-bezier(0.16, 1, 0.3, 1)"
MOTION_STAGGER = "50ms"

MINITAB_ACTIVE = ACCENT
MINITAB_INACTIVE = MUTED
