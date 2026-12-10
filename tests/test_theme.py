import pytest

from components import theme


def test_contrast_ratio_black_white_is_max():
    assert theme.contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0, abs=0.01)


def test_contrast_ratio_identical_colors_is_one():
    assert theme.contrast_ratio("#0E1116", "#0E1116") == pytest.approx(1.0, abs=0.001)


def test_dark_safe_keeps_high_contrast_color_untouched():
    assert theme.dark_safe("#FFFFFF") == "#FFFFFF"


def test_dark_safe_lifts_low_contrast_color_above_threshold():
    safe = theme.dark_safe("#0600EF")

    assert safe != "#0600EF"
    assert theme.contrast_ratio(safe, theme.PANEL_BG) >= theme.MIN_CHART_CONTRAST


@pytest.mark.parametrize("color", ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"])
def test_fallback_palette_is_dark_safe(color):
    assert theme.contrast_ratio(theme.dark_safe(color), theme.PANEL_BG) >= theme.MIN_CHART_CONTRAST


def test_dark_safe_falls_back_for_invalid_value():
    assert theme.dark_safe("not-a-color") == theme.MUTED


def test_variant_differs_from_source_and_stays_visible():
    source = "#0600EF"

    variant = theme.variant(source)

    assert variant != source
    assert theme.contrast_ratio(variant, theme.PANEL_BG) >= theme.MIN_CHART_CONTRAST


def test_variant_of_light_color_darkens():
    source = "#E8E8E8"

    variant = theme.variant(source)

    assert variant != source
    assert theme.contrast_ratio(variant, theme.PANEL_BG) >= theme.MIN_CHART_CONTRAST


def test_compound_colors_cover_expected_compounds():
    for compound in ("SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET"):
        assert compound in theme.COMPOUND_COLORS
        assert theme.contrast_ratio(theme.COMPOUND_COLORS[compound], theme.PANEL_BG) >= theme.MIN_CHART_CONTRAST
