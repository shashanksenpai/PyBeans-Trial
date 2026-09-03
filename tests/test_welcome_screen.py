"""
Tests for pybeans/ui/welcome_screen.py's Phase 8 cyberpunk landing
page (hex-grid animated background, recent-projects name-only
display). Needs PySide6 + a QApplication -- run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_welcome_screen`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QPushButton

from pybeans.core.app_database import RecentProjectEntry
from pybeans.ui.welcome_screen import (
    TypewriterState, WelcomeScreen, _TYPEWRITER_CURSOR_CHAR, _TYPEWRITER_DELETE_SECONDS,
    _TYPEWRITER_HOLD_TICK_MS, _TYPEWRITER_PHRASES, _TYPEWRITER_TYPE_TICK_MS, glow_weights,
    hex_centers, hex_corners, hex_wave_intensity, lerp_color, recent_display_entries,
    typewriter_advance, typewriter_text,
)

_app = QApplication.instance() or QApplication([])


class LerpColor(unittest.TestCase):
    def test_t_zero_returns_first_color(self) -> None:
        a, b = QColor("#ffe600"), QColor("#00aeef")
        self.assertEqual(lerp_color(a, b, 0.0).name(), a.name())

    def test_t_one_returns_second_color(self) -> None:
        a, b = QColor("#ffe600"), QColor("#00aeef")
        self.assertEqual(lerp_color(a, b, 1.0).name(), b.name())

    def test_out_of_range_t_is_clamped(self) -> None:
        a, b = QColor("#ffe600"), QColor("#00aeef")
        self.assertEqual(lerp_color(a, b, -5.0).name(), a.name())
        self.assertEqual(lerp_color(a, b, 5.0).name(), b.name())


class HexCenters(unittest.TestCase):
    def test_covers_the_full_rect_with_overscan(self) -> None:
        size = 30.0
        centers = hex_centers(300.0, 200.0, size)
        xs = [c[0] for c in centers]
        ys = [c[1] for c in centers]
        # A hex's own extent (center +/- size) should reach past each
        # edge, even though the rightmost/bottommost hex *center*
        # legitimately lands short of the raw width/height itself.
        self.assertLess(min(xs), 0.0)
        self.assertGreater(max(xs) + size, 300.0)
        self.assertLess(min(ys), 0.0)
        self.assertGreater(max(ys) + size, 200.0)

    def test_zero_size_returns_empty(self) -> None:
        self.assertEqual(hex_centers(300.0, 200.0, 0.0), [])

    def test_larger_rect_has_more_hexes(self) -> None:
        small = hex_centers(200.0, 150.0, 30.0)
        large = hex_centers(800.0, 600.0, 30.0)
        self.assertGreater(len(large), len(small))

    def test_column_index_increases_left_to_right(self) -> None:
        centers = hex_centers(300.0, 200.0, 30.0)
        cols = sorted({c[2] for c in centers})
        self.assertEqual(cols, list(range(len(cols))))  # 0, 1, 2, ... with no gaps
        # a center further right must never have a smaller column index
        by_x = sorted(centers, key=lambda c: c[0])
        cols_in_x_order = [c[2] for c in by_x]
        self.assertEqual(cols_in_x_order, sorted(cols_in_x_order))


class HexCorners(unittest.TestCase):
    def test_returns_six_points(self) -> None:
        self.assertEqual(len(hex_corners(0.0, 0.0, 30.0)), 6)

    def test_all_corners_are_size_distance_from_center(self) -> None:
        corners = hex_corners(50.0, 50.0, 30.0)
        for corner in corners:
            dist = ((corner.x() - 50.0) ** 2 + (corner.y() - 50.0) ** 2) ** 0.5
            self.assertAlmostEqual(dist, 30.0, places=5)


class HexWaveIntensity(unittest.TestCase):
    def test_at_the_wavefront_intensity_is_maximal(self) -> None:
        self.assertAlmostEqual(hex_wave_intensity(0.5, 0.5), 1.0, places=5)

    def test_far_from_the_wavefront_intensity_is_zero(self) -> None:
        self.assertEqual(hex_wave_intensity(0.1, 0.9, wave_width=0.1), 0.0)

    def test_wraps_around_the_0_1_boundary(self) -> None:
        # diagonal 0.98 and wave_pos 0.02 are only 0.04 apart going
        # "around the loop," not 0.96 apart in a straight line.
        intensity = hex_wave_intensity(0.98, 0.02, wave_width=0.1)
        self.assertGreater(intensity, 0.0)

    def test_intensity_never_negative(self) -> None:
        for diag in (0.0, 0.25, 0.5, 0.75, 1.0):
            for wave in (0.0, 0.3, 0.6, 0.9):
                self.assertGreaterEqual(hex_wave_intensity(diag, wave), 0.0)

    def test_default_width_is_broad_not_a_narrow_sweep(self) -> None:
        # "Soothing... broad wave" per the user's own words -- most of
        # the diagonal range should have *some* glow at a given moment,
        # not just a couple of hex-columns' worth.
        wave_pos = 0.5
        lit_fraction = sum(
            1 for diag in (i / 100 for i in range(101)) if hex_wave_intensity(diag, wave_pos) > 0
        ) / 101
        self.assertGreater(lit_fraction, 0.5)


class GlowWeights(unittest.TestCase):
    def test_weights_always_sum_to_one(self) -> None:
        for phase in (0.0, 0.1, 0.25, 0.5, 0.75, 0.9):
            yellow, blue = glow_weights(phase)
            self.assertAlmostEqual(yellow + blue, 1.0, places=5)

    def test_phase_zero_is_fully_yellow(self) -> None:
        yellow, blue = glow_weights(0.0)
        self.assertAlmostEqual(yellow, 1.0, places=5)
        self.assertAlmostEqual(blue, 0.0, places=5)

    def test_phase_half_is_fully_blue(self) -> None:
        yellow, blue = glow_weights(0.5)
        self.assertAlmostEqual(yellow, 0.0, places=5)
        self.assertAlmostEqual(blue, 1.0, places=5)

    def test_weights_never_negative(self) -> None:
        for step in range(101):
            yellow, blue = glow_weights(step / 100)
            self.assertGreaterEqual(yellow, 0.0)
            self.assertGreaterEqual(blue, 0.0)


class TypewriterTextAndAdvance(unittest.TestCase):
    PHRASES = ("Hi", "Bye")

    def test_starts_empty(self) -> None:
        self.assertEqual(typewriter_text(TypewriterState(), self.PHRASES), "")

    def test_types_one_character_per_tick(self) -> None:
        state = TypewriterState()
        state = typewriter_advance(state, self.PHRASES)
        self.assertEqual(typewriter_text(state, self.PHRASES), "H")
        state = typewriter_advance(state, self.PHRASES)
        self.assertEqual(typewriter_text(state, self.PHRASES), "Hi")

    def test_holds_fully_typed_phrase_before_deleting(self) -> None:
        state = TypewriterState(phrase_index=0, char_count=2)  # "Hi" already fully typed
        state = typewriter_advance(state, self.PHRASES, hold_ticks=3)
        self.assertTrue(state.deleting)
        self.assertEqual(typewriter_text(state, self.PHRASES), "Hi")  # not deleted yet -- holding starts
        # exactly hold_ticks more calls just count the hold down, text unchanged throughout
        for _ in range(3):
            state = typewriter_advance(state, self.PHRASES, hold_ticks=3)
            self.assertEqual(typewriter_text(state, self.PHRASES), "Hi")
        # the hold has now fully elapsed -- the next call is the first real deletion
        state = typewriter_advance(state, self.PHRASES, hold_ticks=3)
        self.assertEqual(typewriter_text(state, self.PHRASES), "H")

    def test_deletes_one_character_per_tick_after_the_hold(self) -> None:
        state = TypewriterState(phrase_index=0, char_count=2, deleting=True, holding_ticks=0)
        state = typewriter_advance(state, self.PHRASES)
        self.assertEqual(typewriter_text(state, self.PHRASES), "H")
        state = typewriter_advance(state, self.PHRASES)
        self.assertEqual(typewriter_text(state, self.PHRASES), "")

    def test_moves_to_next_phrase_after_fully_deleted(self) -> None:
        state = TypewriterState(phrase_index=0, char_count=0, deleting=True, holding_ticks=0)
        state = typewriter_advance(state, self.PHRASES)
        self.assertEqual(state.phrase_index, 1)
        self.assertFalse(state.deleting)
        self.assertEqual(typewriter_text(state, self.PHRASES), "")

    def test_loops_back_to_the_first_phrase(self) -> None:
        state = TypewriterState(phrase_index=1, char_count=0, deleting=True, holding_ticks=0)
        state = typewriter_advance(state, self.PHRASES)
        self.assertEqual(state.phrase_index, 0)

    def test_full_cycle_of_one_phrase_returns_to_empty_at_the_next(self) -> None:
        state = TypewriterState()
        # type "H","Hi" (2 ticks) + enter-deleting tick (1) + hold
        # countdown (hold_ticks=1 tick) + delete "H",""  (2 ticks) +
        # advance-to-next-phrase tick (1) = 7 ticks total.
        for _ in range(2 + 1 + 1 + 2 + 1):
            state = typewriter_advance(state, self.PHRASES, hold_ticks=1)
        self.assertEqual(state.phrase_index, 1)
        self.assertEqual(typewriter_text(state, self.PHRASES), "")


class RecentDisplayEntries(unittest.TestCase):
    def _entry(self, name: str, path: str) -> RecentProjectEntry:
        return RecentProjectEntry(project_path=path, project_name=name, last_opened_at="2026-01-01T00:00:00+00:00")

    def test_unique_names_shown_as_is(self) -> None:
        entries = [self._entry("Alpha", r"C:\Users\me\Alpha"), self._entry("Beta", r"C:\Users\me\Beta")]
        result = recent_display_entries(entries)
        self.assertEqual([d for d, _ in result], ["Alpha", "Beta"])

    def test_never_includes_the_raw_path_in_the_display_name(self) -> None:
        entries = [self._entry("Alpha", r"C:\Users\me\some\deep\path\Alpha")]
        display, _ = recent_display_entries(entries)[0]
        self.assertNotIn("\\", display)
        self.assertEqual(display, "Alpha")

    def test_colliding_names_get_parent_folder_disambiguation(self) -> None:
        entries = [
            self._entry("MyProject", r"C:\Users\me\Downloads\MyProject"),
            self._entry("MyProject", r"C:\Users\me\Desktop\MyProject"),
        ]
        result = recent_display_entries(entries)
        self.assertIn("Downloads", result[0][0])
        self.assertIn("Desktop", result[1][0])
        self.assertNotEqual(result[0][0], result[1][0])

    def test_project_path_always_returned_alongside_for_the_double_click_handler(self) -> None:
        entries = [self._entry("Alpha", r"C:\Users\me\Alpha")]
        _, path = recent_display_entries(entries)[0]
        self.assertEqual(path, r"C:\Users\me\Alpha")


class WelcomeScreenAnimation(unittest.TestCase):
    def setUp(self) -> None:
        self.screen = WelcomeScreen()
        self.addCleanup(self.screen.deleteLater)

    def test_timer_starts_on_show_and_stops_on_hide(self) -> None:
        self.assertFalse(self.screen._glow_timer.isActive())
        self.assertFalse(self.screen._typewriter_timer.isActive())
        self.assertFalse(self.screen._cursor_timer.isActive())
        self.screen.show()
        self.assertTrue(self.screen._glow_timer.isActive())
        self.assertTrue(self.screen._typewriter_timer.isActive())
        self.assertTrue(self.screen._cursor_timer.isActive())
        self.screen.hide()
        self.assertFalse(self.screen._glow_timer.isActive())
        self.assertFalse(self.screen._typewriter_timer.isActive())
        self.assertFalse(self.screen._cursor_timer.isActive())

    def test_advance_typewriter_updates_the_label_text(self) -> None:
        # No characters typed yet -- just the blinking cursor.
        self.assertEqual(self.screen._typewriter_label.text(), _TYPEWRITER_CURSOR_CHAR)
        self.screen._advance_typewriter()
        self.assertEqual(len(self.screen._typewriter_label.text()), 2)  # one character typed + the cursor

    def test_advance_cursor_blink_toggles_the_cursor_character(self) -> None:
        self.assertEqual(self.screen._typewriter_label.text(), _TYPEWRITER_CURSOR_CHAR)
        self.screen._advance_cursor_blink()
        self.assertEqual(self.screen._typewriter_label.text(), " ")
        self.screen._advance_cursor_blink()
        self.assertEqual(self.screen._typewriter_label.text(), _TYPEWRITER_CURSOR_CHAR)

    def test_tick_interval_is_the_hold_interval_while_holding(self) -> None:
        self.screen._typewriter_state = TypewriterState(char_count=5, deleting=True, holding_ticks=3)
        self.assertEqual(self.screen._typewriter_tick_interval(), _TYPEWRITER_HOLD_TICK_MS)

    def test_tick_interval_scales_with_phrase_length_while_deleting(self) -> None:
        # Deleting (not holding) always targets ~_TYPEWRITER_DELETE_SECONDS
        # total regardless of the phrase's length -- a longer phrase gets
        # a shorter per-character interval, not a longer total delete time.
        self.screen._typewriter_state = TypewriterState(phrase_index=0, char_count=5, deleting=True, holding_ticks=0)
        phrase_len = len(_TYPEWRITER_PHRASES[0])
        expected = round(_TYPEWRITER_DELETE_SECONDS * 1000 / phrase_len)
        self.assertEqual(self.screen._typewriter_tick_interval(), expected)

    def test_tick_interval_is_the_type_interval_while_typing(self) -> None:
        self.screen._typewriter_state = TypewriterState(char_count=2, deleting=False, holding_ticks=0)
        self.assertEqual(self.screen._typewriter_tick_interval(), _TYPEWRITER_TYPE_TICK_MS)

    def test_advance_glow_wraps_the_phase_and_does_not_raise(self) -> None:
        self.screen._glow_phase = 0.999
        self.screen._advance_glow()
        self.assertLess(self.screen._glow_phase, 1.0)
        self.assertGreaterEqual(self.screen._glow_phase, 0.0)

    def test_paint_event_does_not_raise(self) -> None:
        self.screen.resize(400, 300)
        self.screen.show()
        _app.processEvents()  # forces at least one real paint pass under offscreen
        self.screen.repaint()

    def _recent_buttons(self) -> list[QPushButton]:
        return [
            self.screen._recent_layout.itemAt(i).widget()
            for i in range(self.screen._recent_layout.count())
            if isinstance(self.screen._recent_layout.itemAt(i).widget(), QPushButton)
        ]

    def test_set_recent_projects_empty_shows_placeholder(self) -> None:
        self.screen.set_recent_projects([])
        self.assertEqual(self._recent_buttons(), [])
        self.assertEqual(self.screen._recent_layout.count(), 1)  # the placeholder QLabel

    def test_set_recent_projects_shows_real_clickable_buttons(self) -> None:
        # Phase 8: rewritten from QListWidgetItem rows to real
        # QPushButton rows specifically so each row gets the same
        # QGraphicsDropShadowEffect hover glow every other button on
        # this screen gets for free (a QListWidgetItem isn't a QWidget
        # and can't carry a graphics effect at all).
        entry = RecentProjectEntry(
            project_path=r"C:\Users\me\Projects\Alpha", project_name="Alpha",
            last_opened_at="2026-01-01T00:00:00+00:00",
        )
        self.screen.set_recent_projects([entry])
        buttons = self._recent_buttons()
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].text(), "Alpha")
        self.assertEqual(buttons[0].toolTip(), r"C:\Users\me\Projects\Alpha")

    def test_clicking_a_recent_project_row_emits_its_path(self) -> None:
        entry = RecentProjectEntry(
            project_path=r"C:\Users\me\Projects\Alpha", project_name="Alpha",
            last_opened_at="2026-01-01T00:00:00+00:00",
        )
        self.screen.set_recent_projects([entry])
        emitted: list[str] = []
        self.screen.recent_project_selected.connect(emitted.append)
        self._recent_buttons()[0].click()
        self.assertEqual(emitted, [r"C:\Users\me\Projects\Alpha"])

    def test_setting_recent_projects_again_clears_the_previous_rows(self) -> None:
        first = RecentProjectEntry(project_path=r"C:\a\Alpha", project_name="Alpha", last_opened_at="2026-01-01T00:00:00+00:00")
        second = RecentProjectEntry(project_path=r"C:\b\Beta", project_name="Beta", last_opened_at="2026-01-01T00:00:00+00:00")
        self.screen.set_recent_projects([first])
        self.screen.set_recent_projects([second])
        buttons = self._recent_buttons()
        self.assertEqual([b.text() for b in buttons], ["Beta"])


if __name__ == "__main__":
    unittest.main()
