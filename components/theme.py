"""Single source of chart/UI tokens for the pit-wall theme.

CSS mirrors these values in `assets/style.css :root`.
"""

BG = "#0B0D10"
PANEL_BG = "#0E1116"
PANEL_BG_2 = "#12151B"
GRID = "#23262B"
TEXT = "#D7DADE"
MUTED = "#8B9097"
ACCENT = "#FF1801"
TIE_COLOR = "#5A6067"
TRACK_OUTLINE = "#3A3F46"

PLOT_BG = BG

MIN_CHART_CONTRAST = 3.0

COMPOUND_COLORS = {
    "SOFT": "#FF4B3A",
    "MEDIUM": "#F5C842",
    "HARD": "#EDEDED",
    "INTERMEDIATE": "#3BC760",
    "WET": "#3B7BD9",
}
COMPOUND_FALLBACK = MUTED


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
