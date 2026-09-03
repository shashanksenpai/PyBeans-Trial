"""
Tests for pybeans/design/color_utils.py (Phase 8 readability fix).
Pure Python, no PySide6 -- run with `python -m unittest tests.test_color_utils`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design.color_utils import readable_text_color, relative_luminance


class RelativeLuminance(unittest.TestCase):
    def test_white_is_maximum(self) -> None:
        self.assertAlmostEqual(relative_luminance("#ffffff"), 1.0, places=6)

    def test_black_is_zero(self) -> None:
        self.assertAlmostEqual(relative_luminance("#000000"), 0.0, places=6)

    def test_accepts_shorthand_hex(self) -> None:
        self.assertAlmostEqual(relative_luminance("#fff"), relative_luminance("#ffffff"), places=6)

    def test_accepts_without_leading_hash(self) -> None:
        self.assertAlmostEqual(relative_luminance("ffffff"), 1.0, places=6)

    def test_green_weighted_more_than_red_or_blue(self) -> None:
        # WCAG's coefficients weight green highest -- pure green should
        # have a higher luminance than pure red or pure blue.
        self.assertGreater(relative_luminance("#00ff00"), relative_luminance("#ff0000"))
        self.assertGreater(relative_luminance("#00ff00"), relative_luminance("#0000ff"))

    def test_wrong_length_raises(self) -> None:
        with self.assertRaises(ValueError):
            relative_luminance("#ff00")

    def test_non_hex_characters_raise(self) -> None:
        with self.assertRaises(ValueError):
            relative_luminance("#zzzzzz")


class ReadableTextColor(unittest.TestCase):
    def test_dark_background_gets_light_text(self) -> None:
        self.assertEqual(readable_text_color("#000000"), "#ffffff")
        self.assertEqual(readable_text_color("#222222"), "#ffffff")

    def test_light_background_gets_dark_text(self) -> None:
        self.assertEqual(readable_text_color("#ffffff"), "#000000")
        self.assertEqual(readable_text_color("#f0f0f0"), "#000000")

    def test_malformed_color_falls_back_to_dark(self) -> None:
        self.assertEqual(readable_text_color("not-a-color"), "#000000")

    def test_custom_light_dark_values_respected(self) -> None:
        self.assertEqual(readable_text_color("#000000", light="#eeeeee", dark="#111111"), "#eeeeee")


if __name__ == "__main__":
    unittest.main()
